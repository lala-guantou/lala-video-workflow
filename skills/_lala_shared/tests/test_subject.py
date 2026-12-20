from pathlib import Path
import tempfile,sys,unittest,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare

class Subject(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.src=self.root/'real.png'
        self.src.write_bytes(b'real')
        self.toy=self.root/'toy.png'
        self.toy.write_bytes(b'toy')
        self.card=dict(首次出场形态='脆皮乳瓶玩偶',图中形态='脆皮乳瓶玩偶',改造前原图编号='P')
    def check(self):
        prepare.check_subject('T',self.card,self.toy,{'P':dict(文件位置=str(self.src),是否确认='已核验')},[self.root])
    def test_toy(self): self.check()
    def test_direct(self):
        self.card['改造前原图编号']='无改造'
        self.check()
    def test_copy(self):
        self.toy.write_bytes(self.src.read_bytes())
        with self.assertRaises(ValueError):self.check()
    def test_wrong(self):
        self.card['图中形态']='真实乳瓶'
        with self.assertRaises(ValueError):self.check()
    def test_missing(self):
        self.card['改造前原图编号']='missing'
        with self.assertRaises(ValueError):self.check()
    def output(self):
        (self.root/'执行记录.json').write_text('{}')
        return subprocess.run([sys.executable,str(Path(prepare.__file__).with_name('project.py')),'output-dir',str(self.root)],capture_output=True,text=True)
    def test_output(self):
        self.output().check_returncode()
        p=self.root/'成片'/'old.mp4'
        p.write_bytes(b'old')
        self.assertEqual(self.output().stdout.strip(),str(p.parent))
        self.assertEqual(p.read_bytes(),b'old')
    def test_link(self):
        (self.root/'成片').symlink_to(self.root.parent)
        self.assertNotEqual(self.output().returncode,0)
