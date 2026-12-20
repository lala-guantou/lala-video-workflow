"""按原片段号建立拆解与迁移记录。检查完整性和镜号关联，对比广告节奏。"""
import argparse
import music
from decimal import Decimal
import json
from pathlib import Path

LAYERS = '体裁与受众 时间骨架 前三秒 叙事 角色 场景 镜头 声音 产品 可信度 转化 情绪'
DETAIL = '视线与运镜起落 转场触发 声画切点与口型 字幕与音效秒点 媒介与特效占比 情绪变化及诱因 叙事作用'
PLAN = '新动作 新转折与情绪 对应功能 处理 理由'
REVIEW = '脚本中的具体动作或原句 功能如何保留或替代'
SUMMARY = '连续静音观看 单独听音 逐镜复看 第一帧 第一声 第一处疑问 转折秒数与占比 逐角色卡 逐场景卡 逐句时间及停顿 产品露出区间次数总时长与正标 主结构'
CAUSE = '选定方向 痛点与旧做法 原因与解释 可见演示 产品出现动机 证据与表达边界 人物反馈与收尾'

def blank(keys):
    return dict.fromkeys(keys.split(), '')

AD = '广告钩子 信息密度 对白节奏 视觉节奏 销售逻辑 风格特征'
ROUTE = '方案类型 允许变化 标志性风格特征 节奏安排 销售顺序'
FUNCTIONS = '钩子 痛点 异议 卖点 证据 转化 过渡'.split()

UNDERSTAND = '剧情梗概 视听风格 核心爆点'
OPTIONS = ('高度还原','痛点变化','卖点变化')
IDEA = '首句与动作 爆点如何复现 转折与演示 购买理由与收尾 变化与代价'

def advertising():
    return {**blank(AD), '信息点': [], '销售分段': []}

def extend(record):
    summary=record.setdefault('原片理解',{})
    for key in UNDERSTAND.split():
        summary.setdefault(key,'')
    record.setdefault('爆点元素',[])
    record['核看'].setdefault('辅助结构','')
    record.setdefault('结构对应',{})
    record.setdefault('特征段号',blank('视听风格 节奏 销售逻辑'))
    record.setdefault('保留与替换',{})
    ideas=record.setdefault('方向对照',{})
    for k in OPTIONS:
        ideas.setdefault(k,{'对应爆点':[],**blank(IDEA)}).setdefault('关键表达',{})
    for seg in record['逐段'].values():
        seg['迁移'].setdefault('落实镜号','')
    record.setdefault('指定方向',{'对应爆点':[],'关键表达':{},**blank(IDEA)})
    record.setdefault('原片广告',advertising())
    record.setdefault('新片广告',advertising())
    record.setdefault('逐镜广告作用',{})
    for k in ROUTE.split():
        record['新片因果'].setdefault(k,'')
    return record

def profile(rows, ad):
    end=Decimal(0)
    cuts=0
    for row in rows:
        start,stop=map(Decimal,row['起止秒'].split('–'))
        if not start.is_finite() or not stop.is_finite() or start!=end or stop<=start:
            raise ValueError('全片时间轴不连续 '+row['起止秒'])
        cuts+=int(0<start<3)
        end=stop
    if end<=0:
        raise ValueError('缺正片时长')
    def time(item,k):
        t=Decimal(str(item[k]))
        if not t.is_finite() or t<0 or t>end:
            raise ValueError('秒点超出正片')
        return t
    events=ad['信息点']
    if not isinstance(events,list) or not events:
        raise ValueError('缺带秒点的新增信息')
    times=[]
    for e in events:
        t=time(e,'秒')
        if t>=end or (times and t<=times[-1]) or not isinstance(e['内容'],str) or not e['内容'].strip():
            raise ValueError('信息点须递增且写明新增内容')
        times.append(t)
    gap,a,b=max(((b-a,a,b) for a,b in zip([Decimal(0)]+times,times+[end])),key=lambda x:x[0])
    totals=dict.fromkeys(FUNCTIONS,Decimal(0))
    prev=Decimal(0)
    for seg in ad['销售分段']:
        t=time(seg,'至秒')
        if t<=prev or seg['作用'] not in totals:
            raise ValueError('销售分段时间或作用错误')
        totals[seg['作用']]+=t-prev
        prev=t
    if prev!=end:
        raise ValueError('销售分段未覆盖全片')
    return {'平均镜长（秒）':end/len(rows),'前三秒切换次数':cuts,'每十秒新增信息':10*len(times)/end,
            '最长信息空档（秒）':gap,'空档位置':f'{a}–{b}',
            **{k:f'{v}秒（{100*v/end:.1f}%）' for k,v in totals.items()}}

