"""本案原片音轨、配乐分析与卡点核验。只读写本地文件。"""
import argparse, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path
from decimal import Decimal as D
from fractions import Fraction
from production import time, valid

FILE='配乐与卡点.json'
MIX='原片混音.wav'
STEMS=['人声候选.wav','伴奏候选.wav']
LEVELS=('核心爆点型','情绪增强型','普通背景型','无配乐')
OPTIONS=('高度还原','痛点变化','卖点变化','用户指定')

def need(ok,msg):
    if not ok: raise ValueError('配乐检查：'+msg)

def require(row,fields):
    for key in fields.split():
        need(valid(row.get(key)) and row[key].strip() not in ('无','待核','未核','待确认','未验'), '缺少'+key)

def local(root,name):
    p=(root/name).resolve(strict=True)
    need(p.is_relative_to(root.resolve()) and p.is_file(),'须使用本案文件')
    return p

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()

def probe(path):
    raw=subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)])
    return json.loads(raw)['streams']

def save(root,m):
    p=root/FILE
    with tempfile.NamedTemporaryFile(dir=root,mode='w',delete=False) as f:
        json.dump(m,f,ensure_ascii=False,indent=2)
    Path(f.name).replace(p)

def read(root):
    need((root/FILE).is_file(),'请先执行 music.py extract')
    m=json.loads(local(root,FILE).read_text(encoding='utf8'))
    need(m['原片'] in m['文件校验'],'缺原片记录')
    for name,value in m['文件校验'].items():
        need(digest(local(root,name))==value,name+' 已变化，重做相关分析')
    return m

def extract(root,name,index):
    src=local(root,name)
    paths=probe(src)
    audio=[x for x in paths if x['codec_type']=='audio']
    need(any(x['codec_type']=='video' for x in paths),'缺视频轨')
    need(not (root/FILE).exists(),'已有记录，禁止覆盖')
    if audio:
        need(index is not None or len(audio)==1,'多音轨请用 --track 指定从零开始的音轨号')
        if index is None: index=0
        need(0<=index<len(audio),'音轨编号越界')
    else: need(index is None,'原片没有音轨')
    name=str(src.relative_to(root.resolve()))
    m={'原片':name,'音轨':index,'文件校验':{name:digest(src)},'等级':'' if audio else '无配乐',
       '爆点名称':'','卡点':[],'定稿曲目':'','商用依据':''}
    if audio:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            out=Path(tmp)/MIX
            subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-i',str(src),'-map',f'0:a:{index}',
                            '-ar','44100','-ac','2','-c:a','pcm_s16le',str(out)],check=True)
            need(out.stat().st_size>80,'音轨为空')
            with (root/MIX).open('xb') as target, out.open('rb') as f:
                shutil.copyfileobj(f,target)
        m['文件校验'][MIX]=digest(root/MIX)
    save(root,m)

def separate(root):
    m=read(root)
    need(MIX in m['文件校验'],'无原片音轨')
    need(all(not (root/p).exists() for p in STEMS),'分离文件已存在，禁止覆盖')
    # torch 在 Codex 沙盒里会崩溃。后台取片时已在原片目录分好，音轨完全一致才复用。
    made=(root/m['原片']).parent
    if made!=root and all((made/p).is_file() for p in (MIX,*STEMS)) and digest(made/MIX)==m['文件校验'][MIX]:
        for name in STEMS:
            shutil.copyfile(made/name,root/name)
            m['文件校验'][name]=digest(root/name)
        return save(root,m)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        (Path(tmp)/MIX).symlink_to(local(root,MIX))
        subprocess.run(['uv','run','--no-project','--offline','--python','3.11','--with','demucs==4.1.0','--with','numpy',
                        'python',str(Path(__file__).with_name('stems.py').resolve()),tmp],check=True)
        for name in STEMS:
            (Path(tmp)/name).rename(root/name)
            m['文件校验'][name]=digest(root/name)
    save(root,m)

def num(v):
    n=D(str(v))
    need(n.is_finite(),'时间必须为有限数')
    return n

