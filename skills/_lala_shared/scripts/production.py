"""生成前的结构、锁音和成稿复核。只读取本地记录，不访问剪映。"""
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

SIZES='大远景 远景 全景 全身 中全景 中景 中近景 近景 特写 大特写 微距 极特写'.split()
CARDS={'角色':'气质 动作习惯 声音设定','场景':'空间与地标 主光与机位','产品':'尺度与依据 展示角度与握法'}
MODES={'同期':'同期发声，每句只说一次','整轨驱动':'按所绑母版切片驱动，台词仅定位，禁止另念',
       '后期整轨':'不生成对白，按全片母版后配，台词仅定位，人物不得开口说话',
       '无对白':'全员闭嘴，不生成对白'}
PARAMS='模型 清晰度 画幅 参考模式'.split()
REVIEW='表演与动作 声画与切点 选案与风格'.split()
EMPTY={'','同上','按上述构图','见上','待定','待填','按分镜','按上镜','略','—','-'}
def valid(value):
    return isinstance(value,str) and value.strip() not in EMPTY

def script_snapshot(data):
    """只锁创意和表演，实测配音、素材路径和验收记录仍可更新。"""
    fields={'分镜表':'单元号 镜号 起止秒 单元内起止秒 观众要看懂什么 景别机位运镜转场 动作手势表情与视线 声音来源与动作时间 产品露出与特写 卖点与字幕 必拍动作与验收标准',
            '台词表':'镜号 句号编号 角色 字幕原文 实际读法 口音与情绪 是否可见口型'}
    return {table:[{k:row.get(k,'') for k in keys.split()} for row in data[table] if row.get('镜号')]
            for table,keys in fields.items()}

def check_snapshot(data,base):
    saved=base.get('定稿对照')
    if not isinstance(saved,dict):
        raise ValueError('缺少定稿对照，按第12章从已定分镜和台词补录')
    for name,rows in script_snapshot(data).items():
        locked=saved.get(name)
        if not isinstance(locked,list) or len(locked)!=len(rows):
            raise ValueError(name+' 行数与定稿不符')
        for row,old in zip(rows,locked):
            for k,v in row.items():
                if not isinstance(old,dict) or old.get(k)!=v:
                    raise ValueError(name+' '+row['镜号']+' 与定稿不符 '+k)

def template(data):
    cards={}
    for asset in data['资产表']:
        kind=asset.get('类型')
        if kind=='人物':
            kind='角色'
        if kind in CARDS and asset.get('关联镜号')!='仅核对':
            cards[asset['编号']]={'原句':asset['固定描述原句'],**dict.fromkeys(CARDS[kind].split(),'')}
            if kind=='角色':
                cards[asset['编号']]['外形对照']=dict(来源='',依据='',原帧='',原帧校验='',必须保留=[],可调整='',禁止偏离='',并排复核='',定妆校验='',结论='')
            if kind in ('角色','产品'):
                cards[asset['编号']].update(首次出场形态='',图中形态='',改造前原图编号='')
    units=dict.fromkeys(s['单元号'] for s in data['分镜表'] if s.get('单元号'))
    return {'本次产品目录':'','风格固定原句':'','光色固定原句':'','声音方式':'','声音方案原文':data['创意总表'][0]['声音路线'],
            '定稿对照':script_snapshot(data),'固定卡':cards,'保留表达':{s['镜号']:dict(画面=[],台词=[]) for s in data['分镜表'] if s.get('镜号')},'单元':{u:{**dict.fromkeys(PARAMS,''),'秒数':'','条数':1,'绑定顺序':[]} for u in units}}

def time(value):
    start,end=map(Decimal,value.split('–'))
    if not start.is_finite() or not end.is_finite() or not 0<=start<end:
        raise ValueError('无效时间 '+value)
    return start,end

