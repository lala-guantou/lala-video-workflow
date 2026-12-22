"""Never talk to live services. Temporary HOME including the app and SQLite."""
import os,sys,subprocess,tempfile,json,unittest
from pathlib import Path
from unittest.mock import patch
src=Path(__file__).resolve().parents[1]
def call(*args,**kw):subprocess.run([sys.executable,'-B',*args],check=True,**kw)
class Flow(unittest.TestCase):
    def setUp(self):
        # events.setup expects a real rollback journal
        import products
        self.cfg=dict(source=str(products.workspace()/'商品资料'),default_product='',image_model='Seedream 4.5',video_model='Seedance 2.0 Fast',resolution='480P',ratio='9:16',seconds=30,limit=15,single=False)
        products.settings().write_text(json.dumps(self.cfg))
        self.d=pilot.db(r/'运行/test.db')
        self.addCleanup((r/'运行/test.db').unlink)
        self.addCleanup(self.d.close)
        pilot.setup(self.d)
        self.c=dict(owner_open_id='owner',chat='oc_test')
        self.m=dict(sender=dict(sender_type='user',id='owner'),message_id='om_1',msg_type='text',create_time='3000',chat_type='p2p',chat_id='oc_test',body=dict(content=json.dumps(dict(text='看看 [视频](https://v.douyin.com/TEST/)\n商品：测试品'))))
    def send(self,**changes):pilot.receive(self.d,dict(self.m,**changes),self.c)
    def pending(self):return events.pending(self.d,'oc_test')
    def test_owner(self):
        self.send(chat_type='group');self.send(sender=dict(sender_type='user',id='other'))
        self.assertFalse(self.pending())
    def test_dedupe(self):
        self.send();self.send();self.assertEqual(len(self.pending()),1)
        self.send(message_id='om_2');self.assertEqual(len(self.pending()),2)
        self.assertEqual(len({i['job'] for i in self.pending()}),2)
    def test_trigger(self):
        self.send()
        e=events.claim(self.d,'oc_test')
        self.assertIsNone(events.claim(self.d,'oc_test'))
        with self.d:self.d.execute("update video_threads set verified=1,thread='test' where job=?",(e['job'],))
        events.finish(self.d,e,None)
        self.assertEqual(self.pending()[0]['event'],'v1-1')
        x=json.loads(v1.task(self.d,e['job'])['payload'])
        self.assertEqual((x['isolated'],x['product'],x['seconds']),(True,'测试品',30))
    def test_card(self):
        d=self.d
        self.send()
        j=self.pending()[0]['job']
        t=v1.task(d,j)
        x=json.loads(t['payload'])
        x['quote']={'kind':'视频','count':1,'estimated_points':36,'max_points':36}
        x['price_files']={'before':'hash'}
        with d:n=v1.move(d,t,'quote','waiting',x,'测试确认')
        with patch.object(cards,'ready',return_value=True),patch.object(cards,'cli',return_value={'message_id':'card'}):
            pilot.dispatch(d,self.c)
        e=dict(type='card.action.trigger',action_tag='button',operator_id='owner',chat_id='oc_test',host='im_message',event_id='1',message_id='card',timestamp=10**13,action_value=json.dumps(dict(flow='lala',seq=n,op='同意本批')))
        self.assertFalse(cards.accept(d,self.c,dict(e,operator_id='other')))
        self.assertFalse(cards.accept(d,self.c,dict(e,timestamp=1)))
        self.assertTrue(cards.accept(d,self.c,e))
        self.assertFalse(cards.accept(d,self.c,e))
        self.assertEqual(d.execute('select count(*) from v1_spend').fetchone()[0],1)
    def test_setup_choices(self):
        from products import profile,preferences
        for seq,values in [('',('Seedance 2.0 Fast',15,30)),('2',('Seedance 2.6 Flash',30,30)),('3',('PixVerse',60,60))]:
            answers=['','','',seq]+([''] if seq!='2' else [])+['','y']
            with patch('builtins.input',side_effect=answers):
                preferences()
            policy=profile()
            self.assertEqual((policy['video_model'],policy['limit'],policy['seconds']),values)
            self.assertEqual(policy['image_model'],'Seedream 4.5')
        before=profile()
        with patch('builtins.input',side_effect=['','','','2','','n']),self.assertRaises(SystemExit):preferences()
        self.assertEqual(profile(),before)
    def test_missing_product_return(self):
        self.send()
        j=self.pending()[0]['job']
        t=v1.task(self.d,j)
        v1.apply(self.d,t,'block',dict(rev=t['rev'],reason='缺商品图',missing_product=True))
        self.send(message_id='om_resume',body=dict(content=json.dumps(dict(text='补齐商品 测试品'))))
        t=v1.task(self.d,j)
        self.assertEqual((t['phase'],t['state']),('intake','queued'))
    def test_image_price(self):
        self.send()
        j=self.pending()[0]['job']
        root=Path(v1.config()['projects'])/j
        root.mkdir(exist_ok=True)
        (root/'idea.txt').write_text('mock')
        info=dict(kind='图片',purpose='定妆',model='Seedream 4.5',spec='2K 16:9',unit='A01',count=1,video_reference=False,estimated_points=9,max_points=9,evidence=['idea.txt'])
        (root/'receipt.json').write_text('{"mock":true}')
        def read(changes):
            (root/'price.json').write_text(json.dumps(dict(dict(info,source='receipt.json',limit_enforceable=True),**changes)))
            return v1.pricing.verify(root,info,'price.json',None,v1.file,v1.digest)
        self.assertEqual(set(read({})),{'price.json','receipt.json'})
        for bad in [dict(limit_enforceable=False),dict(estimated_points=True),dict(count=2),dict(model='wrong'),dict(video_reference=True)]:
            with self.assertRaises(ValueError):read(bad)
        for bad in [dict(count=2),dict(video_reference=True)]:
            with self.assertRaises(ValueError):v1.inputs(root,dict(info,**bad))
    def test_policy(self):
        for key,(model,res,limit,single) in v1.catalog.PRESETS.items():
            x={'settings':dict(self.cfg,video_model=model,resolution=res,limit=limit,single=single,seconds=limit)}
            v1.video_policy(x,model,res+' 9:16',limit)
            for m,spec,sec in [(model,'1080P 9:16',limit),('Other',res+' 9:16',limit),(model,res+' 9:16',limit+1)]:
                with self.assertRaises(ValueError):v1.video_policy(x,m,spec,sec)
            if single:
                with self.assertRaises(ValueError):v1.video_policy(x,model,res+' 9:16',limit-1)
    def test_local(self):
        import products
        path=Path(self.cfg['source'])
        products.init_product(path,'本地样本')
        folder=path/'本地样本'
        with self.assertRaises(ValueError):products.lookup('本地样本')
        data={k:'本地样本' for k in products.TEXT}
        (folder/'商品资料.json').write_text(json.dumps(data))
        with self.assertRaises(ValueError):products.lookup('本地样本')
        for group in products.GROUPS:(folder/group/'a.png').write_bytes(b'demo')
        info=products.lookup('本地样本')
        snap=v1.task_assets.snapshot(Path(v1.config()['products']),'mock',info,path)
        self.assertEqual(len(snap['hashes']),4)
        (folder/'产品图/a.png').write_bytes(b'changed')
        self.assertNotEqual(info['version'],products.lookup('本地样本')['version'])
        with self.assertRaises(ValueError):products.lookup('../外部')
        (folder/'产品图/link.png').symlink_to(folder/'产品图/a.png')
        with self.assertRaises(ValueError):products.lookup('本地样本')
    def test_bad_product(self):
        for text in ('商品：../旧项目','商品：甲\n商品：乙','产品：'):
            self.send(message_id='om_'+text,body=dict(content=json.dumps(dict(text='https://v.douyin.com/TEST/\n'+text))))
        self.assertFalse(self.pending())
    def test_price(self):
        for points,limit in [(None,0),(1,None),(True,3),(5,4),(-1,2)]:
            with self.assertRaises(ValueError):v1.pricing.budget(dict(estimated_points=points,max_points=limit))
        v1.pricing.budget(dict(estimated_points=0,max_points=0))
    def test_reprice(self):
        self.send()
        j=self.pending()[0]['job']
        t=v1.task(self.d,j)
        with self.d:v1.move(self.d,t,'make','queued',json.loads(t['payload']))
        t=v1.task(self.d,j)
        n=v1.apply(self.d,t,'block',dict(rev=t['rev'],missing_price=True,reason='无报价'))['offer']
        with self.d:
            self.d.execute('update v1_offers set sent=1 where seq=?',(n,))
            self.assertTrue(v1.reply(self.d,'om_price','oc_test',str(n)+'重新查价',100))
        self.assertEqual(v1.task(self.d,j)['phase'],'make')
        self.assertEqual(self.d.execute('select count(*) from v1_spend').fetchone()[0],0)
    def test_roundtrip(self):
        # Simulate service boundaries only. No real media or authorization.
        d=self.d
        self.send()
        j=self.pending()[0]['job']
        product=Path(self.cfg['source'])/'one'
        product.mkdir()
        (product/'photo.png').write_bytes(b'product')
        info=dict(folder='one',record='record',version='rev',files={'产品图':['photo.png']},hashes={'photo.png':v1.digest(product/'photo.png')})
        root=Path(v1.config()['projects'])/j
        root.mkdir(exist_ok=True)
        for name in ('ref.mp4','a.mp4','b.mp4','final.mp4','cover.png','prompt.txt','生成输入-U01.json','生成输入-U01.剪映稿.txt'):
            (root/name).write_text(name)
        probe=dict(format=dict(duration='30'),streams=[dict(codec_type='video',time_base='1/30',duration_ts=900)])
        def act(cmd,**data):
            t=v1.task(d,j)
            return v1.apply(d,t,cmd,dict(data,rev=t['rev']))
        def click(op):
            n=v1.task(d,j)['offer']
            with d:
                d.execute('update v1_offers set sent=1 where seq=?',(n,))
                self.assertTrue(v1.reply(d,'om_click'+str(n),'oc_test',str(n)+op,100))
        with patch.object(v1.catalog,'lookup',return_value=info),patch.object(v1_checks,'check',return_value=probe),patch.object(v1_archive,'sync_reference',return_value={'url':'url'}),patch.object(v1_archive,'sync_stage'),patch.object(v1_archive,'preview',return_value={'url':'preview'}),patch.object(v1_archive,'archive',return_value={'url':'final'}):
            act('ideas',title='临时任务',analysis='测试',ideas=list('甲乙丙'),source='ref.mp4',analysis_fields={k:k for k in '开头钩子 叙事结构 镜头语言 情绪曲线 卖点呈现 转化逻辑 待核实'.split()})
            click('B')
            act('plan',script='台词',materials='原图')
            click('确认分镜')
            self.assertEqual(d.execute('select count(*) from v1_spend').fetchone()[0],0)
            act('assets',product='测试品',image='photo.png',others=[],verified=True)
            folder=act('next')['record']['directory']
            (root/'制作基准.json').write_text(json.dumps({'本次产品目录':folder}))
            (root/'执行记录.json').write_text('{}')
            quote=dict(kind='视频',purpose='测试',model='Seedance 2.0 Fast',spec='480P 9:16',unit='U01',count=1,seconds=[15],estimated_points=48,max_points=48,video_reference=False,evidence=['prompt.txt'])
            for file in ('before','after'):
                (root/file).write_text(json.dumps({'实际规格':{'模型':'Seedance 2.0 Fast','清晰度':'480P','画幅':'9:16','条数':1,'秒数':15,'参考模式':'图'},'素材':[{'文件':folder+'/photo.png'}]}))
            for when in ('first','second'):
                (root/(when+'.json')).write_text(json.dumps({'mock':when}))
                (root/when).write_text(json.dumps(dict(quote,source=when+'.json',limit_enforceable=True)))
            with self.assertRaises(ValueError):act('quote',quote=quote,actual='before')
            with self.assertRaises(ValueError):act('quote',quote=dict(quote,count=2),price_readback='first',actual='before')
            act('quote',quote=quote,actual='before',price_readback='first')
            body=d.execute('select body from review_outbox order by rowid desc limit 1').fetchone()[0]
            self.assertIn('预计 48 积分',body)
            self.assertIn('上限 48 积分',body)
            with self.assertRaises(ValueError):act('reserve',quote=quote,actual='after',price_readback='second')
            click('同意本批')
            with self.assertRaises(ValueError):act('reserve',quote=quote,actual='after',price_readback='first')
            second=(root/'second').read_text()
            (root/'second').write_text(json.dumps(dict(json.loads(second),estimated_points=49)))
            with self.assertRaises(ValueError):act('reserve',quote=quote,actual='after',price_readback='second')
            (root/'second').write_text(second)
            self.assertTrue(act('reserve',quote=quote,actual='after',price_readback='second')['once'])
            with self.assertRaises(ValueError):act('reserve',quote=quote,actual='after',price_readback='second')
            act('receipt',task='mock-receipt')
            act('candidate',video='a.mp4')
            act('verdict',result='待修',review='测试返修',sha256=v1.digest(root/'a.mp4'))
            self.assertEqual(v1.task(d,j)['phase'],'repair')
            (root/'配乐与卡点.json').write_text(json.dumps({'原片':'ref.mp4','等级':'无配乐','文件校验':{'ref.mp4':v1.digest(root/'ref.mp4')}}))
            for file in ('b.mp4','final.mp4'):
                act('candidate',video=file,cover='cover.png')
                sha=v1.digest(root/file)
                compare={k:k for k in '音色与情绪 节奏与留白 动作秒点 对白与混音 来源与替代'.split()}
                compare['成片校验']=sha
                act('verdict',result='通过',review='已核对',passes=list('一二三四五'),groups=list('甲乙丙丁'),sha256=sha,music_compare=compare,matches_preview=True)
                if file=='b.mp4':click('确认并导出')
            self.assertEqual(v1.task(d,j)['phase'],'done')
    def test_access(self):
        j='ab1234567890'
        for kind in ('readOnly','dangerFullAccess','externalSandbox','workspaceWrite'):
            x=events.access(dict(sandbox=dict(type=kind,writableRoots=['/own'])),j)
            policy=x['sandboxPolicy']
            self.assertEqual((x['approvalPolicy'],policy['type'],policy['networkAccess']),('never','workspaceWrite',True))
            self.assertEqual(set(policy['writableRoots']),{str(r/'运行'),str(r/'任务'/j),
                str(Path(v1.config()['projects'])/j),str(Path(v1.config()['products'])/j)})
            self.assertEqual(x['cwd'],str(r/'任务'/j))
        with self.assertRaises(ValueError):events.access({},'../escape')
        link=Path(v1.config()['projects'])/'abcdefabcdef'
        link.symlink_to(r)
        with self.assertRaises(ValueError):events.access({},link.name)
    def test_fetch(self):
        import fetch
        def fake(ok):
            def run(cmd,**kw):
                if cmd[0]!='node':return
                out=Path(cmd[-1]);out.mkdir()
                (out/'half').touch()
                if ok:
                    (out/'a.mp4').write_bytes(b'v');(out/'douyin-source.json').write_text('{}')
            return run
        self.send()
        j=self.pending()[0]['job']
        with patch.object(fetch.subprocess,'run',side_effect=fake(True)) as run:
            self.assertTrue(events.prepare(self.d,j,1))
            self.assertTrue(events.prepare(self.d,j,1))
            self.assertEqual(run.call_count,3)  # 取片、提取、分轨各一次
        self.assertEqual(v1.apply(self.d,v1.task(self.d,j),'next',{})['fetched'],str(fetch.folder(j)))
        self.send(message_id='om_bad')
        j=next(i['job'] for i in self.pending() if i['job']!=j)
        with patch.object(fetch.subprocess,'run',side_effect=fake(False)) as run:
            self.assertFalse(events.prepare(self.d,j,1))
            self.assertEqual(run.call_count,2)
        t=v1.task(self.d,j)
        self.assertEqual((t['phase'],t['state']),('intake','blocked'))
        self.assertIn('没能取到',self.d.execute('select body from review_outbox order by rowid desc limit 1').fetchone()[0])
        v1.finished(self.d,j,1,True)
        self.assertEqual(v1.task(self.d,j)['rev'],t['rev'])
    def test_split_failure(self):
        import fetch
        self.send()
        j=self.pending()[0]['job']
        with patch.object(fetch,'fetch',side_effect=fetch.SplitError):
            self.assertFalse(events.prepare(self.d,j,1))
        self.assertEqual(v1.task(self.d,j)['state'],'blocked')
        self.assertIn('分轨失败',self.d.execute('select body from review_outbox order by rowid desc limit 1').fetchone()[0])
    def test_weights(self):
        sys.path.insert(0,str(s/'_lala_shared/scripts'))
        import weights
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,dict(XDG_CACHE_HOME=tmp)):
            for k in ('HF_HUB_CACHE','HF_HOME','TORCH_HOME'):os.environ.pop(k,None)
            self.assertIsNone(weights.find())
            old=Path(tmp)/'torch/hub/checkpoints'/weights.LEGACY
            old.parent.mkdir(parents=True);old.touch()
            self.assertEqual(weights.find(),old)
            snap=Path(tmp)/'huggingface/hub'/weights.HF_MODEL/'snapshots/x'
            snap.mkdir(parents=True);(snap/'955717e8.safetensors').touch()
            self.assertEqual(weights.find(),old)
            (snap/'htdemucs.yaml').touch()
            self.assertEqual(weights.find(),snap/'955717e8.safetensors')
    def test_conflict(self):
        p=s/'lala-creative/SKILL.md'
        data=p.read_bytes()
        try:
            p.write_bytes(b'local')
            with self.assertRaises(subprocess.CalledProcessError):call(src/'install.py','install',capture_output=True)
            self.assertEqual(p.read_bytes(),b'local')
        finally:p.write_bytes(data)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        h=Path(tmp).resolve()
        original_home=os.environ["HOME"]
        os.environ['HOME']=str(h)
        r=h/'Library/Application Support/LalaWorkflow'
        s=h/'.codex/skills'
        for _ in range(2):call(src/'install.py','install')
        (r/'base.json').write_text(json.dumps({k:k for k in 'BASE FINAL REF FILM IDEA'.split()}))
        sys.path.insert(0,str(r))
        import pilot,v1,events,progress_card as cards,v1_archive,v1_checks,canvas_video
        result=unittest.main(exit=False)
        if not result.result.wasSuccessful():sys.exit(1)
        call(src/'base/test_setup.py')
        os.environ["HOME"]=original_home
        call(s/'_lala_shared/scripts/smoke.py')
        for suite in ("test_split.py","test_subject.py","test_visual.py","test_stability.py","test_slices.py"):call("-m","unittest","discover","-s",s/"_lala_shared/tests","-p",suite)
