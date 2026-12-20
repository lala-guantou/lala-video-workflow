"""从执行记录编制单次视频生成输入，不联网、不提交。"""
import argparse
import json
import re
import production as gate
import music
from decimal import Decimal
from pathlib import Path

HEADER = '模型 清晰度 画幅 参考模式 风格 目的 必须看到 不可改变 起始参考 全段禁止'
DETAIL = '机位 景别 运镜 朝向 视线 手与道具起点 动作主体 用手 动作对象 动作结果 口型方式 标签位置 转场触发 切点秒 下镜承接 结束姿态和运动趋势 禁止内容'
KIND = {'角色':'角色','人物':'角色','场景':'场景','产品':'产品'}
def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def field(row, key):
    v = row.get(key)
    need(gate.valid(v), '缺少具体内容 '+key)
    return v

def inventory(data):
    result = {}
    for row in data['资产表']:
        if not any(row.values()):
            continue
        ident = field(row,'编号')
        need(ident not in result, '资产编号重复 '+ident)
        result[ident] = row
    return result

def selected(data, unit):
    shots = {}
    for row in data['分镜表']:
        if row.get('单元号') == unit:
            key = field(row,'镜号')
            need(key not in shots,'重复镜号 '+key)
            shots[key] = row
    need(shots,'找不到生成单元 '+unit)
    return shots

def template(data, unit):
    return {'单元':unit,'本次产品目录':'','规格':dict.fromkeys(HEADER.split(),''),
            '画面约束':'','绑定顺序':[], '镜头':{k:{'动作切片':[dict(时段='',主焦点=[],画面短句='',所需秒='',计时依据='')],'转场句':'','角色':{},'场景':{},'产品':{},'其他':[],'画中画':None,
            '细节':dict.fromkeys(DETAIL.split()+['接触点与方向'],'')} for k in selected(data,unit)}}

def check_subject(ident,card,path,assets,roots):
    expected=field(card,'首次出场形态')
    need(expected==field(card,'图中形态'),ident+' 参考图不符首次出场形态，先复用或补定妆图')
    source=field(card,'改造前原图编号')
    if source=='无改造':
        return
    need(source!=ident and source in assets,ident+' 缺独立造型图或改造前原图')
    original=assets[source]
    need(original['是否确认']=='已核验',source+' 原图未核验')
    raw=Path(field(original,'文件位置'))
    src=raw.resolve(strict=True)
    need(raw.is_absolute() and src.is_file() and any(r in src.parents for r in roots),source+' 原图越界')
    need(music.digest(src)!=music.digest(path),ident+' 不得用原图或其副本代替改造定妆图')

def check_look(ident,card,path,folder):
    look=card.get('外形对照')
    need(isinstance(look,dict),ident+' 缺外形对照')
    for key in ('依据','可调整','禁止偏离','并排复核'):
        field(look,key)
    traits=look.get('必须保留')
    need(isinstance(traits,list) and traits and all(gate.valid(t) and t in card['原句'] for t in traits),
         ident+' 必须保留的外形特征须逐项写入固定原句')
    still=music.digest(path)
    if field(look,'来源')=='原片':
        raw=Path(field(look,'原帧'))
        frame=(folder/raw).resolve(strict=True)
        need(not raw.is_absolute() and folder.resolve() in frame.parents and frame.is_file()
             and frame.stat().st_size and frame.suffix.lower() in IMAGE_TYPES,ident+' 需要本案原帧')
        need(music.digest(frame)==field(look,'原帧校验')!=still,ident+' 原帧变化或与定妆重复')
    else:
        need(look['来源']=='原创' and not look.get('原帧') and not look.get('原帧校验'),ident+' 外形来源冲突')
    need(look.get('结论')=='通过' and still==look.get('定妆校验'),ident+' 外形未通过或定妆图已变')

IMAGE_TYPES={'.jpg','.jpeg','.png','.webp','.heic','.avif'}

