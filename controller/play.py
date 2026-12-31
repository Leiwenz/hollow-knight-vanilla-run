"""Finite gamepad decisions on live observations. No direct game actions."""
from ctl import *
from field import Field,FieldConfig
from collections import deque
def buttons(s,keys,ms=178):
    if s["scene"].startswith('Fungus1_20') and any(k in 'abfc' for k in keys):
        raise ValueError('protected path, no striking')
    return send((keys or '-')+':'+str(ms))
def resume():
    s=read()
    if s['paused']:
        if s['ui']!='ContinueButton':raise ValueError(status(s))
        s=run("p:70 91",None,False)
        if s['paused'] or s['game']!='PLAYING':
            s=run("130",None,False)
        if s['paused'] or s['game']!='PLAYING':raise RuntimeError(status(s))
    return s
def pause(name=None):
    s=read()
    if not s['paused'] and s['game']=='PLAYING' and not s['dead'] and not s['bench']:
        s=run("p:85 285",name,False)
        if not s["paused"] and s["game"]=="PLAYING" and not s["bench"] and not s["dead"]:
            s=run("p:85 330",name,False)
        if not s["paused"] and s["game"]=="PLAYING" and not s["bench"] and not s["dead"]:
            s=run("p:88 320",name,False)
    elif name:s=run('',name,False)
    print(status(s));return s
def control(decide,timeout=8,*,scene=None,breakhp=2,period=.025,label="local",detail=False):
    init=read()
    if init['status']=='playing': raise RuntimeError('busy')
    if not scene:scene=init['scene']
    last=-1;start=time.perf_counter(); frame=-1;key=None;why='timeout';ticks=0;oldhp=init['hp'];press=0
    mark=str(time.time_ns());raw=LOG/('loop-'+mark+'.jsonl')
    with raw.open('w',encoding='utf8') as f:
        try:
            while True:
                t=time.perf_counter()-start
                if t>timeout:break
                s=read(.65)
                if s['v']==frame or t-last<period-.004:time.sleep(.001);continue
                frame=s["v"];last=t
                if (LIVE/'stop-loop').exists():
                    (LIVE/'stop-loop').unlink(missing_ok=True)
                    why='release requested';break
                if s['scene']!=scene or s['game']!='PLAYING' or s['dead'] or s['paused'] or not s['attached']:
                    why='scene or menu';break
                if s['hp']!=oldhp:print("HP",s['hp'],"at",round(t,2),s['x'],s['y']);oldhp=s['hp']
                if s['hp']<=breakhp and s['hp']<init['hp']:why='low hp';break
                k=decide(s,t)
                if k is None:why='done';break
                if k!=key or t-press>.073:
                    if CMD.exists():time.sleep(.002);continue
                    rid=buttons(s,k)
                    key=k;press=t
                ticks+=1
                if detail and (ticks<=3 or ticks%6==0):print(round(t,2), s['x'],s['y'],s['vx'],s['vy'], k,[(e['name'], round(e['x'],2),e['anim']) for e in s['enemies'][:2]])
                f.write(json.dumps(dict(state=s,intent=key,id=rid),ensure_ascii=False,separators=(',',':'))+'\n')
                time.sleep(.003)
        finally:
            for _ in range(60):
                if not CMD.exists():break
                time.sleep(.002)
            if not CMD.exists():send('-:26')
            time.sleep(.082)
    s=read()
    log('actions.jsonl',dict(id=mark,initial=tiny(init),seq="loop",label=label,ticks=ticks,why=why,final=tiny(s),frame=None))
    print(label,why,ticks,'=>',status(s))
    return s,why
class Travel:
    def __init__(self,x,assist=True,limit=.25,jump=0,delay=0,dirn=0):
        self.target=x;self.field=Field(FieldConfig(reach=2.5,vertical_reach=2.48,retreat_ticks=1,lookahead=.047))
        self.assist=assist;self.limit=limit;self.jump=jump;self.delay=delay;self.air=False;self.isjump=jump>0; self.dirn=dirn
        self.rest=0;self.was=0;self.prev=None;self.since=0;self.last='';self.jtime=None
    def __call__(self,s,t):
        if not s['control']:return ''
        if self.jtime is None:self.jtime=t
        t-=self.jtime
        dx=self.target-s['x']
        if not s['ground']:self.air=True
        goal=abs(dx)<self.limit
        if not self.isjump and goal:
            if s['ground'] and abs(s['vx'])<1.0:return None
        if self.isjump and self.air and s['ground'] and t>.09:return None
        if self.isjump and not self.air and t>.23:return None
        go='r' if dx>0 else 'l'
        k=go if (not goal and t>=self.delay) else ''
        if self.isjump and t<self.jump:k+='j'
        if self.assist:
            s['protect_zote']=s['scene'].startswith('Fungus1_20')
            k=self.field.step(s,k)
        return k
def execute(plan,name=None,auto=True,detail=False):
    s=read()
    if s['mode'] not in (0,1) or s['game'] not in ('PAUSED','PLAYING') or s['dead']:raise RuntimeError(status(s))
    if s['paused']:s=resume()
    try:
        for word in plan.split():
            if word.startswith(('X','J','W','H')):
                p=[float(v) for v in word[1:].split('/')]
                jump=word[0] in 'JH'
                held=((p[1] if len(p)>1 else 600)/1000) if jump else 0
                delay=p[2]/1000 if len(p)>2 else 0
                target=p[0];distance=abs(target-s['x'])
                limit=(p[1]/1000 if len(p)>1 else distance/8.3 + 1.4) if not jump else 1.85
                job=Travel(target,word[0] in 'XJ',.20,held,delay)
                s,why=control(job,min(limit,14),detail=detail,label=word)
                if why!='done' or (jump and abs(target-s['x'])>1.15) or (not jump and abs(target-s['x'])>.45):break
            elif word=='show':print(status(s))
            else:
                cmd=word.replace(',',' ')
                if s['scene'].startswith('Fungus1_20') and any(k in 'abfc' for z in cmd.split() for k in z.split(':')[0]):raise ValueError('protected')
                s=run(cmd,None,False)
            if s['paused'] or s['dead'] or s['game']!='PLAYING':break
    finally:
        try:
            if auto:pause(name)
            elif name:run('',name)
            else:print(status(read()))
        except Exception as err:print(err)
if __name__=='__main__':
    name=sys.argv[1]
    execute(' '.join(sys.argv[2:]),None if name=='-' else name,not bool(os.environ.get('FREE')),bool(os.environ.get('VERBOSE')))
