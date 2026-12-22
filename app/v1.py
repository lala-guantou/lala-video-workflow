"""新版任务只由飞书私聊创建。每轮绑定一个已核验的对话和一份决定。"""
import hashlib,json,os,re,sqlite3,sys,time
from pathlib import Path
from review import queue
import products as catalog
import task_assets, pricing, fetch

ROOT=Path(__file__).resolve().parent
SHARED=Path.home()/'.codex/skills/_lala_shared'
def config():
    return json.loads((SHARED/'config.json').read_text())
def js(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False)
def digest(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def require(ok,reason):
    if not ok:raise ValueError(reason)
def file(root,name):
    p=root/name
    require(p.absolute()==p.resolve(strict=True) and root in p.parents and p.is_file() and p.stat().st_size,'文件缺失或越界')
    return p
def setup(d):
    d.executescript("""
    CREATE TABLE IF NOT EXISTS v1_tasks(job TEXT PRIMARY KEY,phase TEXT,state TEXT,rev INTEGER,payload TEXT,offer INTEGER);
    CREATE TABLE IF NOT EXISTS v1_offers(seq INTEGER PRIMARY KEY,sent INTEGER);
    CREATE TABLE IF NOT EXISTS v1_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT,rev INTEGER,action TEXT,detail TEXT,created INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS v1_spend(job TEXT,offer INTEGER PRIMARY KEY,quote TEXT,approval TEXT UNIQUE,receipt TEXT UNIQUE,actual INTEGER);
    """)
def task(d,j):
    return d.execute('select * from v1_tasks where job=?',(j,)).fetchone()
def completion_note(url):
    return '正式文件复检通过，已存入成片库。\n'+url

def move(d,t,phase,state,x,note='',detail=None):
    j=t['job'];rev=t['rev']+1
    n=d.execute('insert into v1_log(job,rev,action,detail) values(?,?,?,?)',(j,rev,phase,js(detail))).lastrowid
    require(d.execute('update v1_tasks set phase=?,state=?,rev=?,payload=?,offer=? where job=? and rev=?',
          (phase,state,rev,js(x),n,j,t['rev'])).rowcount==1,'版本已更新')
    if note:
        d.execute("insert into v1_offers(seq) values(?)",(n,))
        chat=d.execute('select chat from jobs where id=?',(j,)).fetchone()[0]
        queue(d,'new-'+str(n),chat,'《'+x.get('title','新参考片')+'》\n'+note.replace('{号}',str(n)))
    return n
def locks():
    paths=[SHARED.parent/name/'SKILL.md' for name in ('lalaqianchuan2','video-transcript','lala-creative','lala-production','lala-review')]
    paths+=sorted((SHARED/'scripts').glob('*.py'))+sorted((SHARED/'references').glob('*.md'))+[SHARED/'config.json']
    return {str(f.relative_to(SHARED.parent)):digest(f) for f in paths}
def start(d,j,name=""):
    policy=catalog.profile()
    d.execute("insert into v1_tasks values(?,'intake','queued',0,'{}',null)",(j,))
    move(d,task(d,j),'intake','queued',dict(skills=locks(),product=name,catalog=True,seconds=policy["seconds"],auto_aux=False,settings=policy,isolated=True),'已新建独立项目。我会重新拆解原片，不沿用旧版素材。')
LABEL=dict(price='等待重新查价',canvas='等待重查画布',intake='读取和拆解原片',choice='等你选方向',script='编写分镜',plan='等你确认分镜',make='准备素材和剪辑',quote='等你确认生成参数',approved='核对本批参数',spent='核对剪映回执',review='独立审片',repair='返修',preview='等你看预览',export='导出已确认版本',final='复核正式文件',done='已入库',paused='已暂停')
def finished(d,job,rev,ok):
    t=task(d,job)
    if t and t['rev']==rev and t['state']=='queued':
        if t['phase'] in ('intake','script') and not d.execute("select 1 from v1_log where job=? and action=? and detail=?",(job,t['phase'],js({'retry':True}))).fetchone():
            move(d,t,t['phase'],'queued',json.loads(t['payload']),'上一步没有收到完整结果，我会沿用原文件再检查一次，不会重做或扣费。',dict(retry=True))
            return
        x=json.loads(t['payload'])
        move(d,t,t['phase'],'blocked',x,LABEL[t['phase']]+'时没有拿到完成回执，已暂停。保留原工程，先核对记录，避免重复提交。',dict(worker_ok=ok))
def reply(d,mid,chat,text,ts):
    rows=d.execute("select v.* from v1_tasks v join jobs j on v.job=j.id where j.chat=? order by v.offer desc",(chat,)).fetchall()
    if not rows:return False
    def tell(msg):
        queue(d,'reply-'+mid,chat,msg)
    if text=='重新检查':
        found=[r for r in rows if r['phase']=='canvas' and r['state']=='waiting']
        if len(found)==1:text=str(found[0]['offer'])+text
        else:
            tell('有多个画布待检查，请点击对应片名下的「重新检查」。' if found else '当前没有等待重查的画布。回复「进度」查看状态。')
            d.execute('insert into seen values(?)',(mid,))
            return True
    if text.startswith('补齐商品 '):
        found=[r for r in rows if r['state']=='blocked' and r['phase'] in ('intake','script','make','repair') and json.loads(r['payload']).get('missing_product')]
        if len(found)!=1:tell('请先核对待补商品的片名。')
        else:
            t=found[0];x=json.loads(t['payload']);name=text[5:].strip()
            if not name or '/' in name or name in ('.','..') or (x.get('product') and x['product']!=name):tell('请填写本地商品文件夹名。')
            else:
                x.update(product=name,missing_product=False)
                move(d,t,t['phase'],'queued',x,'我会核对刚补齐的商品资料。',mid)
    elif text in ('进度','新版进度'):
        tell('\n'.join('《'+json.loads(r['payload']).get('title','新参考片')+'》'+('暂停在' if r['state']=='blocked' else '')+LABEL[r['phase']] for r in rows[:8]))
    else:
        m=re.fullmatch(r'(?:选择\s*)?([0-9]+)\s*(A|B|C|重新查价|重新检查|确认分镜|同意本批|确认并导出|修改后再看|暂停)',text,re.I)
        if not m:
            if text.upper() in ('A','B','C') and any(r['phase']=='choice' for r in rows):
                tell('请带上对应的序号，避免选错视频。\n'+'\n'.join(str(r['offer'])+text.upper()+'  '+json.loads(r['payload'])['title'] for r in rows if r['phase']=='choice'))
            elif text=='确认' and any(r['state']=='waiting' for r in rows):
                tell('请复制对应消息里的完整选项。这次没有启动制作。')
            else:return False
        else:
            n=int(m[1]);a=m[2].upper()
            t=next((r for r in rows if r['offer']==n and r['state']=='waiting'),None)
            sent=d.execute('select sent from v1_offers where seq=?',(n,)).fetchone()
            if not t:
                if not d.execute('select 1 from v1_log where seq=?',(n,)).fetchone():return False
                tell('这条选项已经失效，请看最新一条消息。')
            elif not sent or not sent[0] or not ts or ts<=sent[0]:
                tell('这次回复早于确认消息，请看最新一条。')
            else:
                p=t['phase'];x=json.loads(t['payload'])
                if a=='暂停':move(d,t,'paused','paused',x,'已暂停，保留当前文件。',mid)
                elif p=='price' and a=='重新查价':
                    phase=x.pop('price_return')
                    require(phase in ('make','repair','export') and not x.get('authorized'),'只允许重新获取报价')
                    move(d,t,phase,'queued',x,'仅重新读取报价，未授权生成。',mid)
                elif p=='choice' and a in ('A','B','C'):
                    x['choice']=a
                    d.execute('update jobs set choice=? where id=?',(a,t['job']))
                    move(d,t,'script','queued',x,'选好了 '+a+'，接下来写分镜。',mid)
                elif p=='canvas' and a=='重新检查':
                    phase=x.pop('canvas_return')
                    require(phase in ('make','repair') and not x.get('authorized'),'不能重新提交')
                    x['canvas_recheck']=True
                    move(d,t,phase,'queued',x,'正在重新检查原画布和素材。这一步不会提交视频。',mid)
                elif p=='plan' and a=='确认分镜':
                    move(d,t,'make','queued',x,'我会优先用已有素材，生成视频前发确认卡。',mid)
                elif p=='quote' and a=='同意本批':
                    pricing.budget(x['quote'])
                    require(x.get('price_files'),'未保存报价，不能授权')
                    d.execute('insert into v1_spend(job,offer,quote,approval) values(?,?,?,?)',(t['job'],n,js(x['quote']),mid))
                    x['authorized']=n
                    move(d,t,'approved','queued',x,'已确认这一次。核对参数和素材后提交，不自动重试。',mid)
                elif p=='preview' and a in ('确认并导出','修改后再看'):
                    if a=='确认并导出':
                        move(d,t,'export','queued',x,'我会导出你刚看过的版本，再检查一次。',mid)
                    else:move(d,t,'repair','queued',dict(x,feedback='用户要求修改，请先核实修改意见'),'已退回修改，修改后重新审片。',mid)
                else:tell('选项和当前步骤不匹配，请看原消息。')
    d.execute('insert into seen values(?)',(mid,))
    return True

def strings(items):
    return all(isinstance(s,str) and s.strip() for s in items)
def video_policy(x,model,spec,seconds):
    policy=x['settings']
    require(model.casefold()==policy['video_model'].casefold() and spec.casefold()==
            (policy['resolution']+' '+policy['ratio']).casefold(),'模型、清晰度或比例不符合本案设置')
    require(0<seconds<=policy['limit'] and (not policy['single'] or seconds==policy['seconds']),
            '本段时长与首次设置不符，不自动更换模型')

def inputs(project,q):
    require(q['kind'] in ('图片','视频','配音','导出') and strings([q[k] for k in ('purpose','model','spec','unit')]),'生成参数不完整')
    require(type(q['count']) is int and q['count']==1 and q['video_reference'] is False,'数量或参考模式无效')
    if q['kind']=='视频':
        require(isinstance(q['seconds'],list) and len(q['seconds'])==1 and type(q['seconds'][0]) in (float,int) and 0<q['seconds'][0],'每次只能生成一条视频')
    require(re.fullmatch(r'[\w-]{1,64}',q['unit']),'单元号无效')
    require(isinstance(q['evidence'],list) and q['evidence'],'缺少本次制作输入文件')
    return {s:digest(file(project,s)) for s in q['evidence']}
def music_review(project,sha,comparison):
    require(isinstance(comparison,dict) and comparison.get('成片校验')==sha,'缺少当前版本的配乐对听记录')
    require(strings([comparison.get(k) for k in ('音色与情绪','节奏与留白','动作秒点','对白与混音','来源与替代')]),'配乐对照不完整')
    m=json.loads(file(project,'配乐与卡点.json').read_text())
    required=[m['原片']]
    if m['等级']!='无配乐':
        required+=['原片混音.wav','人声候选.wav','伴奏候选.wav']
        require(strings([m.get('定稿曲目'),m.get('商用依据')]),'请记录曲目和来源')
    for name in required:
        require(m['文件校验'].get(name)==digest(file(project,name)),'原片或分轨已变化，请重新对听')
    return comparison

def confirm_duration(probe,seconds):
    from fractions import Fraction
    total=Fraction(str(probe['format']['duration']))
    track=next(s for s in probe['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
    length=int(track['duration_ts'])*Fraction(track['time_base'])
    require(length==seconds and total==seconds,f'整片应为{seconds}秒（含转场、声音和片尾），当前画面{float(length):.4f}秒、文件{float(total):.4f}秒，请重排后导出')
def binding(d):
    row=d.execute("""select v.* from v1_tasks v join video_threads t on t.job=v.job
      join instant_runs i on i.job=v.job and i.thread=t.thread and i.event='v1-'||v.rev
      where t.verified=1 and t.thread=? and i.state='running' and v.state='queued'""",(os.environ['CODEX_THREAD_ID'],)).fetchone()
    require(row,'当前对话没有对应的执行任务')
    return row
def apply(d,t,cmd,a):
    import v1_archive as store
    from v1_checks import check
    j=t['job'];p=t['phase'];x=json.loads(t['payload'])
    job=dict(d.execute('select * from jobs where id=?',(j,)).fetchone())
    project=Path(config()['projects'])/j
    require(x['skills']==locks(),'项目规则已变化，请先核对版本')
    products=Path(config()['products'])
    if x.get('isolated'):
        products=products/j
        require(products.parent==Path(config()['products']) and products.resolve()==products,'商品副本目录越界')
        products.mkdir(mode=0o700,exist_ok=True)
    def library(name):
        source=Path(x['settings']['source'])
        info=catalog.lookup(name,source)
        if x.get('isolated'):
            return task_assets.snapshot(products,j,info,source)
        return info
    if cmd=='next':
        if x.get('catalog') and x.get('product') and p!='spent':
            try:
                info=library(x['product'])
                require(not x.get('catalog_version') or info['version']==x['catalog_version'],'已核验商品发生变化')
                x['library']=info
                x['directory']=str(products/info['folder'])
            except (ValueError,RuntimeError,OSError) as exc:
                x['library_error']=str(exc) if type(exc) is ValueError else '本地商品资料不全，请核对目录和文件'
        return dict(phase=p,rev=t['rev'],project=str(project),url=job['url'],fetched=str(fetch.ready(j) or ''),products=x.get('directory') if x.get('isolated') else config()['products'],record=x)
    require(a['rev']==t['rev'],'已过期')
    if cmd=='product' and x.get('isolated') and p in ('intake','script','make','repair'):
        name=a['product']
        require(strings([name]) and (not x.get('product') or name==x['product']),'商品不匹配')
        info=library(name)
        require(not x.get('catalog_version') or info['version']==x['catalog_version'],'商品资料已变化')
        x.update(product=name,catalog_version=info['version'])
        with d:
            require(d.execute('update v1_tasks set payload=? where job=? and rev=?',(js(x),j,t['rev'])).rowcount==1,'版本已更新')
            d.execute('update jobs set product=? where id=?',(name,j))
        return dict(directory=str(products/info['folder']),library=info)
    def change(phase,msg='',state='queued'):
        with d:
            n=move(d,t,phase,state,x,msg,a)
        return {'saved':phase,'offer':n,'stop':True}
    if x.get('finish_only') and cmd in ('quote','reserve'):
        raise ValueError('本项目只保留已生成的首段，禁止新增生成')
    if cmd=='block':
        require(strings([a['reason']]),'缺原因')
        if a.get('missing_price') is True:
            require(p in ('make','repair','export') and not x.get('authorized'),'请先撤销原报价')
            x['price_return']=p
            return change('price',a['reason']+'\n本批未授权。报价可见后，回复「{号}重新查价」或「{号}暂停」。','waiting')
        if a.get('canvas_busy') is True:
            require(p in ('make','repair') and not x.get('authorized') and not x.get('finish_only'),'只支持生成前的画布重查')
            x['canvas_return']=p
            return change('canvas','剪映提示原画布被占用。关闭重复的画布页后，点下方「重新检查」或直接回复「重新检查」。','waiting')
        x['missing_product']=a.get('missing_product') is True and p in ('intake','script','make','repair')
        if x['missing_product']:a['reason']+='\n补齐本地资料后回复「补齐商品 商品名」。'
        return change(p,a['reason']+'\n我已保留进度，不会自动重复提交。','blocked')
    require(project.resolve(strict=True)==project and project.is_dir(),'本案目录不可用')
    if x.get('catalog') and cmd in ('assets','quote','reserve','candidate','verdict') and (cmd!='verdict' or a.get('result')=='通过'):
        wanted=x['product'] or a.get('product','')
        require(wanted and (cmd!='assets' or wanted==a['product']),'商品不匹配')
        info=library(wanted)
        if cmd=='assets':
            require(not x.get('catalog_version') or x['catalog_version']==info['version'],'原商品已变化，不能沿用旧版')
            require(a['image'] in info['files']['产品图'] and not a.get('rights')
                    and set(a['others'])<={f for group in info['files'].values() for f in group},'素材不属于本商品或凭证分类有误')
            x.update(catalog_version=info['version'],folder=info['folder'],product=wanted,source_record=info['record'])
        else:
            require(x.get('catalog_version')==info['version'] and x.get('folder')==info['folder'],'商品资料已变化，请重新核对')
    if cmd in ('ideas','plan') and x.get('catalog'):
        require(x['product'],'先核对本地商品')
        info=library(x['product'])
        require(not x.get('catalog_version') or x['catalog_version']==info['version'],'商品资料已变化，需重新核对策划')
        x.update(catalog_version=info['version'])
    if p=='intake' and cmd=='ideas':
        check(project,'ideas',a)
        require(len(a['ideas'])==len(set(a['ideas']))==3 and strings([a['title'],a['analysis'],*a['ideas']]),'需要三个不同方向')
        x.update({k:a[k] for k in ('title','analysis','ideas','analysis_fields')})
        require(strings([x['analysis_fields'][k] for k in '开头钩子 叙事结构 镜头语言 情绪曲线 卖点呈现 转化逻辑 待核实'.split()]),'拆解不完整')
        if x.get('isolated'):
            original=task_assets.checked(project,a['source'])
            x['reference_sha']=digest(original)
        x['ref']=store.sync_reference(job,file(project,a['source']),x)
        return change('choice',x['analysis']+'\n'+'\n'.join(k+' '+s for k,s in zip('ABC',x['ideas']))+'\n'+x['ref']['url']+'\n回复「{号}A」「{号}B」或「{号}C」选方向。','waiting')
    if p=='script' and cmd=='plan':
        check(project,'script',a)
        require(strings([a['script'],a['materials']]),'缺分镜或素材说明')
        x.update(script=a['script'],materials=a['materials'],attempt=0)
        store.sync_stage(job,'已有分镜')
        return change('plan',a['script']+'\n'+a['materials']+'\n回复「{号}确认分镜」或「{号}暂停」。这一步不授权生成。','waiting')
    if p in ('make','repair','export','approved') and cmd in ('quote','reserve','candidate'):
        product=products/x.get('folder',x['product'])
        require(product.parent==products and product.is_dir() and product.resolve()==product and '示例产品' not in product.name,'缺少对应商品目录')
        require(x.get('assets') and all(digest(file(product,k))==v for k,v in x['assets'].items()),'请先核验商品图片和素材版本')
    if p in ('make','repair') and cmd=='assets':
        product=products/x.get('folder',a['product'])
        require(product.parent==products and product.is_dir() and product.resolve()==product and '示例产品' not in product.name and (not x['product'] or x['product']==a['product']),'商品不匹配')
        require(a['verified'] is True and file(product,a['image']).suffix.lower() in ('.jpeg','.jpg','.png','.webp','.heic'),'缺实物图或未核对商品')
        x.update(product=a['product'],assets={k:digest(file(product,k)) for k in [a['image'],*a['others']]+([a['rights']] if a.get('rights') else [])})
        return change(p)
    if p in ('make','repair','export','approved') and cmd in ('quote','reserve'):
        q=a['quote']
        pins=inputs(project,q)
        if q['kind']=='图片':
            require(q['model'].casefold()==x['settings']['image_model'].casefold(),'图片模型与本案设置不符')
            require(re.fullmatch(r'[1-9][0-9]*[pPkK] [1-9][0-9]*:[1-9][0-9]*',q['spec']),'请填写图片清晰度和比例')
        if cmd=='quote':
            require((p=='export')==(q['kind']=='导出'),'只有已确认的导出阶段可申请导出费用')
        if q['kind']=='导出':
            require(digest(file(project,x['video']))==x['sha256'],'已确认的预览发生变化')
        if cmd=='reserve':
            require(p=='approved' and x.get('price_files'),'缺少已授权的报价')
        price_files=pricing.verify(project,q,a.get('price_readback'),
                                   x['price_files'] if cmd=='reserve' else None,file,digest)
        if cmd=='quote':x['price_files']=price_files
        if x.get('isolated'):
            media={'.png','.jpeg','.jpg','.heic','.webp','.mp4','.mov','.m4v','.wav','.mp3','.aac','.m4a'}
            task_assets.validate(project,product,x['assets'],[file(project,k) for k in pins if Path(k).suffix.lower() in media])
        if cmd=='reserve':
            require(p=='approved' and x['quote']==q,'本次参数未获确认')
        if x.get('replan') and cmd=='quote' and q['kind']=='视频':
            require(strings([a['script']]),'需要更新后的分镜')
            check(project,'script',a)
            x['script']=a['script']
            x.pop('replan')
        if q['kind']=='配音':
            record=file(project,'执行记录.json')
            pins['执行记录.json']=digest(record)
            plan=json.loads(record.read_text())
            units={row['单元号'] for row in plan['分镜表'] if row.get('单元号')}
            require(len(units)>1 and any(row.get('实际读法','').strip() for row in plan['台词表']),'单段用同期声，无对白不预制配音')
        if q['kind']=='视频':
            video_policy(x,q['model'],q['spec'],q['seconds'][0])
            if x['settings']['single']:
                require(len(json.loads(file(project,'制作基准.json').read_text())['单元'])==1,'整条一次生成不可拆成多个单元')
            require(p!='export','导出不允许触发视频生成')
            require(not any(r.get('unit')==q['unit'] and r['kind']=='视频' for r in x.get('receipts',[])),'此单元已经提交，请查询原任务')
            for name in ('制作基准.json','执行记录.json','生成输入-'+q['unit']+'.json','生成输入-'+q['unit']+'.剪映稿.txt'):
                pins[name]=digest(file(project,name))
            require(strings([a.get('actual')]),'请先从剪映读取实际参数和素材引用，再发卡或提交')
            readback=file(project,a['actual'])
            if cmd=='reserve' and x.get('preflight'):
                prior=x['preflight']
                require(readback!=file(project,prior['path']) and digest(file(project,prior['path']))==prior['sha256'],'请保留发卡时的记录，另存本次提交前回读')
            actual=dict(q,actual=a['actual'])
            stamp=digest(readback)
            check(project,'ready',actual)
            check(project,'verify',actual)
            evidence=json.loads(readback.read_text())
            settings=evidence['实际规格']
            if x.get('isolated'):
                files=[item['文件'] for item in evidence['素材']]
                task_assets.validate(project,product,x['assets'],files)
                for f in files:
                    require(Path(f).suffix.lower() not in {'.mp4','.mov','.m4v','.avi','.mkv','.webm'},'此卡未授权视频参考')
                    h=digest(Path(f))
                    require(h!=x.get('reference_sha'),'不能将原片作为生成素材')
                    pins['绑定素材:'+str(f)]=h
            require(stamp==digest(readback),'核对期间回读发生变化')
            require(strings([settings.get('参考模式')]),'请核对剪映参考模式')
            require(settings['模型']==q['model'] and q['spec']==settings['清晰度']+' '+settings['画幅'] and type(settings['条数']) is int and settings['条数']==1 and float(settings['秒数'])==q['seconds'][0],'剪映实际参数与本段方案不符，请先核对再继续')
            require(Path(json.loads(file(project,'制作基准.json').read_text())['本次产品目录'])==product,'本批商品目录不匹配')
            if cmd=='quote':
                x['preflight']=dict(path=a['actual'],sha256=stamp,mode=settings['参考模式'])
            elif x.get('preflight'):
                require(settings['参考模式']==prior['mode'],'参考模式已变化')
        if cmd=='quote':
            require(p!='approved','原确认须先作废')
            x.update(quote=q,pins=pins,resume=p)
            seconds=' · '+str(q['seconds'][0])+' 秒' if q['kind']=='视频' else ''
            model=(f"剪映已核对  {settings['模型']} · {settings['参考模式']}" if q['kind']=='视频' else f"报价模型  {q['model']}")
            return change('quote',f"【生成确认】\n{q['purpose']}\n{model}\n规格  {q['spec']}{seconds}\n{q['kind']} × {q['count']} · 不使用参考视频\n预计 {q['estimated_points']} 积分 · 上限 {q['max_points']} 积分\n只提交一次，报价变化须重新确认。\n回复「{{号}}同意本批」或「{{号}}暂停」。",'waiting')
        require(p=='approved' and x['quote']==q and pins==x['pins'],'参数或输入已变更')
        with d:
            require(d.execute('update v1_spend set receipt=? where offer=? and job=? and quote=? and receipt is null',('pending-'+str(x['authorized']),x['authorized'],j,js(q))).rowcount==1,'禁止重复提交')
            x['submit_price_files']=price_files
            require(d.execute("update v1_tasks set phase='spent',payload=? where job=? and phase='approved' and rev=?",(js(x),j,t['rev'])).rowcount==1,'确认已失效')
        return dict(once=True,quote=q,rev=t['rev'])
    if p=='approved' and cmd=='void':
        x.pop('authorized',None)
        x.pop('price_files',None)
        return change(x['resume'],'原确认已作废。我会重新核对本次参数。')
    if p=='spent' and cmd=='receipt':
        require(strings([a['task']]) and not a['task'].startswith('pending-'),'回执错误')
        actual=a.get('actual_points')
        require(actual is None or (type(actual) is int and actual>=0),'实际积分不明时请留空')
        with d:
            require(d.execute("update v1_spend set receipt=?,actual=? where offer=? and receipt=?",(a['task'],actual,x['authorized'],'pending-'+str(x['authorized']))).rowcount==1,'未知回执')
            x.pop('authorized',None)
            x.setdefault('receipts',[]).append(dict(task=a['task'],unit=x['quote']['unit'],kind=x['quote']['kind'],estimated_points=x['quote']['estimated_points'],actual_points=actual))
            return change(x['resume'],'已收到任务编号，接下来只跟进原任务。')
    if p in ('make','repair','export') and cmd=='candidate':
        final=p=='export'
        if final:require(digest(file(project,x['video']))==x['sha256'],'确认的预览文件已变更')
        v=file(project,a['video'])
        if x.get('isolated'):task_assets.validate(project,product,x['assets'],[v])
        probe=check(project,'exported' if final else 'preview',a)
        if x.get('seconds'):confirm_duration(probe,x['seconds'])
        h=digest(v)
        if not final:
            require(h!=x.get('sha256'),'返修版内容未变化')
            x['version']=j+'-'+str(t['rev'])
        else:
            x['preview_sha']=x['sha256']
            x['cover']=str(file(project,a['cover']))
        receipts=x.get('receipts',[])
        estimate=sum(i['estimated_points'] for i in receipts)
        actuals=[i['actual_points'] for i in receipts]
        spent=str(sum(actuals))+' 积分' if receipts and None not in actuals else '未核实，以剪映明细为准'
        x.update(video=str(v),sha256=h,cost=f'已确认报价合计 {estimate} 积分，实际扣费{spent}')
        return change('final' if final else 'review','已收到正式导出文件，正在复核。' if final else '预览已做好，接下来检查画面和声音。')
    if p in ('review','final') and cmd=='verdict':
        v=file(project,x['video'])
        require(digest(v)==x['sha256']==a['sha256'] and strings([a['review']]),'验收文件不匹配')
        x['review']=a['review']
        if a['result']=='待修' and x['attempt']<2:
            x['attempt']+=1
            return change('repair','我发现了需要修改的地方，正在安排第'+str(x['attempt'])+'次返修。\n'+x['review'])
        if a['result']!='通过':return change(p,'这版暂时不能交付。'+x['review'],'blocked')
        require(len(a['passes'])==5 and len(a['groups'])==4 and strings([*a['passes'],*a['groups']]),'缺少五遍复看或四组审片记录')
        x['music_compare']=music_review(project,x['sha256'],a.get('music_compare'))
        if p=='review':
            check(project,'preview',x)
            x['preview']=store.preview(job,v,x)
            return change('preview',x['review']+'\n'+x['preview']['url']+'\n请看带声音的完整预览，回复「{号}确认并导出」「{号}修改后再看」或「{号}暂停」。','waiting')
        require(a['matches_preview'] is True,'导出与预览不符')
        check(project,'release',x)
        x['film']=store.archive(job,v,file(project,x['cover']),x)
        return change('done',completion_note(x['film']['url']),'done')
    raise ValueError('当前阶段不接受这个动作')

if __name__=='__main__':
    os.umask(0o077)
    d=sqlite3.connect((ROOT/'运行/test.db').as_uri()+'?mode=rw',uri=True,timeout=15)
    d.row_factory=sqlite3.Row
    t=binding(d)
    print(js(apply(d,t,sys.argv[1],{} if sys.argv[1]=='next' else json.load(sys.stdin))))
