"""生成两份离线页面。加 --check 仅核对分发文件。"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vendor'))
import re,markdown,html,json
from project_fields import SCHEMA, load_fields
S=Path(__file__).resolve().parents[1]
docs=S/'docs'
out=docs/'千川复刻操作手册.html'
pages=[]
def page(id,group,title,body):
 pages.append(dict(id=id,group=group,title=title,body=body))
def md(v):
 return markdown.markdown(v,extensions=['tables','fenced_code','sane_lists']).replace('<table>','<div class="scroll"><table>').replace('</table>','</table></div>')
sources=[
 ('总控与交接',S.parent/'lalaqianchuan2/SKILL.md','t',0),
 ('总控与交接',S/'references/项目约定.md','t',1),
 ('创意策划',S.parent/'lala-creative/SKILL.md','r',0),
 ('内容生产',S.parent/'lala-production/SKILL.md','r',6),
 ('成片验收',S.parent/'lala-review/SKILL.md','v',0),
 ('制作方法论',S/'references/方法论.md','m',0)]
links={path:'#'+prefix+str(offset+1) for _,path,prefix,offset in sources}
links[SCHEMA]='项目执行表.html'
for group,path,prefix,offset in sources:
 raw=path.read_text(encoding='utf8').split('\n# ',1)[-1].removeprefix('# ')
 def replace_link(match):
  target=(path.parent/match[2]).resolve()
  return '['+match[1]+']('+links.get(target, __import__('os').path.relpath(target,docs).replace(chr(92),'/'))+')'
 raw=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',replace_link,raw)
 intro,*sections=raw.split('\n## ')
 title,body=intro.split('\n',1)
 if not sections:
  page(prefix+str(offset+1),group,title,md(body))
 for idx,sect in enumerate(sections,1):
  t,content=sect.split('\n',1)
  page(prefix+str(offset+idx),group,re.sub(r'^\d+　','',t),md((body if idx==1 else '')+'\n'+content))
# 下载后可用 file:// 直接打开，不依赖本地服务器。只在生成网页时嵌入字段快照。
template=(S/'templates/项目执行表.html.in').read_text(encoding='utf8')
if template.count('__PROJECT_FIELDS__') != 1:
 raise ValueError('项目执行表模板缺少唯一的字段插入点')
snapshot=json.dumps(load_fields(),ensure_ascii=False).replace('<',r'\u003c')
form=template.replace('__PROJECT_FIELDS__',snapshot)
for i,(file,title,desc) in enumerate([
 ('story','拆解和迁移','逐段核对原片、选定方向和脚本中的动作或原句。程序检查记录是否齐全，剧情是否合理仍需要逐镜判断。'),
 ('production','制作基准与导演复核','检查镜头调度、统一配音、固定描述和版本。程序不会替你判断创意是否有说服力。'),
 ('prepare','资产和引用','内部导演稿保留完整分镜，剪映稿按风格、锚点、动作台词、附加信息四段输出。核对文件、镜号、台词时间及每处引用。verify 依赖真实界面或工具回执，程序本身无法看见剪映。'),
 ('project','项目和交付','普通检查列出缺项。正式版检查还核对镜头、台词、口型、接点及验收记录。'),
 ('split_audio','对白切分','按实际切点切分已有音频，不负责合成声音。'),
 ('music','配乐与卡点','提取本案音轨，沿用视听风格记录，核对关键卡点。'),
 ('stems','分离人声与伴奏','本地估计人声与伴奏，音效可能混入，必须试听。')],1):
 src=(S/'scripts'/f'{file}.py').read_text(encoding='utf8')
 page('c'+str(i),'检查与工具',title,f'<p>{desc}</p><details><summary>查看程序原文　{file}.py</summary><pre>{html.escape(src)}</pre></details>')
data=json.dumps(pages,ensure_ascii=False).replace('</','<\\/')
manual=r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>千川复刻操作手册 · Lala</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#fafaf6;color:#182f2d;font:16px/1.8 -apple-system,"PingFang SC",sans-serif}button,input{font:inherit;color:inherit}button,a{cursor:pointer}a{color:#006c61;text-underline-offset:4px}button{border:0;background:none;text-align:left}button:hover,a:hover{color:#b44322}aside{position:fixed;width:272px;inset:0 auto 0 0;background:#ebeee8;overflow:auto;padding:0 17px 40px;z-index:4}.brand{font:bold 32px Georgia;letter-spacing:-2px}.brand span{font:600 13px system-ui;letter-spacing:1px;margin-left:12px}.top{position:sticky;top:0;background:#ebeee8;padding:24px 6px 15px}.top input{width:100%;margin-top:18px;background:#fff;border:none;padding:10px 12px;font-size:14px;border-radius:6px}nav button{width:100%;padding:8px 10px;display:flex;gap:10px;font-size:14px;line-height:1.55;border-radius:5px}nav b{font:12px/22px monospace;opacity:.7}nav .on{background:#145a50;color:white}nav h4,.eyebrow{font-size:12px;letter-spacing:2px;color:#53706a;margin:24px 10px 8px}main{margin-left:272px;padding:0 clamp(24px,5vw,96px) 80px}article,header{max-width:1130px;margin:auto}header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px}header{padding:22px 0;border-bottom:1px solid #d3dcd6;font-size:13px;color:#48625c}h1,h2,h3{line-height:1.35}h1{font-size:clamp(31px,3.5vw,52px);letter-spacing:-.04em;margin:32px 0 12px}h2{margin:34px 0 16px;font-size:23px}h3{margin:34px 0 12px}p{max-width:76ch}li{margin:10px 0}ol,ul{padding-left:1.5em}.scroll,pre{overflow:auto}table{border-collapse:collapse;width:100%;font-size:15px;text-align:left}th,td{padding:13px 15px;vertical-align:top;border-bottom:1px solid #d7ded8;min-width:110px}th{background:#e5ebe5;white-space:nowrap}tr:hover td{background:#f1f3ee}pre{background:#122f2b;color:#f5f5e8;padding:20px;white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.8 monospace}article{overflow-wrap:anywhere}code{font-size:.91em}summary{cursor:pointer;font-weight:600;padding:12px 0}mark{background:#ffdc8b}.muted{color:#546961;font-size:14px}.timeline{background:#123f39;color:#fff;padding:24px 28px 26px;margin-top:28px;border-radius:12px}.timeline .row{font-size:13px;color:#cfe3d9}.ticks{height:11px;margin-top:22px;background:repeating-linear-gradient(90deg,#93b5a8 0 1px,transparent 1px 1.25%);opacity:.65}.track{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin:8px 0 22px}.track button{background:#276158;color:#fff;padding:14px 10px;border-radius:4px;font-weight:600;text-align:center}.track button:hover{background:#39776a}.track button.active{background:#ffc391;color:#48230e}.track small{display:block;font:12px monospace;opacity:.85;margin-bottom:7px}.timeline h2{margin:0;font-size:23px}.timeline p{color:#eef8f2;margin:10px 0 18px}.timeline a{color:#ffcc9f;font-size:14px;margin-right:22px;display:inline-block}.tag{font-size:13px;color:#ffcc9f}.shortcut{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}.shortcut a{padding:5px 14px;background:#e7eee8;border-radius:5px;text-decoration:none;font-size:14px}.entry{display:block;width:100%;padding:17px 0;border-bottom:1px solid #d5dbd4}.entry div{font-size:14px;margin-top:5px}.foot{margin-top:40px;border-top:1px solid #cfd9d3;padding-top:20px;font-size:14px}#menu{display:none}.notice{padding:16px 20px;background:#ffedda;margin-top:20px;font-size:15px}aside .close{display:none}
@media(max-width:1050px){.track{grid-template-columns:repeat(3,1fr)}.track button{padding:9px}.track small{display:inline;margin-right:6px}}
@media(max-width:800px){aside{display:none;width:min(90vw,330px);box-shadow:0 0 0 100vw #112e2955}aside.show,#menu,aside .close{display:block}main{margin:0;padding:0 18px 50px}header{padding:14px 0}h1{font-size:30px}.timeline{padding:18px}.track button{font-size:14px}.track small{display:block;margin:0 auto 3px}.timeline .row{flex-wrap:wrap}body{font-size:15px}th,td{padding:10px;min-width:95px}.brand span{font-size:12px}.close{float:right}}
@media print{aside,header,.foot{display:none}main{margin:0;padding:0}.scroll{overflow:visible}table{font-size:10px}td,th{min-width:0}*{print-color-adjust:exact}}
</style>
<aside><div class="top"><button class="close">关闭</button><div class="brand">Lala<span>千川复刻手册</span></div><input id="search" type="search" placeholder="搜索规则、模板、字段  /" aria-label="搜索全部规则"></div><nav></nav></aside>
<main><header><button id="menu">☰ 目录</button><span id="crumb"></span><button onclick="window.print()">打印本页 ↗</button></header><article></article></main>
<script>
const pages=DATAHERE, $=s=>document.querySelector(s),art=$('article'),side=$('aside'),input=$('#search'),nav=$('nav')
const stages=[
['理解原片','谁会看，为什么接着看？','对照实际画面、对白和时间码，还原故事与视听风格。记录原片如何从第一句推进到购买理由。','拆解十二层',['r1','m1','m2']],
['结构归类','先认出广告是怎样说服人的','从八种结构里选主结构，必要时搭配辅助结构。把每个环节标回原片。例如剧情种草要找到冲突、追问、回应和人物反馈。','按原片选结构',['r2','m2']],
['提炼爆点','什么设计让人记住它？','找出能解释停留和购买意愿的关键片段。用一小段话讲清创意手法、剪辑节奏和卖点如何配合。','原话与镜头作依据',['r3','m2']],
['保留替换','保留说服方式，替换不适用的内容','把结构、爆点、视听风格、节奏和销售逻辑指向的片段合并。逐段说明保留什么、替换什么、依据是什么。','按段做取舍',['r4','m3','m4','m12']],
['三个方向','同一条参考片，三种改法','先给剧情梗概、视听风格和核心爆点。①高度还原给出基准，②只换痛点，③只换卖点和演示。选中一个再写完整脚本。','方向三选一',['r5','m11']],
['脚本分镜','把选中的表达追到具体镜头','对照原段功能、选中动作或原句和新镜号。复核每十秒新增信息、最长空档和各销售环节占比。','检查承接关系',['r6','m8','m12','c1']],
['制作交付','从定妆图到最终成片','核对人物、场景和产品图，锁定声音和镜头。逐处检查提示词原生引用，核价并授权。自动剪辑、加字幕和配乐，完整成片确认后导出到本案「成片」目录。','补图、视频及预览按需确认',['r7','r8','v1','v2','m5','m9','c2','c3']]]
const get=id=>pages.find(p=>p.id===id), link=id=>'<a href="#'+id+'">'+get(id).title.split('（')[0]+' ↗</a>'
function go(id){input.value='';side.classList.remove('show');if(location.hash==='#'+id)show();else location.hash=id}
function home(){art.innerHTML='<h1>千川视频复刻流程</h1><div class="muted">总控按需衔接创意策划、内容生产和成片验收。可单独使用任一入口。</div><section class="timeline"><div class="row"><span>复刻流程　/　07 个主题</span><span id="tag" class="tag"></span></div><div class="ticks"></div><div class="track">'+stages.map((s,i)=>'<button onclick="stage('+i+')"><small>0'+(i+1)+'</small>'+s[0]+'</button>').join('')+'</div><div id="panel"></div></section><div class="shortcut">'+link('t1')+link('r1')+link('r7')+link('v1')+link('v2')+'<a href="#m1">制作方法论 · 12 章 ↗</a><a href="项目执行表.html">打开项目执行表 ↗</a></div><h2>哪些环节需要你选择？</h2><div class="scroll"><table><tr><th>节点</th><th>卡片上看什么</th><th>何时出现</th></tr>'+[['内容方向','剧情梗概、视听风格、核心爆点和三个方向','尚未指定方向'],['分镜确认','核对选案、对白及素材缺口，确认不授权扣费','飞书选案后'],['图片生成','缺口、模型、清晰度、比例、张数、预计积分和上限','需要补图时'],['视频生成','模型、时长、清晰度、比例、数量、视频参考、预计积分和上限','每批生成前'],['成片预览','完整成片、字幕、配乐和已知差异','包装后、正式导出前']].map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</table></div><div class="notice">先在 Codex 确认本地商品目录和模型。默认图片 Seedream 4.5，视频 Seedance 2.0 Fast · 480P · 9:16，每段最多 15 秒，一次一条。飞书任务不上传参考视频。无报价就暂停。</div><p class="muted">手册与表单可离线使用。浏览和填表不会授权、提交任务或扣分。</p>';stage(0)}
function stage(i){let s=stages[i];document.querySelectorAll('.track button').forEach((b,j)=>b.classList.toggle('active',i===j));$('#tag').textContent=s[3];$('#panel').innerHTML='<h2>'+s[1]+'</h2><p>'+s[2]+'</p>'+s[4].map(link).join('')}
function show(){let id=location.hash.slice(1)||'home',p=get(id);input.value='';side.classList.remove('show');scrollTo(0,0);nav.innerHTML='<button data-id="home">流程总览</button>';let last=''
for(let a of pages){if(last!==a.group){last=a.group;nav.innerHTML+='<h4>'+last+'</h4>'}nav.innerHTML+='<button data-id="'+a.id+'"><b>'+a.id.slice(1).padStart(2,'0')+'</b>'+a.title.split('（')[0]+'</button>'}
nav.querySelectorAll('button').forEach(b=>{b.classList.toggle('on',b.dataset.id===id);b.onclick=()=>go(b.dataset.id)})
$('#crumb').textContent=p?p.group+'　/　'+p.id.slice(1).padStart(2,'0'):'lalaqianchuan2　/　流程总览'
if(!p)return home()
let i=pages.indexOf(p);art.innerHTML='<h1>'+p.title+'</h1>'+p.body+'<div class="row foot"><a href="#home">返回总览</a>'+(pages[i+1]?'下一节　'+link(pages[i+1].id):'')+'</div>'
}
for(let p of pages){let d=document.createElement('div');d.innerHTML=p.body;p.text=p.title+' '+d.textContent.replace(/\s+/g,' ')}
input.oninput=()=>{let q=input.value.trim();if(!q){let open=side.classList.contains('show');show();if(open)side.classList.add('show');return}
let found=pages.filter(p=>p.text.toLowerCase().includes(q.toLowerCase()));nav.innerHTML='<h4>匹配 '+found.length+' 节</h4>';if(!found.length)nav.innerHTML+='<p>换个关键词试试，如「定妆」。</p>'
for(let p of found){let b=document.createElement('button'),t=document.createElement('div'),pos=p.text.toLowerCase().indexOf(q.toLowerCase());b.className='entry';b.textContent=p.group+' · '+p.title;t.append(p.text.slice(Math.max(0,pos-16),pos));let m=document.createElement('mark');m.textContent=p.text.slice(pos,pos+q.length);t.append(m,p.text.slice(pos+q.length,pos+q.length+32)+'…');b.append(t);b.onclick=()=>{history.pushState(null,'','#'+p.id);show();let w=document.createTreeWalker(art,NodeFilter.SHOW_TEXT),n;while(n=w.nextNode()){let k=n.data.toLowerCase().indexOf(q.toLowerCase());if(k<0)continue;let r=document.createRange();r.setStart(n,k);r.setEnd(n,k+q.length);let h=document.createElement('mark');r.surroundContents(h);let d=h.closest('details');if(d)d.open=true;h.scrollIntoView({block:'center'});break}};nav.append(b)}side.scrollTop=0}
$('#menu').onclick=()=>side.classList.add('show');$('.close').onclick=()=>side.classList.remove('show')
onkeydown=e=>{if(e.key==='/'&&document.activeElement!==input){e.preventDefault();side.classList.add('show');input.focus()}if(e.key==='Escape'){show();input.blur()}}
onhashchange=show;show()
</script></html>'''.replace('DATAHERE',data)
outputs={out:manual,docs/'项目执行表.html':form}
if sys.argv[1:]==['--check']:
 for path,content in outputs.items():
  if not path.is_file() or path.read_text(encoding='utf8')!=content:
   raise SystemExit(f'{path.name} 缺失或已过期，请先运行 handbook.py 重建离线页面')
elif sys.argv[1:]:
 raise SystemExit('用法：handbook.py [--check]')
else:
 docs.mkdir(exist_ok=True)
 for path,content in outputs.items():
  path.write_text(content,encoding='utf8')
print(out,len(pages))
