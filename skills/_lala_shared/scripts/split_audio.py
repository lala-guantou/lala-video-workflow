"""按顺序给定每段秒数，切分 PCM WAV，校验采样级拼回一致。"""
import argparse
from fractions import Fraction
import hashlib
from pathlib import Path
import wave

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('master',type=Path)
p.add_argument('out',type=Path)
p.add_argument('length',nargs='+',type=Fraction)
a=p.parse_args()
with wave.open(str(a.master),'rb') as original:
    fmt=original.getparams()
    sizes=[t*fmt.framerate for t in a.length]
    if any(t<=0 or t.denominator!=1 for t in sizes) or sum(sizes)!=fmt.nframes:
        p.error(f'段长应为正、对应整数采样帧，合计必须等于母版 {fmt.nframes}/{fmt.framerate} 秒。未裁剪或补零。')
    a.out.mkdir(parents=True,exist_ok=False)
    before=hashlib.sha256()
    after=hashlib.sha256()
    for i,count in enumerate(map(int,sizes),1):
        path=a.out/f'{i:02}.wav'
        data=original.readframes(count)
        if len(data)!=count*fmt.nchannels*fmt.sampwidth:
            raise ValueError('母版存在截断，停止使用本次输出')
        before.update(data)
        with wave.open(str(path),'wb') as w:
            w.setparams(fmt._replace(nframes=count))
            w.writeframes(data)
        with wave.open(str(path),'rb') as r:
            if r.getparams()!=fmt._replace(nframes=count):
                raise ValueError('输出参数不一致')
            after.update(r.readframes(count))
        print(path, count, '采样帧')
    if before.digest()!=after.digest():
        raise ValueError('拼回校验失败，停止使用本次输出')
    print('拼回与母版一致。仍需试听切点是否截字。')
