"""合成记录验证，未调用生成工具。"""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare as p

class Visual(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.pic=self.root/'test.png'
        self.pic.write_bytes(b'mock still')
        ref=self.root/'ref.png'
        ref.write_bytes(b'mock reference')
        self.look=dict(来源='原片',依据='2秒侧面',原帧='ref.png',原帧校验=p.music.digest(ref),
            必须保留=['后延颅骨','无发'],可调整='衣领',禁止偏离='人类头型',并排复核='模拟核验',
            结论='通过',定妆校验=p.music.digest(self.pic))
        self.card=dict(原句='后延颅骨，无发',外形对照=self.look)
        self.assets={'K':dict(类型='完整关键帧',名称='演示舱合成图',编号='K',文件位置=str(self.pic),关联镜号='S')}
        self.row=dict(区域='舱屏',类型='静态展示',内容与边界='横向眼周，不含鼻口')
        self.part=dict(其他=['K'],角色={'女主':'A'},画中画=[self.row],关键帧校验=p.music.digest(self.pic),
            构图复核='通过',动作切片=[dict(时段='0–2',主焦点=['女主'],画面短句='女主抬手。',所需秒='1',计时依据='模拟')],细节=dict(景别='近景',机位='平视',运镜='固定'))
    def lookcheck(self):
        p.check_look('A',self.card,self.pic,self.root)
    def panel(self):
        return p.panels('S',self.part,self.assets)
    def test_shape(self):
        self.lookcheck()
        self.card['原句']='银发女模特'
        self.assertRaises(ValueError,self.lookcheck)
    def test_changed_ref(self):
        (self.root/'ref.png').write_bytes(b'changed')
        self.assertRaises(ValueError,self.lookcheck)
    def test_failed(self):
        self.look['结论']='不通过'
        self.assertRaises(ValueError,self.lookcheck)
    def test_original(self):
        self.look.update(来源='原创',原帧='',原帧校验='',依据='剧本新增')
        self.lookcheck()
    def test_missing(self):
        self.part.pop('画中画')
        self.assertRaises(ValueError,self.panel)
    def test_empty_scene(self):
        self.assets['K']['类型']='场景'
        self.assertRaises(ValueError,self.panel)
    def test_changed_panel(self):
        self.pic.write_bytes(b'changed')
        self.assertRaises(ValueError,self.panel)
    def test_mirror(self):
        self.row.update(类型='真实镜像',对应角色='女主')
        self.assertIn('只反射女主',self.panel()[0])
        self.row.update(对应角色='路人')
        self.assertRaises(ValueError,self.panel)
    def test_motion(self):
        self.row.update(允许动作='扫描线下移')
        self.assertRaises(ValueError,self.panel)
        self.row.update(类型='动态展示')
        self.assertIn('仅允许扫描线下移',self.panel()[0])
    def test_eye(self):
        data=dict(资产表=list(self.assets.values()),分镜表=[dict(单元号='U',镜号='S',单元内起止秒='0–2')],
            台词表=[dict(镜号='S',角色='女主',实际读法='看这里',字音数=3,句号编号='L',单位内入出点='0–1',
                停顿='0',口音与情绪='平静',是否可见口型='是')])
        spec=dict(单元='U',镜头={'S':self.part},规格=dict(风格='科幻'),绑定顺序=['K'],画面约束='固定构图。')
        prompt=p.compact(data,spec,{'K':'@图片1'},dict(风格固定原句='科幻',声音方式='同期',保留表达={'S':dict(画面=['女主抬手'],台词=['看这里'])}),{},{})
        self.assertEqual(len(prompt.split('\n\n')),4)
        self.assertIn('镜头1｜0–2秒\n近景，平视，固定。女主抬手。',prompt)
        self.assertTrue(prompt.startswith('整体风格\n科幻\n\n参考素材\n'))
        self.assertIn('\n\n全片限制\n',prompt)
        for phrase in ['横向眼周，不含鼻口','内容静止','不发声、不对口型','仅现场女主','@图片1 演示舱合成图']:
            self.assertIn(phrase,prompt)
        self.assertNotIn('可见说话者对口型',prompt)

    def test_screen_without_frame(self):
        self.part.update(其他=[])
        del self.part['关键帧校验'],self.part['构图复核']
        text=self.panel()[0]
        self.assertIn('横向眼周，不含鼻口',text)
        self.assertNotIn('演示舱合成图',text)
        self.assertIn('不发声、不对口型',text)
        self.row['类型']='动态展示'
        self.assertRaises(ValueError,self.panel)
    def test_missing_registered_frame(self):
        self.part.update(其他=[])
        self.assertRaisesRegex(ValueError,'记录与实际绑定',self.panel)
    def test_action_frame_without_screen(self):
        self.part['画中画']=[]
        self.assertEqual(self.panel(),[])
        self.pic.write_bytes(b'changed')
        self.assertRaises(ValueError,self.panel)

    def test_group_mirrors(self):
        self.part['角色']['异客']='B'
        self.part['画中画']=[dict(类型='真实镜像',区域=area,对应角色=name,内容与边界=name+'上半身') for area,name in [('中央','女主'),('左侧','异客')]]
        text=''.join(self.panel())
        self.assertEqual(text.count('不独立发声'),1)
        self.assertIn('左侧仅显示异客上半身',text)