def compare(data,record,stage):
    first=profile(data['原片逐段'],record['原片广告'])
    second=profile(data['分镜表'],record['新片广告']) if stage=='script' else {}
    print('指标｜原片'+('｜脚本计划｜变化' if second else ''))
    for k,v in first.items():
        if isinstance(v,str):
            print(k,v,*([second[k]] if second else []),sep='｜')
        else:
            print(k,f'{v:.2f}',*([f'{second[k]:.2f}',f'{second[k]-v:+.2f}'] if second else []),sep='｜')

def index(rows, key):
    result = {}
    for row in rows:
        ident = row[key].strip()
        if not ident or ident in result:
            raise ValueError(f'{key}为空或重复 {ident}')
        result[ident] = row
    if not result:
        raise ValueError(f'缺少{key}')
    return result

def template(source):
    return extend({'核看': blank(SUMMARY), '十二层': blank(LAYERS), '新片因果': blank(CAUSE),
            '逐段': {k: {'原片': row, '拆解': blank(DETAIL), '新镜号': [],
                         '迁移': blank(PLAN), '复核': blank(REVIEW)}
                    for k,row in source.items()}})

def structures():
    """直接使用第 02 章的结构表，避免维护两套分类。"""
    book = Path(__file__).resolve().parents[1]/'references/方法论.md'
    table = book.read_text(encoding='utf8').split('| 结构 | 基本顺序 | 最容易漏的部分 |',1)[1]
    result = {}
    for line in table.strip().split('\n\n',1)[0].splitlines()[1:]:
        name, steps, _ = (x.strip() for x in line.strip('|').split('|'))
        result[name] = steps.split(' → ')
    if len(result)!=8:
        raise ValueError('核对方法论第 02 章结构表')
    return result

def keyed(record, source, points, require):
    labels = structures()
    main=record['核看']['主结构']
    aux=record['核看'].get('辅助结构','')
    kinds=[main]+([aux] if aux else [])
    if main==aux or any(k not in labels for k in kinds):
        raise ValueError('主结构和可选辅助结构须取自第 02 章且不同')
    mapping=record.get('结构对应',{})
    if set(mapping)!=set(kinds):
        raise ValueError('缺结构对应或分类变化，请核对 '+str(kinds))
    anchors={}
    def link(key,label):
        if key not in source:
            raise ValueError(label+' 无对应原片段号 '+str(key))
        anchors.setdefault(key,[]).append(label)
    for kind in kinds:
        steps=mapping[kind]
        if not isinstance(steps,dict) or set(steps)!=set(labels[kind]):
            raise ValueError(kind+' 逐项对应 '+'、'.join(labels[kind]))
        found=False
        for step in labels[kind]:
            k=steps[step]
            if isinstance(k,str) and k.startswith('缺失｜') and k[3:].strip():
                continue
            link(k,kind+'·'+step)
            found=True
        if not found:
            raise ValueError(kind+' 没有实际原片依据')
    for name,point in points.items():
        for item in point['依据']:
            link(item['段号'],'爆点·'+name)
    for feature in ('视听风格','节奏','销售逻辑'):
        link(record['特征段号'][feature],feature)
    decisions=record['保留与替换']
    if not set(anchors)<=set(decisions) or not set(decisions)<=set(source):
        raise ValueError('保留与替换须覆盖真实关键段 '+str(list(anchors)))
    for key in decisions:
        require(decisions[key],'保留 替换与理由',key)
        anchors.setdefault(key,['补充'])
    return {k:anchors[k] for k in source if k in anchors}

def direction_map(record,anchors,names,require,direct):
    options=record['方向对照']
    if set(options)!=set(OPTIONS):
        raise ValueError('三案类型不完整')
    proposals={}
    items={'用户指定':record['指定方向']} if direct else options
    for name,idea in items.items():
        require(idea,IDEA,name)
        refs=idea.get('对应爆点')
        if not isinstance(refs,list) or next(iter(names)) not in refs or not set(refs)<=names.keys():
            raise ValueError(name+' 未关联主爆点或所引爆点不存在')
        changes=idea['关键表达']
        if not isinstance(changes,dict) or not set(changes)<=set(anchors):
            raise ValueError(name+' 引用了未定义的关键段')
        lines={**proposals.get(OPTIONS[0],{}),**changes}
        for key in anchors:
            if not isinstance(lines.get(key),str) or not lines[key].strip():
                raise ValueError(name+' 缺少关键表达 '+key)
        lines={k:v.strip() for k,v in lines.items()}
        if lines in proposals.values():
            raise ValueError(name+' 与已有方案的关键动作和台词完全相同')
        proposals[name]=lines
    return proposals

