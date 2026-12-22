"""按任务隔离本地商品资料和已选图片。只允许本案材料进入生成节点。"""
from pathlib import Path
import shutil,tempfile,os
from products import sha,GROUPS,IMAGES

def checked(root,rel):
    p=root/rel
    if p.resolve(strict=True)!=p or root not in p.parents or not p.is_file() or p.stat().st_nlink!=1:
        raise ValueError('禁止引用其他任务、链接文件或共享硬链接')
    return p

def snapshot(products,job,info,source_root):
    products=products.resolve(strict=True)
    source=source_root/info['folder']
    if source.parent!=source_root or source.resolve(strict=True)!=source:
        raise ValueError('商品源目录越界')
    files={k:list(info['files'].get(k,[])) for k in GROUPS}
    names=[rel for group in GROUPS for rel in files[group]]
    if not files['产品图'] or any(Path(k).suffix.lower() not in IMAGES or '..' in Path(k).parts or Path(k).is_absolute() for k in names):
        raise ValueError('商品图片无效')
    if '商品资料.json' in info['hashes']:names.append('商品资料.json')
    hashes={k:info['hashes'][k] for k in names}
    folder=products/('任务-'+job+'-'+info['version'][:24])
    if folder.parent!=products or folder.is_symlink():raise ValueError('任务商品目录越界')
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=products) as tmp:
            stage=Path(tmp)/'snapshot';stage.mkdir()
            for rel,h in hashes.items():
                src=checked(source,rel)
                dest=stage/rel;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dest)
                if sha(dest)!=h:raise ValueError('复制商品图时原件已变化')
                dest.chmod(0o400)
            stage.rename(folder)
    if folder.resolve(strict=True)!=folder or any(p.is_symlink() for p in folder.rglob('*')) or {str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file()}!=set(hashes):
        raise ValueError('任务商品目录存在非本案文件')
    for rel,h in hashes.items():
        if sha(checked(folder,rel))!=h:raise ValueError('任务商品图已变化')
    return dict(info,folder=folder.name,files=files,hashes=hashes,original_names={k:v for k,v in info.get('original_names',{}).items() if k in hashes})

def validate(project,product,approved,paths):
    local={}
    for path in paths:
        p=Path(path)
        if product in p.parents:
            k=str(p.relative_to(product))
            if k not in approved or sha(checked(product,k))!=approved[k]:raise ValueError('未登记的商品素材')
        else:
            p=checked(project,p)
            local.setdefault(p.stat().st_size,set()).add(sha(p))
    if not local:return
    # 目录外路径由 checked 拒绝，另对本案已复制的历史输出做逐字节指纹检查。
    roots=[project.parent,product.parent]
    if product.parent.name==project.name:
        roots.append(product.parent.parent)
    for root in roots:
        for folder in root.iterdir():
            if folder in (project,product,product.parent) or folder.is_symlink() or not folder.is_dir():continue
            for parent,dirs,files in os.walk(folder):
                for name in files:
                    p=Path(parent)/name
                    if p.is_symlink() or not p.is_file():continue
                    size=p.stat().st_size
                    if size in local and sha(p) in local[size]:
                        raise ValueError('素材与其他项目或未选用的库存文件完全相同，已阻止复用')
