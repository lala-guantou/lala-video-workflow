"""本地分离。输入为 music.py 生成的双声道 PCM。"""
import sys, subprocess, wave
from pathlib import Path
import weights

found=weights.find()
if not found:
    raise SystemExit('缺本地 htdemucs 权重，停止分离')
import torch
from demucs.api import Separator
from demucs.apply import BagOfModels
from demucs.repo import LocalRepo
from demucs.hf import load_safetensors_model
import yaml

class LocalSeparator(Separator):
    """仅打开检查通过的本地文件，避免初始化网络客户端。"""
    def _load_model(self):
        if found.suffix=='.safetensors':
            bag=yaml.safe_load((found.parent/'htdemucs.yaml').read_text())
            if bag['models']!=['955717e8']:
                raise ValueError('htdemucs 配置与权重不匹配')
            model=load_safetensors_model(found)
        else:
            bag={}
            model=LocalRepo(found.parent).get_model('955717e8')
        self._model=BagOfModels([model],bag.get('weights'),bag.get('segment')).eval()
        self._audio_channels=self._model.audio_channels
        self._samplerate=self._model.samplerate


root=Path(sys.argv[1])
with wave.open(str(root/'原片混音.wav')) as f:
    assert (f.getframerate(),f.getnchannels(),f.getsampwidth())==(44100,2,2)
    x=torch.frombuffer(bytearray(f.readframes(f.getnframes())),dtype=torch.int16).view(-1,2).T.float()/32768
if x.mean(0).std() == 0:
    raise SystemExit('无可分离的动态信号，先复核音轨')
_,tracks=LocalSeparator(device='cpu',shifts=0).separate_tensor(x,sr=44100)
voice=tracks.pop('vocals')
for name,t in [('人声候选',voice),('伴奏候选',sum(tracks.values()))]:
    if t.shape!=x.shape or not torch.isfinite(t).all():
        raise ValueError('分离结果异常')
    subprocess.run(['ffmpeg','-v','error','-n','-f','f32le','-ar','44100','-ac','2','-i','pipe:0',
                    '-c:a','pcm_f32le',str(root/(name+'.wav'))],input=t.T.contiguous().numpy().tobytes(),check=True)
