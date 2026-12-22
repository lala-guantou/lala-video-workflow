"""macOS 提交事件触发，SQLite 持久去重。只发送固定指令，不向模型传入飞书消息。"""
import os,sys,json,sqlite3,uuid,select,fcntl,signal,subprocess,re,time
from pathlib import Path
from rpc import RPC

HERE=Path(__file__).resolve().parent
ROOT=HERE
DB=ROOT/'运行/test.db'

def connect(path):
    d=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=15)
    d.row_factory=sqlite3.Row
    return d

def setup(d):
    if d.execute('pragma journal_mode').fetchone()[0]!='delete': raise RuntimeError('数据库日志模式已变化')
    d.execute("""CREATE TABLE IF NOT EXISTS instant_runs(
       job TEXT, event TEXT, state TEXT, thread TEXT, error TEXT, touched INTEGER,
       PRIMARY KEY(job,event))""")

def pending(d,chat):
    opening=d.execute("""SELECT t.job,t.thread,'open' AS event
      FROM video_threads t JOIN jobs j ON j.id=t.job
      WHERE j.chat=? AND t.thread IS NULL AND t.verified=0 AND t.ticket IS NULL
      AND NOT EXISTS(SELECT 1 FROM instant_runs i WHERE i.job=t.job AND i.event='open')""",(chat,)).fetchall()
    revised=d.execute("""SELECT t.job,t.thread,'v1-'||v.rev AS event
      FROM v1_tasks v JOIN video_threads t ON t.job=v.job JOIN jobs j ON j.id=v.job
      WHERE j.chat=? AND t.ticket IS NULL AND t.verified=1 AND t.thread IS NOT NULL
        AND v.state='queued'
        AND NOT EXISTS(SELECT 1 FROM instant_runs i WHERE i.job=t.job
          AND (i.event='v1-'||v.rev OR i.state='running'))
      ORDER BY t.rowid""",(chat,)).fetchall()
    return opening+revised
def revision(event):
    match=re.fullmatch(r'v1-([0-9]+)',event)
    return int(match[1]) if match else None

def report(d,entry,error):
    rev=revision(entry['event'])
    if rev is None:
        if error:
            import v1
            t=v1.task(d,entry['job'])
            if t and t['phase']=='intake':
                v1.move(d,t,'intake','blocked',json.loads(t['payload']),'未能建立独立对话，请检查 Codex 登录与权限。')
    else:
        if str(ROOT) not in sys.path:
            sys.path.insert(0,str(ROOT))
        import v1
        v1.finished(d,entry['job'],rev,error is None)


def claim(d,chat):
    with d:
        d.execute('BEGIN IMMEDIATE')
        rows=pending(d,chat)
        if not rows:return
        row=rows[0]
        if not re.fullmatch('[a-f0-9]{12}',row['job']):raise ValueError('invalid job')
        d.execute("INSERT INTO instant_runs VALUES(?,?,'running',?,NULL,unixepoch())",(row['job'],row['event'],row['thread']))
        return dict(row)

def access(thread):
    """后台没有人能点批准，所以每轮写明权限。只开放本工作流要写的目录和联网。

    本人在 Codex 里已设为完全访问的，沿用本人的设置。"""
    now=thread.get('sandbox') or {}
    if now.get('type') in ('dangerFullAccess','externalSandbox'):return {}
    import v1
    conf=v1.config()
    home=Path.home()
    roots=[Path(conf['projects']),Path(conf['products']),ROOT/'运行',
           home/'.cache/uv',                                  # 分轨用的本地 Python 环境
           home/'.lark-cli',home/'Library/Application Support/lark-cli']  # 飞书登录续期
    roots=[str(p.expanduser().resolve()) for p in roots if p.expanduser().is_dir()]
    policy=dict(type='workspaceWrite',networkAccess=True,
                writableRoots=list(dict.fromkeys([*now.get('writableRoots',[]),*roots])))
    # 本人已启用自动审核时保留，否则遇到越权直接拒绝，不停在没人能点的确认框。
    if thread.get('approvalsReviewer','user')!='user':return dict(sandboxPolicy=policy)
    return dict(sandboxPolicy=policy,approvalPolicy='never')

def turn(c,tid,prompt,**permit):
    result=c.call('turn/start',dict(threadId=tid,input=[dict(type='text',text=prompt)],**permit))
    while True:
        m=c.receive()
        if m.get('method')=='turn/completed' and m['params']['turn']['id']==result['turn']['id']:
            if m['params']['turn']['status']!='completed':raise RuntimeError('turn incomplete')
            return