def trace(record,anchors,proposals,stage,shots):
    """按原片顺序追踪到选定案的镜头。返回报告行，供执行者检查含义。"""
    name=record['新片因果']['方案类型']
    if name not in proposals:
        raise ValueError('无法定位已选方案')
    result=[]
    for key,labels in anchors.items():
        seg=record['逐段'][key]
        line=proposals[name][key].strip()
        plan=seg['迁移']
        target=plan.get('落实镜号')
        if target not in seg['新镜号']:
            raise ValueError(key+' 关键段缺落实镜号，合并须保留承接关系')
        if line not in plan['新动作'] and line not in plan['对应功能']:
            raise ValueError(key+' 迁移遗漏选定表达 '+line)
        if stage=='script':
            shot=shots[target]
            if not any(line in shot.get(k,'') for k in SHOT_FIELDS):
                raise ValueError(key+' 选定表达未进入 '+target+' '+line)
        result.append((key,'、'.join(labels),line,target))
    return result

SHOT_FIELDS=('动作手势表情与视线','台词原文与语气','景别机位运镜转场','声音来源与动作时间','产品露出与特写','卖点与字幕')

def choice_message(record):
    """正文和原生单选使用同一份有序数据。仅返回内容，不代表已发卡。"""
    def tidy(s):
        return ' '.join(s.split())
    def cell(s):
        return tidy(s).replace('|','&#124;')
    summary=record['原片理解']
    structure='＋'.join(filter(None,[record['核看']['主结构'],record['核看'].get('辅助结构')]))
    body=[f"**剧情梗概**（{structure}）{tidy(summary['剧情梗概'])}",
          f"**视听风格**　{tidy(summary['视听风格'])}",
          f"**核心爆点**　{tidy(summary['核心爆点'])}"]
    table=['| 方向 | 首句或动作 | 转折与演示 | 购买理由与收尾 | 变化与代价 |',
           '|---|---|---|---|---|']
    options=[]
    for num,name in zip('①②③',OPTIONS):
        idea=record['方向对照'][name]
        label=num+' '+name
        options.append(label+'｜'+tidy(idea['首句与动作']))
        values=[label]+[cell(idea[k]) for k in ('首句与动作','转折与演示','购买理由与收尾','变化与代价')]
        table.append('| '+' | '.join(values)+' |')
    body.append('\n'.join(table))
    body.append('**推荐①高度还原**。它沿用的表现手法是'+tidy(record['方向对照'][OPTIONS[0]]['爆点如何复现']))
    body.append('请选择 ①、② 或 ③。这里只选脚本方向，不生成素材、不扣积分。')
    return '\n\n'.join(body),{'questions':[{'title':'选哪一个方向写脚本和分镜？本次选择不授权生成或扣分。','options':options}]}


