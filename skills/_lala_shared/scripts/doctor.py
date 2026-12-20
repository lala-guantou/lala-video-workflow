"""Local checks only. No paid actions or network activity."""
import json,sys,shutil,subprocess,os,tempfile
from pathlib import Path
S=Path(__file__).resolve().parents[1]
skills=S.parent
cfg=json.loads((S/'config.json').read_text(encoding='utf8'))
print('配置文件',S/'config.json')
for key in ('workspace','projects','products'):
    p=Path(cfg[key]).expanduser()
    print(key,p,'可用' if p.is_dir() else '未建立')
for n in ('lalaqianchuan2','lala-creative','lala-production','lala-review','video-transcript'):
    if not (skills/n/'SKILL.md').is_file():raise SystemExit('缺少 '+n)
import story
from project_fields import load_fields
print('项目执行表', len(load_fields()), '张')
if len(story.structures())!=8:raise SystemExit('广告结构缺失')
for name in ('ffmpeg','ffprobe','node','curl','uv'):
    print(name,shutil.which(name) or '未找到')
if shutil.which('node'):
    doctor=skills/'video-transcript/scripts/doctor.mjs'
    proc=subprocess.run(['node',doctor,'--browser'],capture_output=True,encoding='utf8',timeout=100)
    if proc.returncode: print('视频提取检查失败',proc.stderr[-400:])
    else:print(proc.stdout)
torch=Path(os.environ.get('TORCH_HOME',Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'torch'))
print('伴奏分离权重', '已找到' if (torch/'hub/checkpoints/955717e8-8726e21a.th').is_file() else '未找到，仅影响分离')
print('剪映 MCP、账号和弹卡权限须由宿主 Agent 核对，不发任务试连。')
