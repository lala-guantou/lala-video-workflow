import sqlite3,json,subprocess as sp,os,re,hashlib,threading,time,sys,fcntl,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def encode(v):return json.dumps(v,ensure_ascii=False)
def cli(*args):
    r=sp.run(['lark-cli',*args],capture_output=True,text=True,timeout=60)
    if r.returncode:raise RuntimeError('飞书调用失败 '+str(args[:2])+' '+str(re.findall(r'"code":\s*(\d+)',r.stderr+r.stdout)[:2]))
    x=json.loads(r.stdout)
    if x.get('ok') is False or x.get('code',0):raise RuntimeError('飞书未成功')
    return x.get('data',x)
def db(path):
    d=sqlite3.connect(path,timeout=15)
    d.row_factory=sqlite3.Row
    d.executescript("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,msg TEXT UNIQUE,chat TEXT,source TEXT UNIQUE,url TEXT,product TEXT,method TEXT,state TEXT,doc TEXT,report TEXT,choice TEXT,error TEXT);
    CREATE TABLE IF NOT EXISTS history(ts TEXT DEFAULT CURRENT_TIMESTAMP,id TEXT,state TEXT);CREATE TRIGGER IF NOT EXISTS track AFTER UPDATE OF state ON jobs BEGIN INSERT INTO history(id,state) VALUES(new.id,new.state);END;""")
    return d
link=re.compile(r'(?<![\w./@-])https://(?:v\.douyin\.com/[A-Za-z0-9_-]+/?|(?:www\.|m\.)?douyin\.com/(?:share/)?video/[0-9]{10,22}/?)(?=$|[\s?#，。！,！])')
def share_text(text):
    # Feishu renders a pasted link as [title](URL) in text messages.
    return re.sub(r'\[[^\[\]\n]*\]\((https://[^\s()]+)\)',r' \1 ',text) if text.count('https://')==1 else text
def ingest(d,e,c,mode=None,on_new=None):
    if e.get('type')!='im.message.receive_v1' or e.get('chat_type')!='p2p' or e.get('sender_id')!=c['owner_open_id'] or e.get('message_type') not in ('text','post'):return
    chat=e['chat_id'];msg=e['message_id'];s=e['content'].strip()
    if not chat.startswith('oc_') or not msg.startswith('om_'):return
    s=share_text(s)
    links=list(link.finditer(s))
    if len(links)!=1 or s.count('https://')!=1:return
    m=links[0];key=m[0].rstrip('/')
    if '/video/' in key:key='https://www.douyin.com/video/'+key.split('/')[-1]
    assert on_new is not None
    source=(key+' '+c['product_name']+' '+msg)
    uid=hashlib.sha256((key+'\n'+source[len(key)+1:]).encode()).hexdigest()[:12]
    raw=m[0]+re.match(r'[?#][^\s，。！,]*|',s[m.end():])[0]
    with d:
        n=d.execute("INSERT OR IGNORE INTO jobs(id,msg,chat,source,url,product,method,state) VALUES(?,?,?,?,?,?,?,'已收件')",(uid,msg,chat,source,raw,c['product'],c['method'])).rowcount
        if n:d.execute("INSERT INTO history(id,state) VALUES(?,'已收件')",(uid,))
        if n and on_new:
            d.execute("update jobs set state='新版流程' where id=?",(uid,))
            on_new(d,uid)
            d.execute('insert into seen values(?)',(msg,))
    return uid if n else None
class Bridge:
    def __init__(self,c):self.c=c
    def check(self):
        bot=cli('api','GET','/open-apis/bot/v3/info','--as','bot')['bot']
        auth=cli('auth','status')
        if bot['app_name']!=self.c['bot_name'] or bot['open_id']!=self.c['bot_id'] or auth['appId']!=self.c['app_id'] or auth['userOpenId']!=self.c['owner_open_id']:raise ValueError('飞书身份不符')