def check(data, record, stage, folder):
    source = index(data['原片逐段'], '段号')
    def require(row, fields, label):
        for key in fields.split():
            val = row.get(key)
            if not isinstance(val,str) or not val.strip():
                raise ValueError(f'{label}缺少{key}')
    segments = record['逐段']
    if list(segments) != list(source):
        raise ValueError('原片段号或顺序变化，逐段核对后更新记录')
    require(record['核看'], SUMMARY, '核看')
    require(record['十二层'], LAYERS, '十二层')
    for key, row in source.items():
        if segments[key]['原片'] != row:
            raise ValueError(f'原段{key}有修改，重新核对')
        require(row, '起止秒 动作 情绪 景别与机位 声音 判断依据', key)
        require(segments[key]['拆解'], DETAIL, key)
    require(record.get('原片广告',{}),AD,'原片广告')
    require(record.get('原片理解',{}),UNDERSTAND,'原片理解')
    points=record.get('爆点元素')
    if not isinstance(points,list) or not points:
        raise ValueError('缺少主爆点及原片依据')
    names=index(points,'名称')
    for name, point in names.items():
        require(point,'作用假设 移除影响 必须保留',name)
        evidence=point.get('依据')
        if not isinstance(evidence,list) or not evidence:
            raise ValueError(name+' 缺少原片依据')
        for item in evidence:
            require(item,'段号 摘录',name)
            segment=source.get(item['段号'],{})
            if not any(item['摘录'].strip() in segment.get(k,'') for k in
                       ('动作','台词原文与语气','声音','字幕','转场','运动','音乐速度与音效点','景别与机位','产品与卖点')):
                raise ValueError(name+' 摘录与原段不符 '+item['段号'])
    music.check(folder,data,record,stage)
    anchors=keyed(record,source,names,require)
    if stage=='source':
        compare(data,record,stage)
        print('关键段',anchors)
        return
    direct=stage!='directions' and record['新片因果'].get('方案类型')=='用户指定'
    proposals=direction_map(record,anchors,names,require,direct)
    if stage=='directions':
        compare(data,record,stage)
        print('原段｜作用｜保留｜替换与理由｜'+'｜'.join(proposals))
        for key,roles in anchors.items():
            decision=record['保留与替换'][key]
            print(key,'、'.join(roles),decision['保留'],decision['替换与理由'],
                  *[p[key] for p in proposals.values()],sep='｜')
        body,card=choice_message(record)
        print('【首轮聊天正文】')
        print(body)
        print('【下一步使用宿主单选卡，不支持时展示文字选项，以下仅为参数】')
        print(json.dumps(card,ensure_ascii=False))
        return
    require(record['新片因果'], CAUSE, '新片因果')
    require(record['新片因果'],ROUTE,'新片因果')
    if record['新片因果']['方案类型'] not in (*OPTIONS,'用户指定'):
        raise ValueError('未按三种方案或用户指定方向填写')
    links = {}
    for key, row in segments.items():
        plan = row['迁移']
        require(plan, PLAN, key)
        ids = row['新镜号']
        if not isinstance(ids,list) or any(not isinstance(i,str) or not i.strip() for i in ids) or len(set(ids))!=len(ids):
            raise ValueError(f'{key} 新镜号应为不重复的字符串列表')
        if plan['处理'] not in ('保留','改写','删','并','拆','重排'):
            raise ValueError(f'{key} 处理方式无效')
        if (plan['处理']=='删') != (not ids) or (plan['处理']=='拆' and len(ids)<2):
            raise ValueError(f'{key} 处理方式与新镜号不符')
        for ident in ids:
            links.setdefault(ident,[]).append(key)
        if stage == 'script':
            require(row['复核'], REVIEW, key)
    if not links:
        raise ValueError('没有迁移到新片的镜头')
    shots={}
    if stage == 'script':
        shots = index(data['分镜表'],'镜号')
        require(record.get('新片广告',{}),AD,'新片广告')
        roles=record['逐镜广告作用']
        if set(roles)!=set(shots) or any(not isinstance(v,str) or not v.strip() for v in roles.values()):
            raise ValueError('逐镜广告作用未与分镜逐一对应')
        if set(shots)!=set(links):
            raise ValueError('分镜和迁移表镜号不一致，新增镜头也须关联其承接的原段')
        for key, row in segments.items():
            quote = row['复核']['脚本中的具体动作或原句'].strip()
            if row['新镜号'] and not any(
                quote in shots[i].get(field,'') for i in row['新镜号']
                for field in ('动作手势表情与视线','台词原文与语气')
            ):
                raise ValueError(f'{key} 复核引用不在对应分镜动作或台词中')
        for ident, shot in shots.items():
            require(shot,'起止秒 动作手势表情与视线 观众要看懂什么 必拍动作与验收标准',ident)
            if shot['原片对应段号'] != '、'.join(links[ident]):
                raise ValueError(f'{ident} 原片对应段号不符')

    report=trace(record,anchors,proposals,stage,shots)
    compare(data,record,stage)
    print('原段｜结构与作用｜选定表达｜新镜')
    for row in report:
        print(*row,sep='｜')
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['init','upgrade','source','directions','plan','script'])
    parser.add_argument('folder',type=Path)
    args = parser.parse_args()
    path = args.folder/'拆解与迁移.json'
    data = json.loads((args.folder/'执行记录.json').read_text(encoding='utf-8-sig'))
    if args.stage=='init':
        record = template(index(data['原片逐段'],'段号'))
        with path.open('x',encoding='utf8') as f:
            json.dump(record,f,ensure_ascii=False,indent=2)
        return
    if not path.exists():
        parser.error('缺少拆解与迁移.json，先 init 并按阶段填写')
    try:
        record=json.loads(path.read_text(encoding='utf8'))
        if args.stage=='upgrade':
            extend(record)
            tmp=path.with_suffix('.upgrade.tmp')
            with tmp.open('x',encoding='utf8') as f:
                json.dump(record,f,ensure_ascii=False,indent=2)
            tmp.replace(path)
            return
        check(data,record,args.stage,args.folder)
    except (OSError,KeyError,ValueError,TypeError,AttributeError,ArithmeticError) as e:
        parser.error(str(e))
    print('本阶段记录结构通过，仍需对照真实音画、动作和对白复核。')

if __name__=='__main__':
    main()
