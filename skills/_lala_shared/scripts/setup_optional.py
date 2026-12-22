"""Explicit opt-in downloads for local speech recognition or source separation."""
import argparse,json,subprocess,sys,shutil,os
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('component',choices=['asr','stems'])
p.add_argument('--download',action='store_true',required=True)
args=p.parse_args()
config=Path(__file__).resolve().parents[1]/'config.json'
c=json.loads(config.read_text(encoding='utf8'))
if not shutil.which('uv'):p.error('请先安装 uv')
if args.component=='asr':
    v=Path(c['workspace']).expanduser()/('.asr-'+c['asrBackend'])
    if not v.exists(): subprocess.run(['uv','venv','--python','3.11',v],check=True)
    if not (v/'pyvenv.cfg').is_file() or v.is_symlink():p.error('语音虚拟环境目录冲突')
    exe=v/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    pack={'mlx':'mlx-whisper','faster':'faster-whisper'}[c['asrBackend']]
    subprocess.run(['uv','pip','install','--python',exe,pack,'huggingface-hub','socksio'],check=True)
    subprocess.run([exe,'-c','from huggingface_hub import snapshot_download;import sys;snapshot_download(sys.argv[1])',c['asrModel']],check=True)
    c['asrPython']=str(exe)
    config.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf8')
else:
    import weights
    runtime=['uv','run','--no-project','--python','3.11','--with','demucs==4.1.0','--with','numpy']
    subprocess.run([*runtime,'python','-c','import demucs.api'],check=True)
    if not weights.find():
        subprocess.run([*runtime,'--with','socksio','python','-c',
                        'from huggingface_hub import snapshot_download; snapshot_download("adefossez/HTDemucs",allow_patterns=["htdemucs.yaml","955717e8.safetensors"])'],check=True)
    if not weights.find():p.error('未找到完整的分轨模型')