def check(root,data,r,stage):
    m=read(root)
    level=m['等级']
    need(level in LEVELS,'未判断配乐等级')
    require(r['原片理解'],'视听风格')
    if m['音轨'] is not None:
        need(MIX in m['文件校验'],'缺混音')
        status,_,detail=r['核看']['单独听音'].partition('｜')
        need(status=='已听' and valid(detail),'请实际听原片，在核看「单独听音」记录已听｜听到的内容')
    else:
        need(level=='无配乐' and not any(x['codec_type']=='audio' for x in probe(local(root,m['原片']))),'音轨记录与原片不符')
    need(isinstance(m['卡点'],list),'卡点须为数组')
    if level=='无配乐':
        need(not m['卡点'],'无配乐不应编造音乐卡点')
    if level=='核心爆点型':
        require(m,'爆点名称')
        point=next((p for p in r['爆点元素'] if p['名称']==m['爆点名称']),None)
        need(point and m['卡点'],'核心配乐须关联爆点和原片时间点')
    plan=stage in ('plan','script','release')
    script=stage in ('script','release')
    shots={s['镜号']:s for s in data['分镜表']} if script else {}
    if level=='核心爆点型' and stage!='source':
        options=OPTIONS[:3] if stage=='directions' else [r['新片因果']['方案类型']]
        for name in options:
            idea=r['指定方向'] if name=='用户指定' else r['方向对照'][name]
            need(m['爆点名称'] in idea['对应爆点'],name+' 未关联配乐爆点')
    if stage=='release' and level!='无配乐':
        require(m,'定稿曲目 商用依据')
        final=local(root,data['交付表'][0]['文件'])
        streams=probe(final)
        need(any(x['codec_type']=='audio' for x in streams),'成片没有音轨')
    if not m['卡点']:
        return m
    if stage=='release':
        require(m,'成片校验')
        need(digest(final)==m['成片校验'],'成片已变化，重新复测')
        video=next((x for x in streams if x['codec_type']=='video'),None)
        need(video,'成片无视频轨')
        fps=Fraction(video['avg_frame_rate'])
        need(fps>0 and fps==Fraction(video['r_frame_rate']),'请核对恒定帧率导出版本')
        frame=D(fps.denominator)/fps.numerator
    seen=set()
    for p in m['卡点']:
        require(p,'原段 音乐事件 原画动作')
        seg=r['逐段'][p['原段']]
        t=num(p['原秒'])
        a,b=time(seg['原片']['起止秒'])
        need(a<=t<b and (t,p['音乐事件']) not in seen,'原片卡点越界或重复')
        seen.add((t,p['音乐事件']))
        if level=='核心爆点型':
            need(any(e['段号']==p['原段'] for e in point['依据']),'核心卡点缺对应的爆点依据')
        if not plan: continue
        require(p,'新镜 新动作')
        need(p['新镜'] in seg['新镜号'],'卡点未落实到迁移镜号')
        beat,action=num(p['音乐秒']),num(p['动作秒'])
        need(min(beat,action)>=0,'负时间')
        if beat!=action: require(p,'错拍理由')
        print(f"{p['原段']} {t}秒 → {p['新镜']} 音乐 {beat}秒 {p['音乐事件']} ｜ 画面 {action}秒 {p['新动作']}")
        if not script: continue
        shot=shots[p['新镜']]
        start,end=time(shot['起止秒'])
        need(start<=action<end and beat<max(time(s['起止秒'])[1] for s in shots.values()),'新片卡点越界')
        if p.get('类型')=='切镜': need(action==start,'切镜卡点须落在新镜起点')
        need(p.get('类型') in ('切镜','镜内动作'),'明确切镜或镜内动作')
        need(p['新动作'] in shot['动作手势表情与视线'] and p['音乐事件'] in shot['声音来源与动作时间'],'新镜动作或音乐事件未写入分镜')
        if stage=='release':
            require(p,'复看依据')
            x,y=num(p['实测音乐秒']),num(p['实测动作秒'])
            need(0<=min(x,y) and max(x,y)<num(video['duration']),'实测点越界')
            need(max(abs(x-beat),abs(y-action),abs((y-x)-(action-beat)))<=frame,'成片偏差超过一帧 '+p['新镜'])
    return m

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='op',required=True)
    ex=sub.add_parser('extract')
    ex.add_argument('folder',type=Path)
    ex.add_argument('source')
    ex.add_argument('--track',type=int)
    sub.add_parser('separate').add_argument('folder',type=Path)
    args=cli.parse_args()
    root=args.folder.resolve(strict=True)
    if args.op=='extract': extract(root,args.source,args.track)
    else: separate(root)
    print(root/FILE)
