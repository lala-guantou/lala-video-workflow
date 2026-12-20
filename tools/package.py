"""Build from a clean distribution tree only. Do not zip a deployment."""
from pathlib import Path
import hashlib,zipfile,re,tempfile,subprocess,sys
root=Path(__file__).resolve().parents[1]
dst=root.parent/'lala-video-workflow.zip'
files=[]
shared=root/'skills/_lala_shared'
extra_files={shared/'assets/项目执行表字段.json',shared/'templates/项目执行表.html.in'}
for p in sorted(root.rglob('*')):
    rel=p.relative_to(root)
    if '__pycache__' in rel.parts or '.git' in rel.parts or p.name=='.DS_Store':continue
    if p.is_symlink():raise ValueError(rel)
    if p.is_dir():continue
    if rel.parts[0] not in ('LICENSE','NOTICE.md','CONTRIBUTING.md','docs','README.md','AGENTS.md','.gitignore','install.py','setup.command','app','base','tests','skills','tools'):raise ValueError(rel)
    if p.name in ('local.json','base.json','config.json','制作设置.json','商品资料.json') or p.name.startswith('.env') or {'运行','node_modules','产品','商品资料','项目','成片'}&set(rel.parts):raise ValueError(rel)
    if 'vendor' not in rel.parts:
        if p not in extra_files and p.suffix not in ['.svg','.py','.md','.html','.command','.mjs','.swift','.yaml'] and p.name not in ('.gitignore','LICENSE'):raise ValueError(rel)
        if re.search(r'/Users[/][^/\s]+/|/private/var[/]|(?:ou|oc|om)_[a-f0-9]{20,}|cli_[a-z0-9]{14,}|tbl[a-zA-Z0-9]{12,}|-----BEGIN[ ][^\n]*PRIVATE KEY|https://my\.feishu\.cn/base/[A-Za-z0-9]{12,}',p.read_text()):raise ValueError(rel)
    files.append(p)
if not extra_files.issubset(files):raise ValueError('缺少项目字段或离线表单模板')
subprocess.run([sys.executable,'-B',shared/'scripts/handbook.py','--check'],check=True)
with tempfile.TemporaryDirectory(dir=root.parent) as t:
    tmp=Path(t)/dst.name
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in files:z.write(p,'lala-video-workflow/'+str(p.relative_to(root)))
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None:raise ValueError('ZIP 校验失败')
    tmp.replace(dst)
print(dst,len(files),dst.stat().st_size,hashlib.sha256(dst.read_bytes()).hexdigest())
