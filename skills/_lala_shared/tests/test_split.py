"""离线交接检查。仅在临时项目中使用模拟记录。"""
import json,re,sys,subprocess,tempfile,unittest,shutil
from pathlib import Path
S=Path(__file__).resolve().parents[1]

class Split(unittest.TestCase):
    def test_links(self):
        for name in ('lalaqianchuan2','lala-creative','lala-production','lala-review'):
            p=S.parent/name
            text=(p/'SKILL.md').read_text()
            self.assertIn('name: '+name+'\n',text)
            self.assertIn('$'+name,(p/'agents/openai.yaml').read_text())
            for path in re.findall(r'\]\(([^)]+)\)',text):
                self.assertTrue((p/path).is_file(),path)
    def test_sources(self):
        sys.path.insert(0,str(S/'scripts'))
        import story
        self.assertEqual(len(story.structures()),8)
        self.assertEqual(len(re.findall('^## [0-9]{2}　',(S/'references/方法论.md').read_text(),re.M)),12)
    def call(self,*args):
        return subprocess.run([sys.executable,'-B',S/'scripts/project.py',*args],text=True,capture_output=True)
    def test_project_without_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            shared=Path(tmp)/'shared'
            for name in ('scripts','assets'):
                shutil.copytree(S/name,shared/name,ignore=shutil.ignore_patterns('*.html'))
            schema=shared/'assets/项目执行表字段.json'
            fields=json.loads(schema.read_text())
            self.assertEqual((len(fields),sum(map(len,fields.values()))),(13,220))
            project=Path(tmp)/'本案'
            def run(*args):
                return subprocess.run([sys.executable,'-B',shared/'scripts/project.py',*args],
                                      text=True,capture_output=True)
            run('init',project,'测试','','','').check_returncode()
            data=json.loads((project/'执行记录.json').read_text())
            self.assertEqual({k:list(rows[0]) for k,rows in data.items()},fields)
            run('check',project).check_returncode()
            run('output-dir',project).check_returncode()
            result=run('check',project,'--release')
            self.assertNotEqual(result.returncode,0)
            self.assertIn('暂不签收正式版',result.stdout)
            self.assertFalse(list(Path(tmp).rglob('*.html')))
            fields['分镜表'].append('镜号')
            schema.write_text(json.dumps(fields))
            invalid=Path(tmp)/'坏字段'
            self.assertNotEqual(run('init',invalid,'测试','','','').returncode,0)
            self.assertFalse(invalid.exists())
    def test_rebuild_offline_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills=Path(tmp)/'skills'
            for name in ('_lala_shared','lalaqianchuan2','lala-creative','lala-production','lala-review'):
                shutil.copytree(S.parent/name,skills/name,ignore=shutil.ignore_patterns('*.html','config.json'))
            shared=skills/'_lala_shared'
            subprocess.run([sys.executable,'-B',shared/'scripts/handbook.py'],check=True,capture_output=True)
            docs=shared/'docs'
            self.assertEqual({p.name for p in shared.rglob('*.html')},{'千川复刻操作手册.html','项目执行表.html'})
            manual=(docs/'千川复刻操作手册.html').read_text()
            pages=json.JSONDecoder().raw_decode(manual.split('const pages=',1)[1])[0]
            self.assertEqual([p['id'] for p in pages if p['group']=='制作方法论'],['m'+str(i) for i in range(1,13)])
            form=(docs/'项目执行表.html').read_text()
            self.assertIn('千川复刻操作手册.html#m12',form)
            self.assertEqual(json.loads(form.split('id="schema">',1)[1].split('</script>',1)[0]),
                             json.loads((shared/'assets/项目执行表字段.json').read_text()))
    def test_independent(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'独立项目'
            self.call('init',root,'测试','','','').check_returncode()
            record=root/'执行记录.json'
            d=json.loads(record.read_text())
            self.assertFalse(any(d['资产表'][0].values()))
            self.assertEqual(len(d),13)
            self.assertNotEqual(self.call('check',root,'--release').returncode,0)
            self.call('output-dir',root).check_returncode()
            clip=root/'成片'/'模拟.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=160x120:d=1',clip],check=True)
            row=d['交付表'][0]
            row.update(文件=str(clip),版本='test',时长与分辨率='1s 160x120',音画验收人='模拟',最终母版版本='test',正式版或审片版='候选正式版')
            row.update(dict.fromkeys('结构 内容 技术 合规 全片原速复看'.split(),'通过'))
            row.update(dict.fromkeys('语言与音色试听 电平与时间轴复核 标签与演示同步 产品比例和包装 手机复看'.split(),'通过｜模拟'))
            d['分镜表'][0].update(镜号='S01',单元号='U01',起止秒='0–1',观众要看懂什么='测试',必拍动作与验收标准='黑场',是否有对白='否')
            d['复盘表'][0].update(镜号='S01',必须出现的动作='黑场',实际画面与声音='黑场',静音遮字结论='黑场',复检结论='通过',通过或待修='通过')
            record.write_text(json.dumps(d))
            result=self.call('check',root,'--release')
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            row['手机复看']='待修'
            record.write_text(json.dumps(d))
            self.assertIn('手机复看',self.call('check',root,'--release').stdout)
            d['参考总表'][0]['来源']='有参考'
            record.write_text(json.dumps(d))
            self.assertIn('拆解与迁移',self.call('check',root,'--release').stdout)

if __name__=='__main__': unittest.main()
