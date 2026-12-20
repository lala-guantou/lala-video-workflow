"""飞书私聊进度卡。每次决定绑定当前消息、所有者和唯一的待选版本。"""
import json,re,time,hashlib
from pathlib import Path
import v1
from pipeline import cli,encode
STEPS=('拆解','创意','分镜','制作','审片','入库')
PHASES={'price':4,'canvas':4,'intake':1,'choice':2,'script':3,'plan':3,'make':4,'quote':4,'approved':4,'spent':4,'repair':4,'review':5,'preview':5,'export':6,'final':6,'done':6}
ACTIONS={'price':{'重新查价':'重新查价'},'canvas':{'重新检查':'重新检查'} ,'choice':{'A':'选 A','B':'选 B','C':'选 C'},'plan':{'确认分镜':'确认分镜'},'quote':{'同意本批':'同意生成 1 条'},'preview':{'确认并导出':'确认并导出','修改后再看':'修改后再看'}}
NAMES={'choice':'选一个创意方向','plan':'看看分镜','quote':'确认这次生成','preview':'请看成片','done':'已入库'}
NEXT={'price':'查价不会提交生成。','canvas':'只检查原工程，不会提交生成。','choice':'选好后，我会按这个方向写分镜。','plan':'确认后我会准备素材，生成视频前会单独问你。','quote':'只提交本次，不自动重试。','preview':'确认后会导出、复检并存进成片库，不会自动发布。'}
def setup(d):
    d.execute('CREATE TABLE IF NOT EXISTS progress_cards(job TEXT PRIMARY KEY,seq INTEGER UNIQUE,message TEXT UNIQUE,shown INTEGER)')
def plain(s):return dict(tag='plain_text',content=s)
def render(t,text,active=True,closed=False):
    x=json.loads(t['payload']);phase=t['phase'];seq=t['offer']
    step=PHASES.get(phase)
    waiting=t['state']=='waiting' and phase in ACTIONS and not closed
    label=NAMES.get(phase,v1.LABEL[phase])
    if t['state']=='blocked':label='需要核对'
    title=x.get('title') or '新参考片'
    color='green' if phase=='done' else 'orange' if t['state']=='blocked' else 'blue'
    header=(f'{step}/6  ·  ' if step else '')+label
    items=[]
    if step:
        bar='  '.join(('✓' if n<step or phase=='done' else '●' if n==step else '○')+name for n,name in enumerate(STEPS,1))
        items.append(dict(tag='div',text=plain(bar)))
    items.append(dict(tag='div',text=plain('《'+title+'》')))
    body=text.partition('\n')[2] if text.startswith('《') else text
    body=body.removeprefix('【生成确认】').strip()
    if waiting and active:body=re.sub(r'\n回复「'+str(seq)+r'[^\n]*$','',body)
    urls=re.findall(r'https://my\.feishu\.cn/base/[a-zA-Z0-9?=&_-]+',body)
    for u in urls:body=body.replace(u,'')
    if waiting and not active:
        items.append(dict(tag='note',elements=[plain('点击功能尚未连接，请先用下方文字回复。')]))
    if body.strip():items.extend([dict(tag='hr'),dict(tag='div',text=plain(body.strip()))])
    if urls:
        items.append(dict(tag='action',actions=[dict(tag='button',type='default',text=plain('查看成片' if phase in ('preview','done') else '查看制作记录'),url=urls[0])]))
    if waiting:
        items.append(dict(tag='note',elements=[plain(NEXT[phase])]))
        if active:
            choices={'暂停':'暂停',**ACTIONS[phase]} if phase=='quote' else dict(ACTIONS[phase],暂停='暂停')
            if phase=='quote' and x.get('quote',{}).get('kind')!='视频':choices['同意本批']='确认本次'+x.get('quote',{}).get('kind','生成')
            items.append(dict(tag='action',actions=[dict(tag='button',text=plain(name),type='primary' if i==0 else 'default',value=dict(flow='lala',seq=seq,op=op)) for i,(op,name) in enumerate(choices.items())]))
    return dict(config=dict(wide_screen_mode=True,enable_forward=False,update_multi=True),header=dict(template=color,title=plain(header)),elements=items)
def ready():
    f=Path('运行/card-ready')
    return f.exists() and 0<=time.time()-f.stat().st_mtime<30
def publish(d,chat,key,body):
    seq=int(key[4:])
    t=d.execute('select v.* from v1_tasks v join jobs j on j.id=v.job where v.offer=? and j.chat=?',(seq,chat)).fetchone()
    if not t:return
    prev=d.execute('select * from progress_cards where job=?',(t['job'],)).fetchone()
    live=ready()
    if prev and prev['seq']==seq and prev['shown']==int(live):return
    card=render(t,body,live)
    # 工作中的节点更新原卡。需要做决定时单独提醒，旧卡不再显示操作按钮。
    new=not prev or (t['state'] in ('waiting','blocked','done') and prev['seq']!=seq)
    if prev:
        update=render(t,'请看下方最新进度。',False,True) if new else card
        cli('api','PATCH','/open-apis/im/v1/messages/'+prev['message'],'--as','bot','--data',encode(dict(content=encode(update))))
        mid=prev['message']
    if new:
        result=cli('im','+messages-send','--as','bot','--chat-id',chat,'--msg-type','interactive','--content',encode(card),'--idempotency-key','progress-'+hashlib.sha256(key.encode()).hexdigest()[:28])
        mid=result['message_id']
    with d:
        d.execute('insert into progress_cards values(?,?,?,?) on conflict(job) do update set seq=excluded.seq,message=excluded.message,shown=excluded.shown',(t['job'],seq,mid,int(live)))
def refresh(d,chat):
    for r in d.execute("""select o.key,o.body from review_outbox o join v1_tasks t on o.key='new-'||t.offer
      left join progress_cards c on t.job=c.job where o.sent=1 and o.chat=? and t.state='waiting'
      and (c.job is null or c.seq!=t.offer or c.shown!=?)""",(chat,int(ready()))).fetchall():
        publish(d,chat,r['key'],r['body'])
def accept(d,c,e):
    if (e.get('type'),e.get('action_tag'),e.get('operator_id'),e.get('chat_id'),e.get('host'))!=('card.action.trigger','button',c['owner_open_id'],c['chat'],'im_message'):return False
    try:
        data=json.loads(e['action_value']);stamp=int(e['timestamp'])
    except (ValueError,KeyError,TypeError):return False
    if not isinstance(data,dict) or data.get('flow')!='lala' or type(data.get('seq'))!=int or not e.get('event_id'):return False
    seq=data['seq'];op=data.get('op');mid='click-'+e['event_id']
    with d:
        d.execute('begin immediate')
        r=d.execute("""select v.phase,o.sent from v1_tasks v join progress_cards c on c.job=v.job and v.offer=c.seq
          join v1_offers o on o.seq=v.offer join jobs j on j.id=v.job where c.seq=? and c.message=? and v.state='waiting' and j.chat=?""",(seq,e.get('message_id'),c['chat'])).fetchone()
        if not r or not r['sent'] or stamp<=r['sent'] or r['phase'] not in ACTIONS or op not in [*ACTIONS[r['phase']],'暂停']:return False
        if d.execute('select 1 from seen where msg=?',(mid,)).fetchone():return False
        return v1.reply(d,mid,c['chat'],str(seq)+op,stamp)
