"""No external files, submissions, or network access."""
import subprocess,sys,tempfile,json,shutil
from pathlib import Path
S=Path(__file__).resolve().parents[1]
def run(*cmd):
    return subprocess.run(cmd,check=True,capture_output=True,encoding='utf8')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'模拟 项目'
    run(sys.executable,'-B',S/'scripts/project.py','init',root,'测试','','','')
    assert len(json.loads((root/'执行记录.json').read_text(encoding='utf8')))==13
    run(sys.executable,'-B',S/'scripts/project.py','check',root)
    print('项目建档与结构检查通过')
    if shutil.which('node'):
        sub=root/'测试 文件.srt'
        sub.write_text('1\n00:00:00,000 --> 00:00:01,000\n字幕测试\n',encoding='utf8')
        run('node',S.parent/'video-transcript/scripts/transcribe.mjs',sub,'--out',root/'转写')
        assert '字幕测试' in (root/'转写/article.md').read_text(encoding='utf8')
        print('字幕转写通过')
    else: print('未运行字幕测试，缺 Node.js')
    if all(shutil.which(k) for k in ('ffmpeg','ffprobe')):
        run('ffmpeg','-v','error','-f','lavfi','-i','color=black:s=160x120:d=1','-f','lavfi','-i','sine=frequency=440:duration=1','-c:v','mpeg4','-c:a','aac',root/'clip.mp4')
        run(sys.executable,'-B',S/'scripts/music.py','extract',root,'clip.mp4')
        assert (root/'原片混音.wav').stat().st_size>100
        print('合成片音轨提取通过')
    else:print('未运行音轨测试，缺 FFmpeg 或 FFprobe')
