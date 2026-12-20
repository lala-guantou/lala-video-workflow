"""从本次剪映任务已落盘的原工程读取视频，不请求系统界面权限。"""
import json, os, shutil, sqlite3, sys, tempfile
from pathlib import Path
import v1
from image_wake import DRAFTS

def source(root, r):
    index=json.loads(v1.file(root,'root_meta_info.json').read_text())
    draft,=[Path(item['draft_fold_path']) for item in index['all_draft_store']
            if item.get('draft_id')==r['workspaceId']]
    v1.require(draft.parent==root and draft.resolve()==draft,'工程路径不符')
    v1.require(json.loads(v1.file(draft,'draft_meta_info.json').read_text())['draft_id']==r['workspaceId'],'工程已变化')
    nodes=[]
    for f in (draft/'ai_creation_canvas').glob('canvas-*.json'):
        doc=json.loads(v1.file(draft,f.relative_to(draft)).read_text())['document']
        nodes.extend(n for n in doc['nodes'] if n['id']==r['node_id'] and n['type']=='video')
    v1.require(len(nodes)==1,'未匹配唯一视频节点')
    a=nodes[0]['data']
    v1.require(a['generateTask']['taskId']==r['task_id'] and a['status']=='ready','原任务未完成或节点已变化')
    m=a['material']
    rel=Path(m['localPath'])
    v1.require(m['type']=='video' and rel.parent==Path('materials/video') and rel.suffix.lower()=='.mp4','原件路径不符')
    f=v1.file(draft,rel)
    v1.require(f.stat().st_size==m['size']>0,'文件未写完')
    return f

def collect(root,project,r,name):
    v1.require(Path(name).name==name and name.endswith('.mp4'),'仅允许本案内的 MP4 文件名')
    src=source(root,r)
    sha=v1.digest(src)
    dest=project/name
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=project) as work:
            tmp=Path(work)/name
            shutil.copyfile(src,tmp)
            v1.require(v1.digest(tmp)==sha and source(root,r)==src and v1.digest(src)==sha,'核对期间原件变化')
            tmp.chmod(0o400)
            os.link(tmp,dest)
    v1.require(v1.digest(v1.file(project,name))==sha,'同名文件已存在且内容不同，已保留')
    return dict(file=name,sha256=sha,bytes=dest.stat().st_size)

def bound(d,thread,receipt,name):
    row=v1.binding(d)
    p=Path(v1.config()['projects'])/row['job']
    v1.require(p.resolve(strict=True)==p,'任务目录不符')
    r=json.loads(v1.file(p,receipt).read_text())
    x=json.loads(row['payload'])
    v1.require(row['phase'] in ('make','repair') and r['once'] is True and thread==r['hostConversationId']
               and x['receipts'][-1]==dict(kind='视频',unit=r['unit'],task=r['task_id'])
               and d.execute('select 1 from v1_spend where job=? and receipt=?',(row['job'],r['task_id'])).fetchone(),'本轮绑定或回执不符')
    return collect(DRAFTS,p,r,name)

if __name__=='__main__':
    with sqlite3.connect((v1.ROOT/'运行/test.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        print(v1.js(bound(db,os.environ['CODEX_THREAD_ID'],*sys.argv[1:])))
