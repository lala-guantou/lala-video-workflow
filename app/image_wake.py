"""只读剪映本地画布。图片到齐只唤醒原对话核验，不调用生成或支付接口。"""
import json, sqlite3, re, sys
from pathlib import Path
import v1

DRAFTS=Path.home()/'Movies/JianyingPro/User Data/Projects/com.lveditor.draft'
DB=v1.ROOT/'运行/test.db'

def pending(project,rev,thread):
    def read(label):
        return json.loads(v1.file(project,f'补图{label}-v{rev}.json').read_text())
    req,rec,card=read('请求'),read('回执'),read('待本人确认')
    v1.require(req['hostConversationId']==thread and req['requestId']==rec['requestId']
               and rec['rev']==card['rev']==rev and rec['taskId']==card['taskId']
               and all(q['kind']=='hub' and q['workspaceId']==rec['workspaceId'] for q in (req,rec,card))
               and rec['taskId'] and rec['workspaceId'],'绑定不符')
    i=card['interaction']
    v1.require(card['cardShown'] is True and i['type']=='commerce' and i['status']=='active'
               and i['requiresUserAction'] is True and card['heartbeat']['state']=='needs_input','不是原生等待卡')
    spec=re.fullmatch(r'本次将生成 ([1-9][0-9]*) 张图片，点击确认继续生成',card.get('description',''))
    count=int(spec[1]) if spec else card['imageCount']
    v1.require(card.get('imageCount',count)==count,'图片数量不一致')
    v1.require(type(count) is int and count==1,'图片数量与单次授权不符')
    return rec['workspaceId'],rec['taskId'],count

def ready(root,workspace,task,count):
    index=json.loads(v1.file(root,'root_meta_info.json').read_text())
    matches=[Path(m['draft_fold_path']) for m in index['all_draft_store'] if m.get('draft_id')==workspace]
    if len(matches)!=1:return
    draft=matches[0]
    if draft.parent!=root or draft.resolve()!=draft:return
    if json.loads(v1.file(draft,'draft_meta_info.json').read_text())['draft_id']!=workspace:return
    paths=[]
    for f in draft.glob('ai_creation_canvas/canvas-*.json'):
        canvas=json.loads(v1.file(draft,f.relative_to(draft)).read_text())
        for n in canvas['document']['nodes']:
            a=n['data']
            if (a.get('trackingMetadata') or {}).get('materialTaskId')!=task:continue
            if n['type']!='image' or a['status']!='ready':return
            rel=Path(a['material']['localPath'])
            if rel.parent!=Path('materials/image'):return
            paths.append(v1.file(draft,rel))
    if len(paths)==len(set(paths))==count:
        return [str(p) for p in sorted(paths)]

def check(d,t,root):
    job,rev=t['job'],t['rev']
    v1.require(re.fullmatch('[a-f0-9]{12}',job),'项目编号异常')
    project=Path(v1.config()['projects'])/job
    if not (project/f'补图待本人确认-v{rev-1}.json').exists():return
    key=pending(project,rev-1,t['thread'])
    files=ready(root,*key)
    if not files:return
    with d:
        d.execute('BEGIN IMMEDIATE')
        now=v1.task(d,job)
        if not now or (now['phase'],now['state'],now['rev'])!=(t['phase'],'blocked',rev):return
        if not d.execute('select 1 from video_threads where job=? and thread=? and verified=1 and ticket is null',(job,t['thread'])).fetchone():return
        if d.execute("select 1 from instant_runs where job=? and state='running'",(job,)).fetchone():return
        x=json.loads(now['payload'])
        v1.require(any(r['kind']=='图片' and r['task']==key[1] for r in x.get('receipts',[])),'缺少本案已确认的图片任务回执')
        v1.require(not x.get('finish_only') and x['skills']==v1.locks() and pending(project,rev-1,t['thread'])==key,'规则或绑定已变化')
        d.execute('create table if not exists image_wakes(task text primary key,job text,rev integer)')
        if not d.execute('insert or ignore into image_wakes values(?,?,?)',(key[1],job,rev)).rowcount:return
        x['image_check']=dict(workspaceId=key[0],taskId=key[1],files=files,rev=rev+1,
            instruction='只查原任务 get_task，核对已落盘原图。不得重提、代确认或生成视频。')
        return v1.move(d,now,t['phase'],'queued',x,'剪映工程里已找到本批图片，正在核对原图和任务结果。无需手动保存。',x['image_check'])

def scan(d,root):
    d.row_factory=sqlite3.Row
    for t in d.execute("""select v.*,b.thread from v1_tasks v join video_threads b on b.job=v.job
      where b.verified=1 and b.thread is not null and b.ticket is null
      and v.phase in ('make','repair') and v.state='blocked'""").fetchall():
        try:check(d,t,root)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as e:
            print(t['job'],type(e).__name__,str(e)[:130],file=sys.stderr)

if __name__=='__main__':
    with sqlite3.connect(DB.as_uri()+'?mode=rw',uri=True,timeout=10) as db:scan(db,DRAFTS)
