"""Local macOS bootstrap. Never starts a generation or sends a test message."""
import json, os, plistlib, shutil, subprocess as sp, sys, time
from pathlib import Path
SRC=Path(__file__).resolve().parent
H=Path.home()
R=H/'Library/Application Support/LalaWorkflow'
S=H/'.codex/skills'
W=H/'Desktop/codex剪映自动化/LalaVideo'
RUN=R/'运行'
PY=sys.executable
CLI=R/'卡片服务/node_modules/.bin/lark-cli'
AG=H/'Library/LaunchAgents'
DOMAIN='gui/'+str(os.getuid())
SERVICES={'pilot':(['pilot.py'],0),'cards':(['card_listener.py'],0),'instant':(['events.py','serve'],0),'images':(['image_wake.py'],30)}
def require(v,msg):
    if not v: raise SystemExit(msg)
def write(p,obj):
    with p.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2)
def read(p):return json.loads(p.read_text())
def run(*args,**kw):return sp.run(list(map(str,args)),check=True,**kw)
def install():
    sys.path.insert(0,str(SRC/'skills/_lala_shared/scripts'))
    from project_fields import load_fields
    load_fields()
    conf=dict(workspace=str(W),products=str(W/'产品'),projects=str(W/'项目'),asrPython=str(W/'.asr-faster/bin/python'),asrBackend='faster',asrModel='Systran/faster-whisper-small')
    config=S/'_lala_shared/config.json'
    pairs=[(SRC/'app',R)]+[(d,S/d.name) for d in (SRC/'skills').iterdir() if d.is_dir() and not d.name.startswith('.')]
    require(len(pairs)==7,'安装源不完整')
    for src,dest in pairs:
        require(not dest.is_symlink(),'目标为链接，停止安装 '+str(dest))
        if dest.exists():
            files=lambda root:{p.relative_to(root) for p in root.rglob('*') if p.is_file() and p.name!='.DS_Store' and '__pycache__' not in p.parts and p!=config}
            expected=files(src)
            if dest==R:
                require((R/'.installed').is_file(),'工作目录已被占用')
            else:
                present=files(dest)
                # 可选网页删掉后仍可复检。已有同名文件仍逐字节核对，不覆盖。
                require(all(p.suffix=='.html' for p in expected ^ present),'同名 Skill 已存在且内容不同，保留原目录 '+str(dest))
                expected &= present
            require(all((dest/f).is_file() and not (dest/f).is_symlink() and (dest/f).read_bytes()==(src/f).read_bytes() for f in expected),'存在不同版本，未覆盖 '+str(dest))
    if config.exists():require(read(config)==conf,'保留已有配置，请先检查路径')
    for src,dest in pairs:
        if not dest.exists():shutil.copytree(src,dest,ignore=shutil.ignore_patterns('__pycache__','.DS_Store'))
    for p in (W/'商品资料',W/'产品',W/'项目',RUN/'固定库',RUN/'任务',R/'bin'):p.mkdir(parents=True,exist_ok=True)
    if not config.exists():write(config,conf)
    link=R/'bin/python3'
    if not link.exists():link.symlink_to(PY)
    (R/'.installed').touch()
    print('本地文件就绪。工作区',W)
def deps():
    for name,ver in [('cli','1.0.23'),('卡片服务','1.0.101')]:
        p=R/name
        if not (p/'node_modules/.bin/lark-cli').exists():
            run('npm','install','--prefix',p,'--no-audit','--no-fund','@larksuite/cli@'+ver)
        run(p/'node_modules/.bin/lark-cli','--version')
def models():
    for kind in ['asr','stems']:run(PY,'-B',S/'_lala_shared/scripts/setup_optional.py',kind,'--download')