def panels(key,part,assets):
    rows=part.get('画中画')
    need(isinstance(rows,list),key+' 须核实画中画，无则填空列表')
    frames={i for i in part['其他'] if assets[i]['类型']=='完整关键帧'}
    need(len(frames)<=1,key+' 同一构图只绑定一张完整关键帧')
    if not frames:
        need(not part.get('关键帧校验') and not part.get('构图复核'),
             key+' 关键帧记录与实际绑定不一致，复核本镜素材')
        return region_text(key,part,None) if rows else []
    ref=assets[next(iter(frames))]
    need(ref.get('关联镜号')=='全片' or key in field(ref,'关联镜号').split('、'),key+' 关键帧关联镜号错误')
    need(music.digest(Path(field(ref,'文件位置')))==field(part,'关键帧校验')
         and part.get('构图复核')=='通过',key+' 完整关键帧未核验或已变化')
    return region_text(key,part,ref) if rows else []

def region_text(key,part,ref):
    rows=part['画中画']
    out=[]
    regions=set()
    mirrors=[]
    for r in rows:
        need(isinstance(r,dict),key+' 缺区域说明')
        area=prose(r,'区域')
        need(area not in regions,key+' 重复区域 '+area)
        regions.add(area)
        kind=field(r,'类型')
        if kind=='真实镜像':
            who=prose(r,'对应角色')
            need(who in part['角色'] and not r.get('允许动作'),key+' 镜像须对应本镜角色')
            mirrors.append((area+'仅显示'+prose(r,'内容与边界'),who))
            continue
        else:
            need(kind in ('静态展示','动态展示') and not r.get('对应角色'),key+' 展示区域不得绑定说话角色')
            if kind=='静态展示':
                need(not r.get('允许动作'),key+' 静态区域不能指定动作')
                rule='内容静止，不跟随人物'
            else:
                rule='仅允许'+prose(r,'允许动作')
            rule+='，不发声、不对口型、不扩展画面'
        out.append(area+'仅显示'+prose(r,'内容与边界')+'，'+rule+'。')
    if mirrors:
        if len(mirrors)==1:
            layout,who=mirrors[0]
            rule='只反射'+who+'的实际动作与可见口型'
        else:
            layout='，'.join(text if who in text else text+'（对应'+who+'）' for text,who in mirrors)
            rule='倒影只同步各自真身的动作和可见口型'
        out.append(layout+'，'+rule+'，不独立发声。')
    if ref and out:
        out[0]='按'+prose(ref,'名称')+'，'+out[0]
    return out

