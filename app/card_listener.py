"""仅订阅卡片按钮。订阅未生效时不显示可点击的决策按钮。"""
import json,os,selectors,sqlite3,subprocess,time
from pathlib import Path
import progress_card as pc
from pipeline import ROOT
os.chdir(ROOT)
os.umask(0o077)
flag=Path('运行/card-ready')
status=Path('运行/card-status')
exe=ROOT/'卡片服务/node_modules/.bin/lark-cli'
def listen():
    cfg=json.loads(Path('local.json').read_text())
    d=sqlite3.connect('运行/test.db',timeout=15)
    d.row_factory=sqlite3.Row
    pc.setup(d)
    flag.unlink(missing_ok=True)
    status.write_text('连接中')
    proc=subprocess.Popen([str(exe),'event','consume','card.action.trigger','--as','bot','--timeout','24h'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,bufsize=0)
    sel=selectors.DefaultSelector()
    buf={proc.stdout:b'',proc.stderr:b''}
    for f in buf:sel.register(f,selectors.EVENT_READ)
    ok=False
    try:
        while sel.get_map():
            for key,_ in sel.select(5):
                f=key.fileobj;chunk=os.read(f.fileno(),65536)
                if not chunk:
                    sel.unregister(f);continue
                buf[f]+=chunk
                while b'\n' in buf[f]:
                    line,buf[f]=buf[f].split(b'\n',1)
                    if f==proc.stderr:
                        if b'not subscribed' in line:
                            ok=False;flag.unlink(missing_ok=True);status.write_text('等待飞书开通卡片回调');continue
                        if b'ready' in line.lower() and b'already' not in line.lower():
                            ok=True;status.write_text('正在监听')
                        continue
                    try:
                        e=json.loads(line)
                        if e.get('type')=='card.action.trigger':
                            if pc.accept(d,cfg,e):status.write_text('已处理本人点击')
                        elif e.get('ok') is False:
                            ok=False;flag.unlink(missing_ok=True);status.write_text('订阅未生效')
                    except Exception as err:
                        status.write_text('处理失败 '+type(err).__name__)
            if ok and proc.poll() is None:flag.touch()
    finally:
        flag.unlink(missing_ok=True)
        if proc.poll() is None:proc.terminate()
        proc.wait()
if __name__=='__main__':listen()
