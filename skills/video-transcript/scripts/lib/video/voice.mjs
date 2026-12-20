import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
export function detectVoice() {
  const config=new URL('../../../../_lala_shared/config.json',import.meta.url);
  const cfg=JSON.parse(fs.readFileSync(config,'utf8'));
  const python=process.env.ARTICLE2MEDIA_ASR_PYTHON || cfg.asrPython || (process.platform==='win32'?'python':'python3');
  const backend=process.env.LALA_ASR_BACKEND || cfg.asrBackend;
  const model=process.env.ARTICLE2MEDIA_ASR_MODEL || cfg.asrModel;
  const result=spawnSync(python,['-c',`import sys,os
from pathlib import Path
b,m=sys.argv[1:]
if b=='mlx':
 import mlx_whisper
elif b=='faster':
 import faster_whisper
else: sys.exit('请选择 mlx 或 faster')
p=Path(m)
if not p.is_dir():
 from huggingface_hub import snapshot_download
 p=Path(snapshot_download(m,local_files_only=True))
if not (p/'config.json').is_file() or not any((p/x).is_file() for x in ['model.bin','weights.npz','weights.safetensors','model.safetensors']):sys.exit('缺少本地模型文件')
print(p.resolve())`,backend,model],{encoding:'utf8',timeout:60000,env:{...process.env,HF_HUB_OFFLINE:'1',PYTHONUTF8:'1'}});
  return result.status===0?{whisper:{python,model:result.stdout.trim().split('\n').at(-1),backend}}:{whisper:null,reason:result.error?.message||result.stderr?.trim().split('\n').at(-1)};
}