def refs(data, spec, folder, base=None, regions=None):
    assets = inventory(data)
    shots = selected(data,field(spec,'单元'))
    need(list(shots)==list(spec['镜头']),'镜号或顺序改变，重核单元')
    used, identities, files = set(), {}, {}
    for key, part in spec['镜头'].items():
        for kind in ('角色','场景','产品'):
            names = part[kind]
            need(isinstance(names,dict),key+' 按名称列出'+kind)
            if not names:
                field(part,'无'+kind+'原因')
            for name, ident in names.items():
                need(name.strip() and ident in assets,key+' 未登记 '+name)
                row = assets[ident]
                need(KIND.get(row['类型'])==kind and name==row['名称'],key+' 资产与名称不符 '+name)
                if kind!='产品':
                    need(identities.setdefault((kind,name),ident)==ident,'同一角色或场景换图 '+name)
                used.add(ident)
        need(isinstance(part['其他'],list),key+' 其他引用须为列表')
        for ident in part['其他']:
            need(ident in assets,key+' 未登记实际素材 '+str(ident))
            need(assets[ident]['类型'] not in KIND,key+' 角色场景产品须按名称登记')
            used.add(ident)
    order = spec['绑定顺序']
    need(isinstance(order,list) and len(order)==len(used) and set(order)==used,
         '绑定清单与逐镜需求不符，应绑定 '+str(sorted(used)))
    roots = [folder.resolve()]
    if spec['本次产品目录']:
        root = Path(spec['本次产品目录']).resolve(strict=True)
        need(root.is_dir() and root.parent!=root,'产品目录无效')
        roots.append(root)
    counts = dict.fromkeys(['图片','音频','视频'],0)
    result = []
    seen = set()
    for ident in order:
        row = assets[ident]
        kind = KIND.get(row['类型'],row['类型'])
        need(row.get('关联镜号')!='仅核对',ident+' 仅核对的资产不可绑定')
        need(row.get('是否确认')=='已核验',ident+' 未核验 '+row['名称'])
        raw = Path(field(row,'文件位置'))
        need(raw.is_absolute(),ident+' 需真实绝对路径')
        path = raw.resolve(strict=True)
        need(path.is_file() and path.stat().st_size and any(r in path.parents for r in roots),ident+' 文件为空或越界')
        if base is not None and kind in ('角色','产品'):
            check_subject(ident,base['固定卡'][ident],path,assets,roots)
            if kind=='角色':
                check_look(ident,base['固定卡'][ident],path,folder)
        stat = path.stat()
        resource = (stat.st_dev,stat.st_ino)
        need(resource not in seen,ident+' 重复绑定同一文件')
        seen.add(resource)
        media = kind if kind in ('音频','视频') else '图片'
        if media=='图片':
            need(path.suffix.lower() in IMAGE_TYPES,ident+' 需要图片')
        counts[media]+=1
        ref = '@'+media+str(counts[media])
        files[ident]=ref
        extra=''
        if base and kind in gate.CARDS:
            card=base['固定卡'][ident]
            extra=''.join('｜'+k+' '+field(card,k) for k in gate.CARDS[kind].split())
        result.append(f"{ref} {path.name}｜{kind} {field(row,'名称')} {field(row,'版本')}｜{field(row,'固定描述原句')}｜{field(row,'比例与方位')}{extra}")
    allshots={field(s,'镜号') for s in data['分镜表']}
    for ident,row in assets.items():
        if row['类型'] in KIND and row.get('关联镜号')!='仅核对':
            affected=set(field(row,'关联镜号').split('、'))
            if affected=={'全片'}:
                affected=allshots
            need(affected<=allshots,ident+' 关联镜号须逐个写全，以顿号分隔')
            for key in shots:
                linked=ident in spec['镜头'][key][KIND[row['类型']]].values()
                need(linked==(key in affected),key+' 绑定与资产表不符 '+row['名称'])

    if base is not None:
        for key,part in spec['镜头'].items():
            rules=panels(key,part,assets)
            if regions is not None: regions[key]=rules
    return result,files

span=gate.time

def render(data,spec,folder):
    base=read_base(folder)
    issues=gate.problems(data,spec,base)
    need(not issues,'\n'.join(issues))
    gate.check_snapshot(data,base)
    regions={}
    refs_text,labels=refs(data,spec,folder,base,regions)
    shots=selected(data,spec['单元'])
    header=spec['规格']
    settings='｜'.join(k+' '+field(header,k) for k in HEADER.split())
    mode=base['声音方式']
    settings+='｜光色 '+base['光色固定原句']+'｜声音 '+gate.MODES[mode]
    cues={}
    migration=folder/'拆解与迁移.json'
    if any(r.get('来源','').strip() for r in data['参考总表']) or any(
            r.get('段号','').strip() for r in data['原片逐段']):
        need(migration.is_file(),'复刻项目缺少拆解与迁移记录')
    if migration.is_file():
        from story import check
        record=json.loads(migration.read_text(encoding='utf8'))
        for original,_,cue,ident in check(data,record,'script',folder):
            cues.setdefault(ident,[]).append((original,cue))
    out=[]
    cursor=Decimal(0)
    last_end=Decimal(0)
    for key,shot in shots.items():
        block_start=len(out)
        start,end=span(field(shot,'单元内起止秒'))
        need(start==cursor,key+' 单元时间不连续')
        cursor=end
        part=spec['镜头'][key]
        details=part['细节']
        bindings=[labels[v] for k in ('角色','场景','产品') for v in part[k].values()]
        bindings.extend(labels[v] for v in part['其他'])
        out.append(f'{key} {start}–{end}秒，净长{end-start}秒 '+ ' '.join(bindings))
        out.extend(regions[key])
        out.append('｜'.join(k+' '+field(details,k) for k in DETAIL.split()))
        if details['用手'] not in ('无手部动作','非人动作'):
            out.append('接触点与方向 '+field(details,'接触点与方向'))
        for k in ('动作手势表情与视线','产品露出与特写','卖点与字幕','声音来源与动作时间','画面声音责任','必拍动作与验收标准'):
            out.append(k+' '+field(shot,k))
        lines=[r for r in data['台词表'] if r.get('镜号')==key]
        need(shot['是否有对白']==('是' if lines else '否'),key+' 台词表与对白标记不符')
        if not lines or mode=='后期整轨':
            out.append('全员闭嘴。')
        else:
            out.append('只有下列时间内的当前可见说话人开口，其他人和停顿时全员闭嘴。')
        for line in lines:
            if line['是否可见口型']=='是':
                need(line['角色'] in part['角色'],key+' 可见说话者未绑定定妆')
            need(line['是否可见口型'] in ('是','否'),key+' 口型标记须为是或否')
            out.append('可见口型同步' if line['是否可见口型']=='是' else '画外声，不露说话口型')
            a,b=span(field(line,'单位内入出点'))
            need(start<=a<b<=end,key+' 台词须在镜内，跨镜按实际区间拆行')
            need(a>=last_end,key+' 对白重叠或顺序冲突')
            last_end=b
            out.append(' '.join(field(line,k) for k in ('单位内入出点','角色','口音与情绪','实际读法')))
        for original,cue in cues.get(key,[]):
            need(any(cue in text for text in out[block_start:]),
                 f'{original} 对应的 {key} 提示词遗漏选定表达 {cue}')
    for line in data['台词表']:
        if line.get('镜号') in shots:
            need(span(line['单位内入出点'])[1]<=cursor,'台词超出单元')
    title=field(data['项目总表'][0],'片名')+' '+spec['单元']+' '+str(cursor)+'秒'
    director='\n'.join([title,settings,*refs_text,*out])
    score=music.read(folder) if migration.is_file() else {}
    return director,compact(data,spec,labels,base,cues,score,regions)

