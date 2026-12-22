"""拆解前先在后台服务里取好原片。

取片要启动 Chrome 和 Swift，分轨要用 torch，在 Codex 沙盒内都跑不起来，所以由固定脚本在对话开始前完成。
链接来自已核对本人身份的飞书消息，只作为一个参数传入，不经过 shell。
"""
import shutil,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SCRIPT=Path.home()/'.codex/skills/video-transcript/scripts/douyin.mjs'
MUSIC=Path.home()/'.codex/skills/_lala_shared/scripts/music.py'
DONE='取片完成'

class SplitError(RuntimeError):pass

def folder(job):
    import re
    if not re.fullmatch('[a-f0-9]{12}',job):raise ValueError('项目编号异常')
    path=ROOT/'任务'/job/'原片'
    if path.resolve()!=path or path.is_symlink():raise ValueError('任务目录不可使用链接')
    return path
def ready(job):
    p=folder(job)
    return p if (p/DONE).is_file() else None

def split(out,video,log,timeout=900):
    """分轨异常时停止，不写完成标记。"""
    try:
        for args in (['extract',str(out),video.name],['separate',str(out)]):
            subprocess.run([sys.executable,'-B',str(MUSIC),*args],stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=timeout,check=True)
    except (OSError,subprocess.SubprocessError) as exc:raise SplitError from exc
    (out/'配乐与卡点.json').unlink(missing_ok=True)  # 正式记录由本案自己建

def fetch(job,url,tries=2,timeout=1200):
    """成功返回目录，失败返回 None。已经取好的不重复下载。"""
    if ready(job):return folder(job)
    out=folder(job)
    out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    for _ in range(tries):
        if out.exists():shutil.rmtree(out)  # 只会是上次中断留下的半成品
        try:
            with (out.parent/'取片.log').open('w') as log:
                subprocess.run(['node',str(SCRIPT),url,str(out)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=timeout)
        except (OSError,subprocess.TimeoutExpired):pass
        # 原片已保存但转写或画面文字失败时，仍交给 Codex 按 Skill 核对并如实说明。
        if (out/'douyin-source.json').is_file() and any(out.glob('*.mp4')):
            with (out.parent/'分轨.log').open('w') as log:split(out,next(out.glob('*.mp4')),log)
            (out/DONE).touch()
            return out
    return None