def problems(data,spec,base):
    errors=[]
    unit=spec['单元']
    shots=[s for s in data['分镜表'] if s.get('单元号')==unit]
    ids={s['镜号'] for s in shots}
    units={s['单元号'] for s in data['分镜表'] if s.get('单元号')}
    lines=[r for r in data['台词表'] if r.get('镜号')]
    by_id={s['镜号']:s for s in data['分镜表']}
    offsets={}
    for s in by_id.values():
        offsets.setdefault(s['单元号'],time(s['起止秒'])[0])
    if len(by_id)!=len(data['分镜表']) or any(r['镜号'] not in by_id for r in lines):
        errors.append('镜号重复或台词无法对应到镜头')
    multi=len(units)>1 and bool(lines)
    header=spec['规格']
    mode=base.get('声音方式')
    if not base:
        errors.append('未建立制作基准，参数、固定卡及声音方式尚未锁定')
    if len(units)==1 and lines and mode!='同期':
        errors.append('单段对白使用同期声')
    if mode not in MODES or (multi and mode not in ('整轨驱动','后期整轨')) or (bool(lines)==(mode=='无对白')):
        errors.append('多单元对白须统一整轨' if multi else '声音方式与台词不符')
    if '声音路线' in header:
        errors.append('移除单元自写声音路线，改由全片声音方式生成')
    if '光色固定原句' in header:
        errors.append('光色须由制作基准统一提供')
    if base:
        if len(ids)!=len(shots) or not shots:
            errors.append('单元无镜头或镜号重复')
        if not valid(base.get('风格固定原句')) or base['风格固定原句']!=header.get('风格'):
            errors.append('风格须与全片固定原句一致')
        if not valid(base.get('光色固定原句')):
            errors.append('缺光色固定原句')
        if not valid(base.get('声音方案原文')) or base.get('声音方案原文')!=data['创意总表'][0]['声音路线']:
            errors.append('全片声音方案与定稿不符')
        if set(base['单元'])!=units or spec['本次产品目录']!=base['本次产品目录']:
            errors.append('单元范围或产品目录变化')
        cfg=base['单元'].get(unit,{})
        for key in PARAMS:
            if not valid(cfg.get(key)) or cfg[key]!=header.get(key):
                errors.append(unit+' 与基准不符 '+key)
        if cfg.get('绑定顺序')!=spec['绑定顺序']:
            errors.append(unit+' 绑定顺序变化')
        if type(cfg.get('条数')) is not int or cfg['条数']<=0:
            errors.append('生成条数须为正整数')
        for asset in data['资产表']:
            ident=asset.get('编号')
            if ident not in spec['绑定顺序']:
                continue
            kind=asset['类型']
            if kind=='人物':
                kind='角色'
            if kind not in CARDS:
                continue
            card=base['固定卡'].get(ident,{})
            if card.get('原句')!=asset['固定描述原句']:
                errors.append(ident+' 固定描述已变')
            for k in CARDS[kind].split():
                if not valid(card.get(k)):
                    errors.append(ident+' 缺少 '+k)
    cursor=Decimal(0)
    for shot in shots:
        key=shot['镜号']
        details=spec['镜头'][key]['细节']
        if details.get('景别') not in SIZES:
            errors.append(key+' 景别不明确 '+str(details.get('景别')))
        for name in ['动作主体','动作对象','转场触发','下镜承接']:
            if not valid(details.get(name)):
                errors.append(key+' 缺少 '+name)
        if details.get('用手') not in ('左手','右手','双手','双方牵手','无手部动作','非人动作'):
            errors.append(key+' 未明确用手')
        elif details['用手'] not in ('无手部动作','非人动作') and not valid(details.get('接触点与方向')):
            errors.append(key+' 缺少接触点与方向')
        try:
            a,b=time(shot['单元内起止秒'])
            cut=Decimal(str(details['切点秒']))
            if a!=cursor or not cut.is_finite() or cut!=b:
                errors.append(key+' 切点与镜头边界不一致')
            cursor=b
        except (KeyError,InvalidOperation,ValueError):
            errors.append(key+' 缺有效切点或时间')
            cursor=time(shot['单元内起止秒'])[1]
        if '转场动作与时间' in details:
            errors.append(key+' 旧转场栏须拆成触发动作、切点和下镜承接')
        if '谁说谁闭嘴' in details:
            errors.append(key+' 说话顺序须从台词表生成')
        if mode in MODES:
            expected={'整轨驱动':'母版驱动','后期整轨':'后期整轨','同期':'同期','无对白':'无对白'}[mode]
            if shot['是否有对白']=='否':
                expected='无对白'
            if shot.get('画面声音责任')!=expected:
                errors.append(key+' 声音责任应为 '+expected)
        elif multi and shot.get('画面声音责任') not in ('母版驱动','后期整轨','无对白'):
            errors.append(key+' 声音责任未对齐全片整轨')
    if base:
        try:
            if Decimal(str(cfg.get('秒数'))) != cursor:
                errors.append(unit+' 实际时长与基准不一致')
        except InvalidOperation:
            errors.append(unit+' 基准缺有效秒数')
    if mode in ('后期整轨','整轨驱动') or multi:
        voices={}
        versions=set()
        for row in lines:
            role=row['角色']
            voice=row.get('音色标识')
            version=row.get('母版版本')
            if not (row.get('是否锁音')=='是' and valid(voice) and valid(version)
                    and valid(row.get('声音样本与实听结果'))):
                errors.append(row['句号编号']+' 未锁音或缺音色、试听和母版记录')
                continue
            try:
                measured=time(row['实测入出点'])
                offset=offsets[by_id[row['镜号']]['单元号']]
                if tuple(x-offset for x in measured)!=time(row['单位内入出点']):
                    errors.append(row['句号编号']+' 实测时间与单元时间不符')
            except (KeyError,ValueError,InvalidOperation):
                errors.append(row['句号编号']+' 缺实测发声时间')
            versions.add(version)
            if voices.setdefault(role,voice)!=voice:
                errors.append(role+' 跨段换声')
            if mode=='后期整轨' and row.get('是否可见口型')!='否':
                errors.append(row['句号编号']+' 后配画外音不能包含可见口型')
        if len(set(voices.values()))!=len(voices) or len(versions)>1:
            errors.append('不同角色音色重复或母版版本不一致')
        if any(r['镜号'] in ids for r in lines):
            audio=[a for a in data['资产表'] if a['类型']=='音频' and a['编号'] in spec['绑定顺序']]
            if mode=='整轨驱动' and (not audio or not any(
                    a['版本'] in versions and all(a['编号'] in spec['镜头'][s['镜号']]['其他']
                    for s in shots if s['是否有对白']=='是') for a in audio)):
                errors.append('缺少同版本母版切片绑定')
    for row in lines:
        if row['镜号'] in ids and row.get('是否可见口型') not in ('是','否'):
            errors.append(row['句号编号']+' 需明确口型是否可见')
    return errors