def prose(row,key):
    text=field(row,key)
    need(text==text.strip() and len(text.splitlines())==1 and '@' not in text,
         key+' 须为单行纯文本，不得手写素材引用或留首尾空白')
    return text

def dialogue(line):
    key=field(line,'句号编号')
    words=prose(line,'实际读法')
    spoken=re.sub(r'[，、。！？…“”‘’：,.!? ]','',words)
    need(re.fullmatch(r'[一-鿿〇]+',spoken),key+' 品牌、成分、数字须写成中文读法')
    need(str(line.get('字音数'))==str(len(spoken)),key+' 字音数不符，应为 '+str(len(spoken)))
    timing=prose(line,'单位内入出点')
    a,b=span(timing)
    pause=Decimal(field(line,'停顿'))
    need(pause.is_finite() and 0<=pause<b-a,key+' 句内停顿秒无效')
    net=b-a-pause
    need(len(spoken)<=Decimal('4.5')*net,
         f'{key} {len(spoken)}字音 / {net}秒，超过每秒4.5字音，先删冗词或重排时间')
    voice=prose(line,'口音与情绪')
    if line['是否可见口型']=='否':
        voice+='，画外声'
    return timing+'秒 '+prose(line,'角色')+'（'+voice+'）：“'+words+'”'

def unique_sentences(key,*texts):
    seen=set()
    for text in texts:
        for sentence in re.split(r'[。！？；\n]',text):
            sentence=sentence.strip()
            if sentence:
                need(sentence not in seen,key+' 重复指令 '+sentence)
                seen.add(sentence)

def require_timing(spec):
    for key,part in spec['镜头'].items():
        for r in part['动作切片']:
            source,sep,detail=field(r,'计时依据').partition('｜')
            need(source in ('原片','试演') and sep and gate.valid(detail),
                 key+' 预估动作时间不可提交，须记录原片秒点或试演依据')

