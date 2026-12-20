"""本地商品目录和首次设置。此模块不调用飞书或剪映。"""
import hashlib, json, os, re, tempfile, unicodedata
from pathlib import Path

HOME = Path.home()
CONFIG = HOME / '.codex/skills/_lala_shared/config.json'
GROUPS = ('产品图', '角色定妆图', '场景图')
TEXT = ('商品名称','品牌与规格','核心卖点','目标人群与痛点场景','使用限制')
IMAGES = {'.png','.jpg','.jpeg','.heic','.webp'}
PRESETS = {
    '1': ('Seedance 2.0 Fast','480P',15,False),
    '2': ('Seedance 2.6 Flash','720P',30,True),
    '3': ('PixVerse','480P',60,True)
}

def workspace():
    return Path(json.loads(CONFIG.read_text())['workspace'])

def settings():
    return workspace()/'制作设置.json'

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def name(value):
    value = unicodedata.normalize('NFC',value.strip())
    if not re.fullmatch(r'[^/\\:\x00-\x1f]{1,80}', value) or value.startswith('.'):
        raise ValueError('请提供有效的本地商品文件夹名')
    return value

def safe_dir(path):
    if not path.is_absolute() or not path.is_dir() or path.resolve(strict=True)!=path:
        raise ValueError('请使用真实本地目录，不能使用链接')
    return path

def init_product(root, product):
    root = Path(root).expanduser().absolute()
    root.mkdir(parents=True,exist_ok=True)
    product = name(product)
    folder = safe_dir(root)/product
    folder.mkdir(exist_ok=True)
    safe_dir(folder)
    for group in GROUPS:
        (folder/group).mkdir(exist_ok=True)
        safe_dir(folder/group)
    path = folder/'商品资料.json'
    if not path.exists():
        with path.open('x') as f:
            json.dump({k: product if k=='商品名称' else '' for k in TEXT}, f, ensure_ascii=False,indent=2)
    print('本地商品目录已准备好，请核对商品资料.json 和产品图', folder)

def profile():
    return validate_config(json.loads(settings().read_text()))

def validate_config(cfg):
    if not isinstance(cfg,dict) or not isinstance(cfg.get('default_product'),str):
        raise ValueError('请先核对本机商品和制作偏好')
    if cfg['default_product']:name(cfg['default_product'])
    if (not all(isinstance(cfg.get(k),str) and cfg[k].strip() and cfg[k].isprintable()
                for k in ('image_model','video_model','resolution','ratio','source'))
        or not re.fullmatch('[1-9][0-9]*[pP]',cfg['resolution'])
        or not re.fullmatch('[1-9][0-9]*:[1-9][0-9]*',cfg['ratio'])
        or type(cfg.get('single')) is not bool
        or any(type(cfg.get(k)) is not int or cfg[k]<=0 for k in ['seconds','limit'])
        or (cfg['single'] and cfg['seconds']!=cfg['limit'])):
        raise ValueError('制作设置不完整，请用 install.py preferences 核对')
    safe_dir(Path(cfg['source']))
    return cfg

def preferences():
    if settings().exists():
        print('将为新任务更新设置，已建项目保留原设置。')
    def ask(label, default):
        return input(f'{label} [{default}] ').strip() or default
    source=Path(ask('商品资料根目录', workspace()/'商品资料')).expanduser().absolute()
    safe_dir(source)
    default=input('默认商品文件夹名，留空则每条指定商品 ').strip()
    if default:default=name(default)
    image=ask('图片模型','Seedream 4.5')
    key=ask('视频方案 1 分段 2 一次30秒 3 一次60秒 4 自定','1')
    if key in PRESETS:
        model,resolution,limit,single=PRESETS[key]
        if key=='3':model=ask('请按剪映显示输入 PixVerse 完整版本名',model)
        if key=='3' and not model.casefold().startswith('pixverse'):
            raise ValueError('其他模型请用自定方案')
    elif key=='4':
        model=input('视频模型全名 ').strip()
        resolution=input('清晰度，如 720P ').strip()
        limit=int(input('每个生成单元最长秒数 '))
        choice=ask('整条一次生成？y/n','n').lower()
        if choice not in ('y','n'):raise ValueError('请输入 y 或 n')
        single=choice=='y'
    else:
        raise ValueError('视频方案无效')
    seconds=limit if single else int(ask('整片目标秒数，含转场和片尾','30'))
    ratio=ask('视频画幅','9:16')
    cfg=dict(source=str(source),default_product=default,image_model=image,video_model=model,
             resolution=resolution,limit=limit,seconds=seconds,ratio=ratio,single=single)
    validate_config(cfg)
    print('本地商品根目录',source,'默认商品',default or '未指定')
    print('图片',image,'视频',model,resolution,ratio,'整片',seconds,'秒，每单元最多',limit,'秒，单次一条。保存不授权生成。')
    if input('确认保存到本地？[y/N] ').strip().lower()!='y':
        raise SystemExit('未保存，不连接飞书')
    with tempfile.NamedTemporaryFile('w',dir=workspace(),delete=False) as f:
        json.dump(cfg,f,ensure_ascii=False,indent=2)
    os.replace(f.name,settings())

def lookup(product, source=None):
    product=name(product)
    root=safe_dir(Path(source if source else profile()['source']))
    folder=safe_dir(root/product)
    doc=folder/'商品资料.json'
    def verify(path):
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_nlink!=1 or not path.stat().st_size:
            raise ValueError('请核对文件，不能使用链接或空文件')
        return sha(path)
    hashes={doc.name:verify(doc)}
    fields=json.loads(doc.read_text(encoding='utf-8-sig'))
    if not isinstance(fields,dict) or any(not isinstance(fields.get(k),str) or not fields[k].strip() for k in TEXT):
        raise ValueError('商品资料缺项，请补齐商品名、品牌与规格、核心卖点、目标人群与痛点场景、使用限制')
    if name(fields['商品名称'])!=product or set(fields)!=set(TEXT):
        raise ValueError('请核对商品名和模板字段，商品名须与目录名一致')
    files={k:[] for k in GROUPS}
    for group in GROUPS:
        sub=folder/group
        if group!='产品图' and not sub.exists():continue
        for p in sorted(safe_dir(sub).iterdir()):
            if p.name=='.DS_Store':continue
            if p.suffix.lower() not in IMAGES:raise ValueError('图片目录只放本商品的图片，不能含其他目录')
            rel=str(p.relative_to(folder))
            hashes[rel]=verify(p)
            files[group].append(rel)
    if not files['产品图']:raise ValueError('缺少本商品真实产品图')
    version=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    return dict(record=product,folder=product,version=version,fields=fields,files=files,hashes=hashes,
                original_names={k:Path(k).name for k in hashes})

def check_all():
    cfg=profile()
    root=Path(cfg['source'])
    choices=[p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith('.') and (p/'商品资料.json').is_file()]
    if not choices:raise ValueError('尚无本地商品，请先运行 init-product 并补齐资料')
    if cfg['default_product']:lookup(cfg['default_product'])
    for product in choices:lookup(product)
    print('本地商品资料及图片清单检查通过',len(choices),'项，图片内容须在制作前实看')
