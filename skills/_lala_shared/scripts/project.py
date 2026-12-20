"""创建或检查本项目的可导入记录，拒绝覆盖和未知字段。"""
import argparse
import json
import shutil
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
FORM = ASSETS / '项目执行表.html'
# 与表单共用唯一的字段定义
columns = json.JSONDecoder().raw_decode(
    FORM.read_text(encoding='utf-8').split('const fields=', 1)[1])[0]
if len(columns) != 13:
    raise ValueError('表格结构已变，请先同步手册')
def release_checks(data):
    """核对交付所需的记录关联。程序不判断画面或声音质量。"""
    errors = []
    def issue(label, message):
        errors.append(f'{label}　{message}')

    def required(row, label, keys):
        for k in keys.split():
            v = row.get(k, '').strip()
            if not v or v in ('无','不适用','未知','-','—') or v.startswith(('待','未验','未做','未核','未测','未看','未听','未检')):
                issue(label, f'需实填 {k}')

    def rows(key):
        return [{k:v.strip() for k,v in r.items()} for r in data[key]
                if any(v.strip() for v in r.values())]

    def index(table, key):
        result = {}
        for i,r in enumerate(rows(table),1):
            label = f'{table} 第{i}条'
            ident = r.get(key, '')
            if not ident or ident in result:
                issue(label, f'{key} 为空或重复')
            else:
                result[ident] = r
        return result

    delivery = rows('交付表')
    if len(delivery)!=1:
        issue('交付表','请只保留当前候选版本，历史另存')
    final = delivery[0] if delivery else {}
    required(final,'交付表','文件 版本 时长与分辨率 音画验收人 最终母版版本')
    for k in ('结构','内容','技术','合规','全片原速复看'):
        if final.get(k)!='通过':
            issue('交付表', f'{k} 缺少通过记录')
    for k in ('语言与音色试听','电平与时间轴复核','标签与演示同步','产品比例和包装','手机复看'):
        status, _, evidence = final.get(k,'').partition('｜')
        allowed = ('通过',) if k=='手机复看' else ('通过','不适用')
        if status not in allowed or not evidence.strip():
            issue('交付表', f'{k} 缺通过记录或依据')
    if final.get('正式版或审片版') not in ('候选正式版','正式版'):
        issue('交付表','尚非候选正式版')
    shots = index('分镜表','镜号')
    if not shots:
        issue('分镜表','没有镜头')
    lines = index('台词表','句号编号')
    sync = index('口型表','句号编号')
    reports = index('复盘表','镜号')
    speaking = set()
    visible = set()
    for ident,row in lines.items():
        label = f'台词 {ident}'
        required(row,label,'镜号 角色 实际读法 实测入出点 母版版本')
        if row.get('是否锁音')!='是':
            issue(label,'未锁音')
        if final.get('语言与音色试听','').startswith('不适用') or final.get('电平与时间轴复核','').startswith('不适用'):
            issue(label,'有对白时必须试听和复核电平及时间轴')
        if row.get('母版版本')!=final.get('最终母版版本'):
            issue(label,'对白母版已变，请复听')
        shot = row.get('镜号')
        speaking.add(shot)
        if shot not in shots:
            issue(label,'找不到对应镜头')
        if row.get('是否可见口型') not in ('是','否'):
            issue(label,'须按最终画面填写是否可见口型')
        if row.get('是否可见口型')!='是':
            continue
        visible.add(ident)
        r = sync.get(ident)
        if not r:
            issue(label,'可见对白没有口型记录')
            continue
        required(r,label,'时间码 可见程度 首个声音与动作 中间重音与嘴型 末字与回落 生成片三点记录 导出片三点记录 帧率 偏移帧数 审核人 最终母版版本')
        if (r.get('角色'),r.get('镜号'),r.get('最终母版版本'))!=(row.get('角色'),shot,row.get('母版版本')):
            issue(label,'口型记录角色、镜号或母版不符')
        if r.get('是否串人')!='否' or r.get('导出复检')!='通过':
            issue(label,'串人或最终口型未通过')
        if r.get('原片结论') not in ('通过','待修'):
            issue(label,'原片结论需写通过或待修')
        if r.get('原片结论')=='待修':
            required(r,label,'处理方式')
    for ident in set(sync)-visible:
        issue(ident,'口型记录无对应可见台词，复核可见性或另存旧版本')
    for key,s in shots.items():
        required(s,key,'单元号 起止秒 观众要看懂什么 必拍动作与验收标准')
        if s.get('是否有对白')!=('是' if key in speaking else '否'):
            issue(key,'对白标记与台词记录不一致')
        row = reports.get(key,{})
        required(row,key,'必须出现的动作 实际画面与声音 静音遮字结论')
        if row.get('复检结论')!='通过':
            issue(key,'镜头验收未通过')
        if row.get('通过或待修') not in ('通过','待修'):
            issue(key,'初验需写通过或待修')
        if row.get('通过或待修')=='待修':
            required(row,key,'修正方式')
    for ident in set(reports)-set(shots):
        issue(ident,'复盘记录找不到镜头')
    shotids=list(shots)
    pairs={(a,b) for a,b in zip(shotids,shotids[1:]) if shots[a].get('单元号')!=shots[b].get('单元号')}
    seen=set()
    for i,r in enumerate(rows('接点表'),1):
        label=f'接点 {i}'
        required(r,label,'前后镜号 切点秒数 上段结束状态 下段起始状态 衔接方式 音频切点')
        if r.get('验收')!='通过':
            issue(label,'未通过')
        pair = tuple(r.get('前后镜号','').split('→'))
        if pair not in set(zip(shotids,shotids[1:])) or pair in seen:
            issue(label,'接点重复或不是相邻镜号')
        seen.add(pair)
    for a,b in sorted(pairs-seen):
        issue(f'{a}→{b}','缺少跨单元接点记录')
    return errors

