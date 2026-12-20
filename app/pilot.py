"""One owner, one private conversation. No historical replay on first start."""
import fcntl,json,os,re,time,hashlib
from pipeline import ROOT,cli,encode,db,ingest,Bridge
from review import queue
import products,v1,progress_card as cards,events

def setup(d):
    d.executescript("""
    CREATE TABLE IF NOT EXISTS seen(msg TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS cursor(t INTEGER, since INTEGER);
    CREATE TABLE IF NOT EXISTS review_outbox(key TEXT PRIMARY KEY, chat TEXT NOT NULL, body TEXT NOT NULL, sent INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS video_threads(job TEXT PRIMARY KEY,ticket TEXT UNIQUE,thread TEXT UNIQUE,reserved INTEGER,verified INTEGER DEFAULT 0);
    CREATE TRIGGER IF NOT EXISTS new_video_thread AFTER INSERT ON jobs
      BEGIN INSERT INTO video_threads(job) VALUES(NEW.id); END;
    """)
    cards.setup(d)
    v1.setup(d)
    events.setup(d)
    start=time.time_ns()//1000000
    with d:
        d.execute('insert into cursor select ?,? where not exists(select 1 from cursor)',(start,start))

def receive(d,m,c):
    sender=m.get('sender',{})
    if (m.get('deleted') or m.get('chat_type')!='p2p' or m['chat_id']!=c['chat']
        or sender.get('sender_type')!='user' or sender.get('id')!=c['owner_open_id']):return
    mid=m['message_id']
    if d.execute('select 1 from seen where msg=?',(mid,)).fetchone():return
    data=json.loads(m['body']['content'])
    if m['msg_type']=='post':
        text='\n'.join(' '.join(x.get('href') or x.get('text','') for x in row) for row in data.get('content',[]))
    elif m['msg_type']=='text':text=data.get('text','').strip()
    else:return
    with d:
        d.execute('begin immediate')
        if v1.reply(d,mid,c['chat'],text.strip(),int(m['create_time'])):return
    labels=re.findall(r'(?m)^(?:商品|产品)[：:]([^\n]*)$',text)
    try:
        if len(labels)>1:raise ValueError('请仅指定一个商品')
        name=products.name(labels[0]) if labels else products.profile()['default_product']
    except ValueError:
        with d:
            d.execute('insert or ignore into seen values(?)',(mid,))
            queue(d,'help-'+mid,c['chat'],'请写一行「商品：本地商品文件夹名」，每次指定一个。')
        return
    event=dict(type='im.message.receive_v1',message_type='text',message_id=mid,content=text,
               chat_id=c['chat'],chat_type='p2p',sender_id=sender['id'])
    if ingest(d,event,dict(c,product_name=name,product=name,method='千川复刻'),on_new=lambda con,j:v1.start(con,j,name)):return
    with d:
        d.execute('insert or ignore into seen values(?)',(mid,))
        queue(d,'help-'+mid,c['chat'],'请发送一条抖音视频链接，可另起一行写「商品：商品名」。回复「进度」查询任务。')

def poll(d,c):
    stamp,since=d.execute('select t,since from cursor').fetchone()
    params=dict(container_id_type='chat',container_id=c['chat'],start_time=str(stamp//1000-2),sort_type='ByCreateTimeAsc',page_size=50)
    while True:
        data=cli('api','GET','/open-apis/im/v1/messages','--as','bot','--params',encode(params))
        for m in data.get('items',[]):
            ts=int(m['create_time'])
            if ts>=since:receive(d,m,c)
            stamp=max(stamp,ts)
        if not data.get('has_more'):break
        params['page_token']=data['page_token']
    with d:d.execute('update cursor set t=?',(stamp,))

def dispatch(d,c):
    chat=c['chat']
    for m in d.execute('select * from review_outbox where sent=0 and chat=? order by rowid',(chat,)).fetchall():
        key=m['key']
        if key.startswith('new-'):cards.publish(d,chat,key,m['body'])
        else:
            cli('im','+messages-send','--as','bot','--chat-id',chat,'--text',m['body'],
                '--idempotency-key','info-'+hashlib.sha256(key.encode()).hexdigest()[:28])
        with d:
            d.execute('update review_outbox set sent=1 where key=?',(key,))
            if key.startswith('new-'):d.execute('update v1_offers set sent=? where seq=?',(time.time_ns()//1000000,key[4:]))
    cards.refresh(d,chat)

if __name__=='__main__':
    os.umask(0o077)
    os.chdir(ROOT)
    lock=open('运行/pilot.lock','w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    c=json.loads((ROOT/'local.json').read_text())
    d=db('运行/test.db')
    setup(d)
    bridge=Bridge(c)
    bridge.check()
    while True:
        poll(d,c)
        dispatch(d,c)
        (ROOT/'运行/heartbeat').touch()
        time.sleep(10)