def doctor():
    missing=[x for x in ('node','npm','ffmpeg','ffprobe','curl','uv','yt-dlp','codex','lark-cli','swift') if not shutil.which(x)]
    if shutil.which('node') and int(sp.check_output(['node','-p','process.versions.node.split(".")[0]']))<22:missing.append('Node 22+')
    if not CLI.is_file():missing.append('卡片服务，运行 deps')
    if not (R/'.installed').exists():missing.append('本地安装')
    if not (W/'.asr-faster/bin/python').is_file():missing.append('本地语音识别')
    sys.path.insert(0,str(SRC/'skills/_lala_shared/scripts'))
    import weights
    if not weights.find():missing.append('本地分轨权重，运行 models')
    if not (R/'cli/node_modules/.bin/lark-cli').exists():missing.append('专用飞书 CLI，运行 deps')
    for a in ('Google Chrome','剪映专业版'):
        if not any((p/(a+'.app')).is_dir() for p in [Path('/Applications'),H/'Applications']):print('请核对应用位置及登录',a)
    if shutil.which('codex'):
        if sp.run(['codex','login','status'],capture_output=True,timeout=20).returncode:missing.append('Codex 登录')
        run(PY,'-B','-c','from rpc import RPC\nwith RPC(): pass',cwd=SRC/'app',timeout=25)
        result=run('codex','mcp','list','--json',capture_output=True,timeout=30)
        if not any(x['name']=='jianying' and x.get('enabled') for x in json.loads(result.stdout)):missing.append('剪映 MCP 配置 jianying')
    print('尚缺', '、'.join(missing) or '未发现基础命令缺失','。应用登录、模型和远端权限需另验。')
    return not missing
def connect():
    from products import check_all
    check_all()
    from pipeline import cli,encode,Bridge
    f=R/'local.json'
    if f.exists():
        Bridge(read(f)).check()
        print('已绑定',read(f)['bot_name']);return
    a=cli('auth','status')
    b=cli('api','GET','/open-apis/bot/v3/info','--as','bot')['bot']
    print('当前机器人',b['app_name'])
    ms=cli('im','+chat-messages-list','--as','user','--user-id',b['open_id'],'--page-size','1')['messages']
    require(ms,'请先私聊机器人发送「你好」，再连接')
    m=cli('api','GET','/open-apis/im/v1/messages/'+ms[0]['message_id'],'--as','bot')['items'][0]
    chat=m['chat_id']
    items=cli('api','GET','/open-apis/im/v1/messages','--as','bot','--params',encode(dict(container_id_type='chat',container_id=chat,page_size=2,sort_type='ByCreateTimeDesc')))['items']
    require(items and all(i['chat_type']=='p2p' and i['chat_id']==chat for i in items) and any(i['sender']['id']==a['userOpenId'] for i in items),'请本人私聊发「你好」后重新连接')
    old=R.parent/'LalaPilot/local.json'
    require(not old.exists() or read(old).get('bot_id')!=b['open_id'],'该机器人已绑定原工作流，请勿重复监听')
    write(f,dict(bot_name=b['app_name'],bot_id=b['open_id'],app_id=a['appId'],owner_open_id=a['userOpenId'],chat=chat))
def base(*args):
    connect()
    f=R/'base.json'
    if '--create' in args or '--bind' in args:require(not f.exists(),'已绑定，不重复建库或覆盖')
    run(PY,'-B',SRC/'base/setup.py',*args,'--output',f)
def label(k):return 'local.lalaworkflow.'+k
def loaded(k):return sp.run(['launchctl','print',DOMAIN+'/'+label(k)],capture_output=True).returncode==0
def stop():
    for k in SERVICES:
        p=AG/(label(k)+'.plist')
        if loaded(k):run('launchctl','bootout',DOMAIN+'/'+label(k))
        p.unlink(missing_ok=True)
def status():
    now=time.time()
    def fresh(name):
        p=RUN/name
        return p.exists() and 0<=now-p.stat().st_mtime<45
    missing=[k for k in SERVICES if not loaded(k)]
    for name in ('heartbeat','card-ready','dispatcher-ready'):
        if not fresh(name):missing.append(name)
    print('未就绪 '+','.join(missing) if missing else '监听、卡片和调度已就绪')
    return not missing
