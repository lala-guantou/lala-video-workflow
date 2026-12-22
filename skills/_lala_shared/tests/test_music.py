"""用临时合成片检查离线提取、配乐记录、镜头关系与交付偏差。"""
from pathlib import Path
import sys, unittest, tempfile, subprocess
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import music as m

class Music(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.file=cls.root/'clip.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=160x120:r=25:d=3',
                        '-f','lavfi','-i','sine=frequency=440:duration=3','-shortest','-c:v','libx264','-c:a','aac',str(cls.file)],check=True)
        m.extract(cls.root,'clip.mp4',None)
        m.separate(cls.root)
        cls.base=m.read(cls.root)
        cls.base.update(等级='核心爆点型',爆点名称='停拍',定稿曲目='测试曲',商用依据='合成测试',
                        成片校验=m.digest(cls.file),
                        卡点=[dict(原段='R1',原秒='1',音乐事件='停拍',原画动作='抬眼',新镜='S1',新动作='抬眼',类型='镜内动作',
                                音乐秒='1',动作秒='1.5',错拍理由='留白',实测音乐秒='1',实测动作秒='1.5',复看依据='模拟')])
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def setUp(self):
        self.doc=deepcopy(self.base)
        self.p=self.doc['卡点'][0]
        self.data=dict(分镜表=[dict(镜号='S1',起止秒='0–3',动作手势表情与视线='抬眼',声音来源与动作时间='停拍')],
                       创意总表=[dict(音乐与动作声计划='测试曲')],交付表=[dict(文件='clip.mp4')])
        self.r=dict(原片理解=dict(视听风格='停拍抬眼'),核看=dict(单独听音='已听｜测试信号'),爆点元素=[dict(名称='停拍',依据=[dict(段号='R1')])],新片因果=dict(方案类型='高度还原'),
                    方向对照={k:dict(对应爆点=['停拍']) for k in m.OPTIONS},逐段=dict(R1=dict(原片=dict(起止秒='0–3'),新镜号=['S1'])))
    def check(self,stage='release'):
        m.save(self.root,self.doc)
        return m.check(self.root,self.data,self.r,stage)
    def test_reuse_split(self):
        """后台已分好的音轨只在原片音轨完全一致时复用。"""
        from unittest.mock import patch
        for same in (True,False):
            with self.subTest(same=same),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve();made=root/'原片';made.mkdir()
                for name in ('clip.mp4',m.MIX,*m.STEMS):
                    (made/name).write_bytes((self.root/name).read_bytes())
                m.extract(root,'原片/clip.mp4',None)
                if not same:(made/m.MIX).write_bytes(b'other')
                with patch.object(m.subprocess,'run',side_effect=RuntimeError('separate')):
                    if same:
                        m.separate(root)
                        self.assertEqual({k:m.read(root)['文件校验'][k] for k in m.STEMS},{k:m.digest(root/k) for k in m.STEMS})
                    else:
                        with self.assertRaisesRegex(RuntimeError,'separate'):m.separate(root)
    def test_phases(self):
        for stage in ['source','directions','plan','script','release']: self.check(stage)
    def test_no_early_track(self):
        self.doc.pop('定稿曲目')
        self.doc.pop('商用依据')
        for k in m.STEMS: self.doc['文件校验'].pop(k)
        for level in m.LEVELS[1:3]:
            self.doc.update(等级=level,卡点=[])
            for stage in ('source','directions','plan','script'): self.check(stage)
    def test_unheard(self):
        self.r['核看']['单独听音']='未直接听验，按频谱判断'
        with self.assertRaisesRegex(ValueError,'实际听原片'): self.check('source')
    def test_core(self):
        self.doc['卡点']=[]
        with self.assertRaisesRegex(ValueError,'核心配乐'): self.check('source')
    def test_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run(['ffmpeg','-v','error','-i',str(self.file),'-an','-c:v','copy',str(root/'silent.mp4')],check=True)
            m.extract(root,'silent.mp4',None)
            self.assertEqual(m.read(root)['等级'],'无配乐')
    def test_missing(self):
        for key in ['定稿曲目','商用依据']:
            with self.subTest(key=key):
                old=self.doc[key]; self.doc[key]=''
                with self.assertRaisesRegex(ValueError,key): self.check()
                self.doc[key]=old
    def test_wrong_time(self):
        for k,v in dict(原秒='3',音乐秒='4',动作秒='3',错拍理由='',类型='切镜',新镜='X',新动作='转身',实测动作秒='1.55',实测音乐秒='0.90').items():
            with self.subTest(key=k):
                old=self.p[k];self.p[k]=v
                with self.assertRaises(ValueError):self.check()
                self.p[k]=old
    def test_relation(self):
        self.p.update(实测音乐秒='0.97',实测动作秒='1.53')
        with self.assertRaisesRegex(ValueError,'一帧'):self.check()
    def test_version(self):
        self.doc['成片校验']='stale'
        with self.assertRaisesRegex(ValueError,'变化'):self.check()
    def test_choice(self):
        self.r['方向对照']['卖点变化']['对应爆点']=[]
        with self.assertRaisesRegex(ValueError,'未关联'):self.check('directions')
    def test_background(self):
        self.doc.update(等级='普通背景型',卡点=[])
        self.check()
    def test_unit(self):
        import prepare
        shot=self.data['分镜表'][0]
        shot.update(单元号='U2',起止秒='10–13',单元内起止秒='0–3')
        self.p['动作秒']='11.5'
        self.data.update(资产表=[dict(编号='A',名称='角色',类型='角色',固定描述原句='测试')],台词表=[])
        part=dict(细节=dict(景别='近景',机位='平视',运镜='固定'),动作切片=[dict(时段='0–3',主焦点=['她'],画面短句='她抬眼。',所需秒='1',计时依据='模拟')])
        spec=dict(单元='U2',规格=dict(风格='写实'),绑定顺序=['A'],镜头=dict(S1=part),画面约束='不加字。')
        base=dict(声音方式='无对白',风格固定原句='写实',保留表达={'S1':dict(画面=['抬眼'],台词=[])},固定卡=dict(A=dict(原句='测试')))
        args=(self.data,spec,{'A':'@图片1'},base,{},self.doc)
        text=prepare.compact(*args)
        self.assertIn('1.5秒抬眼',text)
        self.assertIn('不生成背景音乐',text)
        part['动作切片'][0]['画面短句']='她转身。'
        with self.assertRaisesRegex(ValueError,'遗漏卡点动作'): prepare.compact(*args)
    def test_root(self):
        with self.assertRaises(ValueError):m.local(self.root,__file__)

if __name__=='__main__':unittest.main()
