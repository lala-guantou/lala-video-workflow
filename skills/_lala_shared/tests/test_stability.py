import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import production as gate,prepare

class Stability(unittest.TestCase):
    def setUp(self):
        self.d=dict(分镜表=[dict(镜号='1',单元号='U'),dict(镜号='2',单元号='U',产品露出与特写='水光叠金网')],台词表=[dict(镜号='2',角色='外星人',实际读法='靠多肽协同')],资产表=[],创意总表=[dict(声音路线='同期')])
        self.b=gate.template(self.d)
    def check(self):
        gate.check_snapshot(self.d,self.b)
    def test_voice(self):
        self.d['台词表'][0]['角色']='女主'
        self.assertRaisesRegex(ValueError,'角色',self.check)
    def test_text(self):
        self.d['台词表'][0]['实际读法']='我说靠多肽协同'
        self.assertRaisesRegex(ValueError,'实际读法',self.check)
    def test_reorder(self):
        self.d['分镜表'].reverse()
        self.assertRaises(ValueError,self.check)
    def test_fx(self):
        self.d['分镜表'][1]['产品露出与特写']='包装'
        self.assertRaises(ValueError,self.check)
    def test_time(self):
        self.d['台词表'][0]['实测入出点']='1–2'
        self.check()
    def test_prior(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'A.txt'
            for _ in range(2):prepare.write_preview(f,'原句',None)
            self.assertRaises(ValueError,prepare.write_preview,f,'改写',None)
            self.assertEqual(f.read_text(),'原句')
            prepare.write_preview(f,'定稿','用户指定')
            self.assertEqual(f.read_text(),'定稿')
            self.assertEqual(next((Path(tmp)/'提示词历史').rglob('A.txt')).read_text(),'原句')
