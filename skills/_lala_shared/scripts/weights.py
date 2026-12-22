"""查找 demucs 4.1.0 的本地分轨权重。只看本机文件，不联网。"""
import os
from pathlib import Path

HF_MODEL = 'models--adefossez--HTDemucs'
LEGACY = '955717e8-8726e21a.th'

def _dir(name, default):
    value = os.environ.get(name)
    return Path(value).expanduser() if value else default

def find():
    """返回已就绪的权重路径，没有则返回 None。

    demucs 先从 Hugging Face 取 safetensors，取不到才退回旧的 .th 下载地址，
    所以两种都算就绪。
    """
    cache = _dir('XDG_CACHE_HOME', Path.home()/'.cache')
    hub = _dir('HF_HUB_CACHE', _dir('HF_HOME', cache/'huggingface')/'hub')
    for snapshot in sorted((hub/HF_MODEL/'snapshots').glob('*')):
        model = snapshot/'955717e8.safetensors'
        if model.is_file() and (snapshot/'htdemucs.yaml').is_file():
            return model
    legacy = _dir('TORCH_HOME', cache/'torch')/'hub/checkpoints'/LEGACY
    return legacy if legacy.is_file() else None