def prepare(d,job,rev):
    """拆解前先取原片。取不到就直接告诉本人，不再空跑一轮对话。"""
    import v1,fetch
    t=v1.task(d,job)
    if rev is None or not t or (t['phase'],t['state'],t['rev'])!=('intake','queued',rev):return True
    url=d.execute('select url from jobs where id=?',(job,)).fetchone()[0]
    if fetch.fetch(job,url):return True
    with d:
        v1.move(d,t,'intake','blocked',json.loads(t['payload']),
                '没能取到这条抖音原片。请先确认链接能公开播放、电脑能联网并装有 Chrome，再重新转发一次。')
    return False

def run(path,entry):
    job,event,tid=entry['job'],entry['event'],entry['thread']
    d=connect(path)
    if not prepare(d,job,revision(event)):
        d.close()
        return
    with RPC() as c:
        if event=='open':
            folder=HERE/'运行'/'任务'/job
            folder.mkdir(mode=0o700,parents=True,exist_ok=True)
            opened=c.call('thread/start',dict(cwd=str(folder),ephemeral=False))
            tid=str(uuid.UUID(opened['thread']['id']))
            with d:d.execute("UPDATE instant_runs SET thread=? WHERE job=? AND event='open' AND state='running'",(tid,job))
            c.call('thread/name/set',dict(threadId=tid,name='千川视频 · '+job))
            turn(c,tid,'这是飞书视频 '+job+' 的专属对话。本轮仅回复已就绪，不调用任何工具，不启动制作。',**access(opened))
            if c.call('thread/read',dict(threadId=tid,includeTurns=False))['thread']['id']!=tid:raise RuntimeError('thread mismatch')
            with d:
                if d.execute("UPDATE video_threads SET thread=?,verified=1,reserved=unixepoch() WHERE job=? AND thread IS NULL AND ticket IS NULL",(tid,job)).rowcount!=1:raise RuntimeError('binding changed')
        else:
            resumed=c.call('thread/resume',dict(threadId=tid))
            if resumed['thread']['id']!=tid:raise RuntimeError('wrong thread')
            if revision(event) is None:raise ValueError('invalid revision')
            prompt=(f'继续本对话绑定的新版千川任务第 {revision(event)} 版。'
                    f'先读 {ROOT / "新版流程.md"}，'
                    f'进入 {ROOT} 后运行 python3 v1.py next，遵守返回的指令。')
            turn(c,tid,prompt,**access(resumed))
    d.close()

def finish(d,entry,error,live=False):
    with d:
        if d.execute("UPDATE instant_runs SET state=?,error=?,touched=unixepoch() WHERE job=? AND event=? AND state='running'",
                   ('error' if error else 'done',error,entry['job'],entry['event'])).rowcount!=1:raise RuntimeError('receipt conflict')
        if live:report(d,entry,error)

def monitor(path,chat):
    lock=open(str(path)+'.instant.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    d=connect(path)
    with d:
        setup(d)
        if path==DB:
            for old in d.execute("SELECT job,event FROM instant_runs WHERE state='running'").fetchall():
                report(d,old,'interrupted')
        d.execute("UPDATE instant_runs SET state='error',error='interrupted' WHERE state='running'")
    fd=os.open(path,os.O_RDONLY)
    k=select.kqueue()
    fatal=select.KQ_NOTE_DELETE|select.KQ_NOTE_RENAME|select.KQ_NOTE_REVOKE
    k.control([select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE|fatal)],0)
    workers={}
    print('ready',flush=True)
    while True:
        for p,entry in list(workers.items()):
            if p.poll() is not None:
                finish(d,entry,None if p.returncode==0 else 'worker exit '+str(p.returncode),live=path==DB)
                print(entry['job'], 'open' if entry['event']=='open' else 'wake',p.returncode,flush=True)
                del workers[p]
        while len(workers)<3:
            entry=claim(d,chat)
            if not entry:break
            p=subprocess.Popen([sys.executable,__file__,'child'],stdin=subprocess.PIPE,text=True)
            p.stdin.write(json.dumps(entry)+'\n');p.stdin.close()
            workers[p]=entry
        if path==DB:(ROOT/"运行"/"dispatcher-ready").touch()
        for evt in k.control(None,1,1 if workers else 10):
            if evt.fflags&fatal:raise RuntimeError('database replaced')

if __name__=='__main__':
    os.umask(0o077)
    mode=sys.argv[1]
    if mode=='child':
        entry=json.loads(input())
        signal.alarm(180 if entry['event']=='open' else 7200)
        run(DB,entry)
    elif mode=='serve':monitor(DB,json.loads((ROOT/'local.json').read_text())['chat'])
    else:raise ValueError('unknown mode')
