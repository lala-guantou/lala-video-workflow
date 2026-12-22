"""Connect the installed tool package's checks to the Feishu workflow."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SHARED = Path.home() / '.codex/skills/_lala_shared'


def _within(root, value):
    candidate = root / value
    resolved = candidate.resolve(strict=True)
    if root not in resolved.parents or candidate.absolute() != resolved:
        raise ValueError('路径越界或包含链接')
    return resolved


def _run(*command, cwd):
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError((result.stdout + '\n' + result.stderr).strip())
    return result.stdout


def _media(project, video):
    tool = shutil.which('ffprobe') or Path.home() / '.local/bin/ffprobe'
    probe = json.loads(_run(tool, '-v', 'error', '-show_streams', '-show_format',
                            '-of', 'json', video, cwd=project))
    streams = probe.get('streams', [])
    types = {stream['codec_type'] for stream in streams
             if not stream.get('disposition', {}).get('attached_pic')}
    duration = float(probe.get('format', {}).get('duration', 0))
    if not {'audio', 'video'} <= types or not math.isfinite(duration) or duration <= 0:
        raise ValueError('视频缺少有效的画面、声音或时长')
    return probe


def check(project: Path, stage: str, data: dict):
    config = json.loads((SHARED / 'config.json').read_text())
    project = _within(Path(config['projects']).resolve(strict=True), Path(project))
    if not project.is_dir():
        raise ValueError('项目路径必须是目录')
    for folder, dirs, files in os.walk(project):
        for name in dirs + files:
            item = Path(folder) / name
            if item.is_symlink() or not (item.is_file() or item.is_dir()):
                raise ValueError('项目内包含链接或非普通文件')

    def script(name, *args):
        return _run(sys.executable, '-B', SHARED / 'scripts' / name, *args, cwd=project)

    if stage in ('ideas', 'script'):
        return script('story.py', 'directions' if stage == 'ideas' else 'script', project)
    if stage in ('ready', 'verify'):
        unit = data['unit']
        if not re.fullmatch(r'[\w-]{1,64}', unit):
            raise ValueError('生成单元号无效')
        for name in ('制作基准.json', f'生成输入-{unit}.json'):
            payload = json.loads((project / name).read_text(encoding='utf-8-sig'))
            product = payload.get('本次产品目录')
            if product:
                products = Path(config['products']).resolve(strict=True) / project.name
                if not Path(product).is_absolute() or not _within(products, product).is_dir():
                    raise ValueError('产品目录无效')
        args = (_within(project, data['actual']),) if stage == 'verify' else ()
        return script('prepare.py', stage, project, unit, *args)
    if stage in ('preview', 'release', 'exported'):
        video = _within(project, data['video'])
        output = project / '成片'
        if video.suffix.lower() != '.mp4' or not video.is_file():
            raise ValueError('请提供项目内的 MP4 视频')
        if stage == 'exported':
            if video.parent != output:raise ValueError('导出目录错误')
        elif stage == 'release':
            record = json.loads((project / '执行记录.json').read_text(encoding='utf-8-sig'))
            declared = _within(project, record['交付表'][0]['文件'])
            if video.parent != output or video != declared:
                raise ValueError('交付记录必须对应本案成片目录中的待归档文件')
            script('project.py', 'check', project, '--release')
        elif output in video.parents:
            raise ValueError('预览须保存在成片目录之外')
        return _media(project, video)
    raise ValueError(f'未知校验阶段 {stage}')
