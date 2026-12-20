import subprocess, json,sys,os,signal
from pathlib import Path
class RPC:
 def __enter__(self):
    self.p=subprocess.Popen(['codex','app-server','--stdio'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env={k:v for k,v in os.environ.items() if k!='CODEX_THREAD_ID'})
    self.i=0
    self.call('initialize',{'clientInfo':{'name':'lala_dispatch','title':'Video dispatcher','version':'1.0'},'capabilities':{'experimentalApi':True}})
    self.send({'method':'initialized'})
    return self
 def __exit__(self,*args):
    self.p.stdin.close()
    try:self.p.wait(5)
    except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(5)
    self.p.stdout.close()
 def send(self,data):
    print(json.dumps(data),file=self.p.stdin,flush=True)
 def receive(self):
    line=self.p.stdout.readline()
    if not line: raise RuntimeError('Codex offline')
    msg=json.loads(line)
    if 'method' in msg and 'id' in msg:raise RuntimeError('需要交互 '+msg['method'])
    return msg
 def call(self,method,params):
    self.i+=1
    self.send(dict(id=self.i,method=method,params=params))
    while True:
        x=self.receive()
        if x.get('id')==self.i:
            if 'error' in x: raise RuntimeError(method+': '+x['error']['message'][:160])
            return x['result']