def fingerprint(prompt,parts,base,lines):
    digest=hashlib.sha256(json.dumps([prompt,parts,base,lines],sort_keys=True,ensure_ascii=False).encode())
    seen=set()
    for p in parts:
        if isinstance(p,dict) and p['文件'] not in seen:
            seen.add(p['文件'])
            digest.update(hashlib.sha256(Path(p['文件']).read_bytes()).digest())
    return digest.hexdigest()

def review_template(keys,stamp):
    return {'版本指纹':stamp,'逐镜':{key:dict.fromkeys(REVIEW,'') for key in keys},'结论':''}

def check_review(doc,keys,stamp):
    if doc['版本指纹']!=stamp or set(doc['逐镜'])!=set(keys):
        raise ValueError('提示词、资产或参数有变化，重新审稿')
    for k in keys:
        for f in REVIEW:
            if not valid(doc['逐镜'][k].get(f)):
                raise ValueError(k+' 导演复核缺少 '+f)
    if len({tuple(row[f].strip() for f in REVIEW) for row in doc['逐镜'].values()})!=len(keys):
        raise ValueError('多镜复核内容完全重复，需逐镜复查')
    if doc.get('结论')!='通过':
        raise ValueError('导演复核未通过')

def check_settings(actual,base,unit):
    for k in PARAMS+['秒数','条数','绑定顺序']:
        if actual['实际规格'][k]!=base['单元'][unit][k]:
            raise ValueError('实际规格不符 '+k)
