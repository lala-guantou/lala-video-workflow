import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare as p

class Eye(unittest.TestCase):
    def setUp(self):
        self.row=dict(时段='7.59–9.03',主焦点=['两人'],画面短句='两人跨进蓝门。',所需秒='1.2',计时依据='分镜预估')
        self.part=dict(动作切片=[self.row])
    def check(self):
        return p.slices('S04',self.part,'7.59–9.03')
    def test_pass(self):
        self.assertEqual(len(self.check()),1)
    def test_many_moves(self):
        self.row.update(时段='7.59–8.3',所需秒='0.5',画面短句='两人牵手。')
        self.part['动作切片'].append(dict(self.row,时段='8.3–9.03',所需秒='1.2',画面短句='两人跨进蓝门。'))
        self.assertRaisesRegex(ValueError,'超出切片',self.check)
    def test_legacy(self):
        self.part['画面短句']='两人牵手。'
        self.assertRaises(ValueError,self.check)
    def test_foci(self):
        self.row.update(主焦点=['产品','水珠','女主'],画面短句='产品和水珠同时出现，女主微笑。')
        self.assertRaisesRegex(ValueError,'主焦点',self.check)
    def test_repeated_transition(self):
        self.part['转场句']=self.row['画面短句']
        self.assertRaisesRegex(ValueError,'重复指令',self.check)
    def test_global(self):
        self.assertRaisesRegex(ValueError,'重复指令',p.unique_sentences,'全段','不生成背景音乐。','不生成背景音乐。')
    def test_overlap(self):
        self.part['动作切片'].append(self.row)
        self.assertRaisesRegex(ValueError,'重叠',self.check)
    def test_sentences(self):
        self.row.update(画面短句='两人牵手穿过光门。蓝光映在衣袖上，滑音掠过。')
        self.assertEqual(self.check()[0][1],self.row['画面短句'])
    def test_dialogue(self):
        line=dict(句号编号='L6',实际读法='刚敷完水润还不够吗？',字音数=9,单位内入出点='11.57–12.78',停顿='0')
        self.assertRaisesRegex(ValueError,'超过每秒',p.dialogue,line)
    def test_estimate(self):
        spec=dict(镜头=dict(S04=self.part))
        self.assertRaisesRegex(ValueError,'预估',p.require_timing,spec)
        self.row['计时依据']='原片｜模拟7.59–8.79'
        p.require_timing(spec)

    def test_keep(self):
        base=dict(保留表达={'S':dict(画面=['水光铺开','金带织网'],台词=['长效补水','多肽协同'])})
        lines=[dict(实际读法='长效补水，多肽协同。')]
        beats=[('0–2','水光铺开。'),('2–4','金带织网。')]
        p.keep_expression(base,'S',beats,lines)
        for bad in [beats[::-1],beats[:1],[('0–4','手指点包装。')]]:
            self.assertRaises(ValueError,p.keep_expression,base,'S',bad,lines)
        self.assertRaises(ValueError,p.keep_expression,base,'S',beats,[dict(实际读法='长效补水，看看包装。')])