def slices(key,part,timing):
    rows=part.get('动作切片')
    need(isinstance(rows,list) and rows and '画面短句' not in part,key+' 须迁移为动作切片')
    cursor,end=span(timing)
    result=[]
    for r in rows:
        need(isinstance(r,dict),key+' 动作切片须为对象')
        period=prose(r,'时段')
        a,b=span(period)
        need(cursor==a and b<=end,key+' 动作切片重叠、断开或越界 '+period)
        cursor=b
        field(r,'计时依据')
        cost=field(r,'所需秒')
        need(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',cost) and 0<Decimal(cost)<=b-a,
             key+' 动作用时超出切片或无效 '+period)
        focal=r.get('主焦点')
        text=prose(r,'画面短句')
        need(isinstance(focal,list) and len(focal)==1 and gate.valid(focal[0]) and focal[0] in text,
             key+' 每片只允许一个在短句中出现的主焦点')
        need(text.endswith(('。','！','？')),key+' 画面描述须有句末标点')
        result.append((period,text))
    need(cursor==end,key+' 动作切片须覆盖全镜')
    unique_sentences(key,*(v for _,v in result),part.get('转场句',''))
    return result

def keep_expression(base,key,beats,lines):
    record=base.get('保留表达',{}).get(key)
    need(isinstance(record,dict),key+' 缺少原脚本保留表达')
    for kind,items in [('画面',[v for _,v in beats]),('台词',[line['实际读法'] for line in lines])]:
        phrases=record.get(kind)
        need(isinstance(phrases,list) and (phrases or not items),key+' 缺少保留'+kind)
        source='\n'.join(items)
        pos=0
        for phrase in phrases:
            need(gate.valid(phrase) and len(phrase.splitlines())==1,key+' 无效保留表达')
            index=source.find(phrase,pos)
            need(index>=0,key+' 遗漏或调换关键'+kind+' '+phrase)
            pos=index+len(phrase)

def compact(data,spec,labels,base,cues,score,regions=None):
    """一条生成指令，按风格、锚点、动作对白、限制四段输出。"""
    assets=inventory(data)
    shots=selected(data,spec['单元'])
    mode=base['声音方式']
    style=prose(base,'风格固定原句')
    need(style==spec['规格']['风格'],'单元风格与基准不符')
    order=spec['绑定顺序']
    need(list(labels)==order,'引用顺序与资产顺序不一致')
    anchors=[]
    for ident in order:
        asset=assets[ident]
        name=prose(asset,'名称')
        if asset['类型'] in KIND:
            fixed=prose(base['固定卡'][ident],'原句')
            need(fixed==asset['固定描述原句'],ident+' 固定描述已变')
            name+='｜'+fixed
        elif asset['类型']=='视频':
            name+='（'+prose(asset,'固定描述原句')+'，禁用原声）'
        anchors.append(labels[ident]+' '+name)
    need(anchors,'缺少本段参考资产')
    actions=[]
    for number,(key,shot) in enumerate(shots.items(),1):
        part=spec['镜头'][key]
        details=part['细节']
        frame='，'.join(prose(details,k) for k in ('景别','机位','运镜'))
        timing=prose(shot,'单元内起止秒')
        beats=slices(key,part,timing)
        action=''.join(v for _,v in beats)
        unique_sentences(key,style,prose(spec,"画面约束"),action,part.get("转场句",""))
        marks=[]
        for beat in score.get('卡点',[]):
            if beat['新镜']!=key: continue
            move=prose(beat,'新动作')
            need(move in action,key+' 画面短句遗漏卡点动作 '+move)
            if beat['类型']=='镜内动作':
                local=span(timing)[0]+music.num(beat['动作秒'])-span(shot['起止秒'])[0]
                need(span(timing)[0]<=local<span(timing)[1],key+' 单元内卡点越界')
                need(any(span(t)[0]<=local<span(t)[1] and move in v for t,v in beats),key+' 卡点动作与切片错位')
                marks.append(f'{local:f}秒{move}')
        lines=[r for r in data['台词表'] if r.get('镜号')==key]
        keep_expression(base,key,beats,lines)
        block=[f'镜头{number}｜{timing}秒']
        # 每镜只写一次机位。多段演示把对白排在对应动作后，不改台词时间。
        events=[]
        for i,(period,text) in enumerate(beats):
            stamp=period+'秒，' if len(beats)>1 else ''
            events.append((span(period)[0],stamp+text))
        events.extend((span(line['单位内入出点'])[0],dialogue(line)) for line in lines)
        events.sort(key=lambda pair:pair[0])
        block.extend(row for _,row in events)
        block[1]=frame+'。'+block[1]
        if marks: block.append('动作落点：'+'，'.join(marks)+'。')
        if not lines and mode in ('整轨驱动','同期'):
            block.append('无对白。')
        if part.get('画中画'):
            block.extend(regions[key] if regions is not None else panels(key,part,assets))
            speakers=list(dict.fromkeys(prose(line,'角色') for line in lines if line['是否可见口型']=='是'))
            if speakers:
                scope='按各自台词时间' if len(speakers)>1 else '按台词时间'
                block.append('仅现场'+'、'.join(speakers)+scope+'对口型，其他人闭嘴。')
            else:
                block.append('现场全员闭嘴。')
        if part.get('转场句','')!='':
            block.append('转场：'+prose(part,'转场句'))
        for original,cue in cues.get(key,[]):
            need(any(cue in row for row in block),f'{original} 对应的 {key} 精简稿遗漏选定表达 {cue}')
        actions.extend(block)
    limits=gate.MODES[mode]+'。'
    if score.get('等级') in music.LEVELS[:3]:
        limits+='不生成背景音乐。'
    if mode in ('整轨驱动','同期'):
        if any(p.get('画中画') for p in spec['镜头'].values()):
            limits+='只说普通话，现场人物仅按署名台词对口型，画外声不动嘴，听者闭嘴。'
        else:
            limits+='只说普通话，可见说话者对口型，听者闭嘴。'
    limits+=prose(spec,'画面约束')+'不加字幕、标题、卖点标签、片尾文字或英文叠字，人物外貌、发型、服装和主光方向保持一致。'
    unique_sentences('全段',style,limits)
    return '\n\n'.join(['整体风格\n'+style,'参考素材\n'+'\n'.join(anchors),'\n'.join(actions),'全片限制\n'+limits])

