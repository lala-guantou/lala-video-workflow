from pipeline import cli,encode
import json,uuid,hashlib,subprocess,sqlite3,fcntl
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parent
cfg=json.loads((ROOT/'base.json').read_text())
FINAL=cfg['FINAL']
BASE=cfg['BASE']
P='/open-apis/bitable/v1/apps/'+BASE
REF=cfg['REF']
def api(method,path,data=None,params=None):
    return cli('api',method,P+path,'--as','user',*(['--data',encode(data)] if data else []),*(['--params',encode(params)] if params else []))
def base(cmd,t,*args):
    return cli('base','+'+cmd,'--as','user','--base-token',BASE,'--table-id',t,*args)
def uid(t,k):
    return str(uuid.UUID(bytes=uuid.uuid5(uuid.NAMESPACE_URL,BASE+t+k).bytes,version=4))
def index(t,k):
    return ROOT/'运行'/'固定库'/(uid(t,k)+'.json')
def record(t,k):return json.loads(index(t,k).read_text())['record']
def url(t,k):return f'https://my.feishu.cn/base/{BASE}?table={t}&record={record(t,k)}'
def read(t,r):return api('GET',f'/tables/{t}/records/{r}')['record']['fields']
def save(t,k,fields,files=None):

    p=index(t,k);p.parent.mkdir(exist_ok=True)
    with p.with_suffix('.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        state=json.loads(p.read_text()) if p.exists() else {}
        def commit():
            tmp=p.with_suffix('.tmp');tmp.write_text(encode(state));tmp.replace(p)
        ep=f'/tables/{t}/records'
        if not state:
            state['record']=api('POST',ep,{'fields':fields},{'client_token':uid(t,k)})['record']['record_id'];commit()
        r=state['record']
        current=read(t,r)
        if t==FILM and fields['用途']=='内部检查' and current.get('用途')!='内部检查':
            return r
        for fingerprint in ('原片指纹','文件指纹'):
            if fields.get(fingerprint) and current.get(fingerprint) and current[fingerprint]!=fields[fingerprint]:
                raise ValueError('禁止覆盖不同版本')
        key='版本号' if t==FILM else ('任务' if t==FINAL else '任务号')
        if current.get(key)!=fields[key]:raise ValueError('固定库编号不符')
        diff={n:v for n,v in fields.items() if state.get('fields',{}).get(n)!=v and current.get(n)!=v}
        if diff:api('PUT',ep+'/'+r,{'fields':diff})
        for name,item in (files or {}).items():
            item=item.resolve()
            if not current.get(name):
                subprocess.run(['lark-cli','base','+record-upload-attachment','--as','user','--base-token',BASE,'--table-id',t,'--record-id',r,'--field-id',name,'--file',item.name],cwd=item.parent,check=True,capture_output=True,timeout=300)
            current=verify_attachment(lambda:read(t,r),name,item)
        if diff or files:
            current=read(t,r)
            for n,v in fields.items():
                if isinstance(v,list):
                    if current[n][0]['record_ids']!=v:raise ValueError('关联不符')
                elif isinstance(v,dict):
                    if current[n]['link']!=v['link']:raise ValueError('来源不符')
                elif isinstance(v,(float,int)):
                    if Decimal(str(current[n]))!=Decimal(str(v)):raise ValueError('数值不符 '+n)
                elif current.get(n)!=v:raise ValueError('回读不符 '+n)
        state['fields']=fields;commit()
        return r
IDEA=cfg['IDEA']
def stage(u,s):
    api('PUT',f'/tables/{REF}/records/'+record(REF,u),{'fields':{'进度':s}})
FILM=cfg['FILM']
def verify_bytes(t,k,items):
    import tempfile
    fields=read(t,record(t,k))
    with tempfile.TemporaryDirectory(dir=ROOT/'运行') as folder:
        for n,item in items.items():
            token=fields[n][0]['file_token'];dest=Path(folder)/item.name
            subprocess.run(['lark-cli','docs','+media-download','--as','user','--token',token,'--output',item.name],cwd=folder,capture_output=True,check=True,timeout=240)
            if hashlib.sha256(dest.read_bytes()).digest()!=hashlib.sha256(item.read_bytes()).digest():raise ValueError('云端与本地不符')

import time
def verify_attachment(read,key,item):
    for delay in (0,1,2,4,8):
        if delay:time.sleep(delay)
        got=read()
        files=got.get(key)
        if not files:continue
        if len(files)!=1 or files[0]['size']!=item.stat().st_size or files[0]['name']!=item.name:
            raise ValueError('附件与本地不符')
        return got
    raise TimeoutError('飞书附件尚未可见，保留记录待核对')