def start():
    require(doctor(),'请补齐环境后重试')
    require((R/'local.json').exists() and (R/'base.json').exists(),'请先连接机器人和表格')
    connect()
    import pilot
    d=pilot.db(RUN/'test.db');pilot.setup(d);d.close()

    AG.mkdir(exist_ok=True,parents=True)
    for k,(args,interval) in SERVICES.items():
        if loaded(k):continue
        p=AG/(label(k)+'.plist')
        data=dict(Label=label(k),WorkingDirectory=str(R),EnvironmentVariables=dict(HOME=str(H),PATH=os.environ['PATH']),ProgramArguments=[PY,'-B',*args],RunAtLoad=True,ThrottleInterval=15,StandardErrorPath=str(RUN/(k+'.err')),Umask=63)
        if interval:data['StartInterval']=interval
        else:data['KeepAlive']=True
        p.write_bytes(plistlib.dumps(data));run('launchctl','bootstrap',DOMAIN,p)
    time.sleep(15)
    require(status(),'请检查运行目录中的卡片状态及错误日志，修复后运行 status')
def yes(s):return input(s+' [y/N] ').lower()=='y'
def wizard():
    install()
    from products import preferences,settings,init_product,check_all
    if not settings().exists():
        if yes('先在本机创建商品资料模板？'):
            init_product(input('商品资料根目录，回车使用工作区的商品资料目录 ').strip() or W/'商品资料',input('商品全名 ').strip())
        preferences()
    check_all()
    if yes('安装两个指定版本的飞书命令行工具？'):deps()
    if yes('下载本地转写与音乐分离模型和依赖，可能占用数 GB？'):models()
    require(shutil.which('lark-cli'),'缺少飞书命令行，请运行 deps')
    require(doctor(),'请先按 AGENTS.md 完成环境检查，再运行向导')
    if not (R/'local.json').exists():
        if yes('尚未配置任何飞书应用，需要扫码创建新应用？已有应用请按回车跳过'):run('lark-cli','config','init','--new')
        if yes('需要浏览器登录飞书并授权？'):run('lark-cli','auth','login','--domain','base,drive,docs,im')
        input('在飞书私聊自己的机器人发送「你好」，完成后回车。')
        connect()
    if not (R/'base.json').exists():
        url=input('已有专用多维表格请粘贴链接，想新建请直接回车 ').strip()
        if url:base('--bind',url)
        elif yes('在当前账号新建制作中心及四张表？'):base('--create')
        else:return
    if yes('已完成剪映、飞书回调和 Codex 检查，开始监听新消息并设置登录自启？'):start()
def main():
    os.umask(0o077)
    require(sys.platform=='darwin' and sys.version_info>=(3,11),'需要 macOS 和 Python 3.11+')
    sys.path.insert(0,str(R))
    os.environ['PATH']=os.pathsep.join([str(R/'bin'),str(R/'cli/node_modules/.bin'),os.environ['PATH']])
    cmd,*args=sys.argv[1:] or ['install']
    if cmd in ('preferences','init-product','check-local'):
        require((R/'.installed').is_file(),'请先运行 install')
        import products
        return {'preferences':products.preferences,'init-product':products.init_product,'check-local':products.check_all}[cmd](*args)
    if cmd=='doctor':sys.exit(0 if doctor() else 1)
    if cmd=='test':return run(PY,'-B',SRC/'tests/offline.py')
    actions=dict(install=install,wizard=wizard,deps=deps,models=models,connect=connect,base=base,start=start,stop=stop,status=status)
    require(cmd in actions,'可用命令 '+', '.join(actions)+' doctor test init-product preferences check-local')
    if cmd=='status':sys.exit(0 if status() else 1)
    actions[cmd](*args)
if __name__=='__main__':main()