def plan(data,spec,folder,prompt):
    _,labels=refs(data,spec,folder)
    by_label={v:k for k,v in labels.items()}
    assets=inventory(data)
    parts=[]
    for i,text in enumerate(re.split(r'(@(?:图片|音频|视频)[0-9]+)',prompt)):
        if i%2:
            need(text in by_label,'未知引用 '+text)
            ident=by_label[text]
            parts.append({'选择资产':ident,'文件':assets[ident]['文件位置']})
        elif text:
            parts.append(text)
    return parts

def verify(parts,actual):
    """只核对独立取得的引用记录，不从纯文本推断素材关联。"""
    need(isinstance(actual,dict),'需要结构化回读')
    field(actual,'来源证据')
    files={p['选择资产']:p['文件'] for p in parts if isinstance(p,dict)}
    uploaded=actual['素材']
    need(isinstance(uploaded,list) and len(uploaded)==len(files),'素材数量不符')
    targets={}
    for item,path in zip(uploaded,files.values()):
        token=field(item,'标识')
        need(token not in targets and item['文件']==path,'素材顺序、文件或标识有误')
        targets[token]=path
    received=actual['内容']
    need(isinstance(received,list) and len(received)==len(parts),'正文或原生引用数量不符')
    for i,(expected,item) in enumerate(zip(parts,received),1):
        if isinstance(expected,str):
            need(item==expected,f'第{i}段正文不一致')
        else:
            need(isinstance(item,dict) and set(item)=={'引用'} and
                 targets.get(field(item,'引用'))==expected['文件'],
                 f'第{i}段缺少原生引用或指向错误')

def read_base(folder):
    path=folder/'制作基准.json'
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}