parser = argparse.ArgumentParser(description=__doc__)
modes = parser.add_subparsers(dest='action', required=True)
new = modes.add_parser('init')
for key in ('directory','name','reference','image','benefit'):
    new.add_argument(key)
modes.add_parser('output-dir',help='成片确认后创建本案导出目录').add_argument('directory')
check=modes.add_parser('check')
check.add_argument('directory')
check.add_argument('--release', action='store_true', help='审查候选正式版关键签收及镜号、句号、版本关联')
args = parser.parse_args()
folder = Path(args.directory).expanduser()
record = folder / '执行记录.json'
if args.action == 'output-dir':
    out=folder/'成片'
    if not record.is_file() or out.is_symlink():
        parser.error('须使用本案项目目录，不得通过链接导出')
    out.mkdir(exist_ok=True)
    print(out.resolve())
elif args.action == 'init':
    data = {k:[dict.fromkeys(v, '')] for k,v in columns.items()}
    data['项目总表'][0].update(片名=args.name,版本='01',核心卖点=args.benefit)
    data['参考总表'][0]['来源'] = args.reference
    if args.image.strip():
        data['资产表'][0].update(编号='P01',类型='产品',名称='用户产品图',文件位置=args.image)
    if any(set(rows[0]) != set(columns[k]) for k,rows in data.items()):
        parser.error('表格字段发生变化，未写入项目')
    folder.mkdir(parents=True,exist_ok=False)
    for f in ASSETS.glob('*.html'):
        shutil.copyfile(f,folder/f.name)
    record.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    status='待核对原片与产品素材' if args.reference.strip() else '待核对本案已有文件与任务范围'
    (folder/'进度.md').write_text(
        '# '+args.name+'\n\n当前阶段：'+status+'\n\n已确认范围与证据：\n\n资产、台词、母版与镜头版本：\n\n付费授权、上限及已用次数：无\n\n项目与任务编号：\n\n待解决项与下一步：\n\n交付路径及复检结论：\n', encoding='utf-8')
    print(record)
else:
    data = json.loads(record.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict) or set(columns)!=set(data):
        parser.error('记录表名不齐或不匹配')
    for k,cols in columns.items():
        if not isinstance(data[k],list) or not data[k]:
            parser.error(k+' 缺记录')
        for i,row in enumerate(data[k],1):
            if not isinstance(row,dict) or set(row)-set(cols) or not all(isinstance(v,str) for v in row.values()):
                parser.error(f'{k} 第{i}条字段名或字段类型有误')
            missing=[c for c in cols if not row.get(c,'').strip()]
            pending=[c for c in cols if any(x in row.get(c,'') for x in ('待核','待验','未验','待确认','待修'))]
            if (missing or pending) and not args.release:
                print(f'{k} 第{i}条　空项 {("、".join(missing) if len(missing)<len(cols) else "全行") or "无"}　待处理 {"、".join(pending) or "无"}')
    if args.release:
        problems=release_checks(data)
        out=folder.resolve()/'成片'
        final=folder/data['交付表'][0].get('文件','')
        if (out.is_symlink() or final.is_symlink() or final.resolve().parent!=out
                or not final.is_file() or not final.stat().st_size):
            problems.append('正式文件须实际保存在本案的成片文件夹内')
        if (folder/'拆解与迁移.json').exists() or any(row.get('来源','').strip() for row in data['参考总表']) or any(row.get('段号','').strip() for row in data['原片逐段']):
            import music,story
            try:
                migration=json.loads((folder/'拆解与迁移.json').read_text(encoding='utf8'))
                story.check(data,migration,'script',folder)
                music.check(folder,data,migration,'release')
            except (OSError,ValueError,KeyError,TypeError,IndexError,ArithmeticError) as e:
                problems.append('配乐或分镜复核失败 '+str(e))
        if problems:
            print('暂不签收正式版')
            print(*problems,sep='\n')
            raise SystemExit(1)
        print('关键验收记录一致。仍以最终文件实际复看为准。')
    else:
        print('这里只检查表结构和缺项，不能判定内容或成片通过。')