def write_preview(short,prompt,reason):
    # 用户看到的版本按字节保存，不能被下一次 build 静默替换。
    body=prompt.encode('utf8')
    if short.exists():
        old=short.read_bytes()
        if old==body:
            return
        need(gate.valid(reason),'剪映稿与已有预览不同，请核对差异。确需修改时用 --revision 记录改动原因')
        import hashlib
        archive=short.parent/'提示词历史'/short.stem/hashlib.sha256(old).hexdigest()
        archive.mkdir(parents=True,exist_ok=True)
        backup=archive/short.name
        if backup.exists():
            need(backup.read_bytes()==old,'历史稿内容不符')
        else:
            backup.write_bytes(old)
        with (archive/'改动记录.jsonl').open('a',encoding='utf8') as f:
            f.write(json.dumps({'原因':reason,'新版':hashlib.sha256(body).hexdigest()},ensure_ascii=False)+'\n')
    short.write_bytes(body)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('base','init','assets','audit','build','ready','verify'))
    cli.add_argument('directory',type=Path)
    cli.add_argument('unit',nargs='?')
    cli.add_argument('actual',nargs='?',type=Path)
    cli.add_argument('--revision',help='仅 build 使用，记录确需改稿的原因')
    args=cli.parse_args()
    folder=args.directory

    data=json.loads((folder/'执行记录.json').read_text(encoding='utf-8-sig'))
    if args.mode=='base':
        with (folder/'制作基准.json').open('x',encoding='utf8') as f:
            json.dump(gate.template(data),f,ensure_ascii=False,indent=2)
        return
    need(args.unit and Path(args.unit).name==args.unit,'须提供单元号，不能带路径')
    path=folder/('生成输入-'+args.unit+'.json')
    if args.mode=='init':
        content=template(data,args.unit)
        base=read_base(folder)
        if base:
            cfg=base['单元'][args.unit]
            content['本次产品目录']=base['本次产品目录']
            content['绑定顺序']=cfg['绑定顺序']
            content['规格']['风格']=field(base,'风格固定原句')
            content['规格'].update({k:cfg[k] for k in gate.PARAMS})
        with path.open('x',encoding='utf8') as f:
            json.dump(content,f,ensure_ascii=False,indent=2)
        return
    spec=json.loads(path.read_text(encoding='utf8'))
    need(spec['单元']==args.unit,'单元号不符')
    if args.mode=='assets':
        base=read_base(folder)
        need(base,'请先建立制作基准')
        print(*refs(data,spec,folder,base)[0],sep='\n')
        return
    base=read_base(folder)
    director,prompt=render(data,spec,folder)
    full=path.with_suffix(".导演稿.txt")
    short=path.with_suffix(".剪映稿.txt")
    if args.mode=='audit':
        print('输入检查通过，仍需审稿和实际回读')
        return
    parts=plan(data,spec,folder,prompt)
    steps=path.with_suffix('.录入步骤.json')
    score=music.read(folder) if (folder/'拆解与迁移.json').exists() else {}
    source_audio={k:score[k] for k in ('文件校验','等级') if k in score}
    stamp=gate.fingerprint([director,prompt,spec,source_audio],parts,base,data['台词表'])
    review=folder/('导演复核-'+args.unit+'-'+stamp+'.json')
    keys=spec['镜头'].keys()
    if args.mode=='build':
        write_preview(short,prompt,args.revision)
        full.write_text(director,encoding='utf8')
        print('内部导演稿',full,'剪映稿',short,len(prompt),'字符')
        if not review.exists():
            with review.open('x',encoding='utf8') as f:
                json.dump(gate.review_template(keys,stamp),f,ensure_ascii=False,indent=2)
        print('仅供审稿，未放行。独立复核填写',review)
        return
    require_timing(spec)
    need(review.is_file(),'须先 build 并复核当前版本')
    need(full.read_text(encoding='utf8')==director and short.read_text(encoding='utf8')==prompt,'审阅文本已被改写')
    gate.check_review(json.loads(review.read_text(encoding='utf8')),keys,stamp)
    if args.mode=='ready':
        steps.write_text(json.dumps(parts,ensure_ascii=False,indent=2),encoding='utf8')
        print(steps,'仅可录入，不授权生成，仍需实际回读和用户确认。')
    else:
        need(json.loads(steps.read_text(encoding='utf8'))==parts,'录入步骤已变化')
        need(args.actual and args.actual.suffix=='.json' and
             args.actual.resolve() not in (steps.resolve(),path.resolve()),'须提供独立的引用回读 JSON')
        actual=json.loads(args.actual.read_text(encoding='utf8'))
        verify(parts,actual)
        gate.check_settings(actual,base,args.unit)
        print('回读记录的正文与逐处引用一致。规格一致，仍需核对来源证据及本批授权。')

if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,ArithmeticError,AttributeError) as e:
        raise SystemExit('停止准备视频：'+str(e))
