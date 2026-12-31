"""Local controller client. Reads fresh state, sends bounded gamepad strings, verifies acknowledgements."""
import os,sys,re,json,time,datetime as dt,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LIVE=Path(os.environ['LOCALAPPDATA'])/'HKRunDesk'/'live'
FRAME=ROOT/'frames'
LOG=ROOT/'records'
STATE=LIVE/'state.json'; CMD=LIVE/'control.txt'
end=dt.datetime.fromisoformat('2027-01-01T07:58:00+08:00').timestamp()
def now(): return dt.datetime.now().astimezone().isoformat(timespec='milliseconds')
def read(limit=.5):
    until=time.perf_counter()+limit
    while True:
        try:
            x=json.loads(STATE.read_bytes())
            age=time.time()-dt.datetime.fromisoformat(x["t"]).timestamp()
            if -1<age<2.:return x
        except (ValueError,FileNotFoundError,PermissionError):pass
        if time.perf_counter()>=until:raise TimeoutError('No fresh gamepad telemetry')
        time.sleep(.002)
def tiny(x):
    return {k:x.get(k) for k in ('t','scene','game','ui','paused','control','x','y','vx','vy','ground','face','hp','mp','geo','mode','stage','keys','id','status')}
def log(fn,content):
    with (LOG/fn).open('a',encoding='utf8') as f: f.write(json.dumps(content,ensure_ascii=False,separators=(',',':'))+'\n')
def check_shell(a,seq):
    # Manually check the broken mask in the current frame before opting in.
    if (seq.split()[:2]!=['a:95','-:259'] or seq not in ('a:95 -:259','a:95 -:259 photo')
            or a['scene']!='Fungus1_20_v02' or not a['claw'] or not a['dash']
            or a['game']!='PLAYING' or a['paused'] or not a['ground']
            or not a['control'] or a['mode']!=0 or a['dead'] or a['face']!=1
            or not 44.15<a['x']<45.56 or not 13.26<a['y']<13.6
            or any(e['name']!='Buzzer' for e in a['enemies'])):
        raise ValueError('not at the inspected shell')
def check_path(scene,seq):
    if not scene.startswith('Fungus1_20'):return
    for word in seq.split():
        if word in {'photo','terrain','room'}:continue
        if any(k in word.split(':',1)[0] for k in 'abxfn'):
            raise ValueError('no strikes or spells in the protected room')
def send(script,wait=True):
    if time.time()>=end: raise TimeoutError('closed')
    if not script.strip() or len(script.split())>250:raise ValueError(script)
    if not re.fullmatch(r'[a-z: \-<>0-9.]+',script):raise ValueError('format')
    uid=str(time.time_ns())
    pending=LIVE/'cmd.part'
    if CMD.exists():raise RuntimeError('busy')
    pending.write_text(uid+'|'+script,encoding='ascii')
    pending.rename(CMD)
    return uid
def status(s):
    v=s['scene']+' '+str(s['game'])+(' '+s['ui'] if s.get('ui') else '')
    if s['mode'] or s['x'] or s['y'] or s['control']:
        v+=f" pos=({s['x']},{s['y']}) v=({s['vx']},{s['vy']}) "+('G' if s['ground'] else 'air')+('>' if s['face']==1 else '<')+f" hp={s['hp']}/{s['maxHp']} mp={s['mp']} geo={s['geo']} steel={s['mode']}"
        v+=' '+('ctrl' if s['control'] else 'lock')+(' bench' if s['bench'] else '')
    if s['stage']:v+=' '+s['stage']
    if s['enemies']: v+=' | '+' '.join(f"{e['name']}/{e['anim']}({e['x']:.1f},{e['y']:.1f})" for e in s['enemies'][:8])
    return v
def run(script='',name=None,verbose=True,trace=False,guard=False,*,shell=False):
    a=read()
    if a['attached']!=True:raise RuntimeError('unavailable')
    if not script and not name:
        if verbose:print(status(a))
        return a
    if name and not re.fullmatch(r'[a-zA-Z0-9_-]+',name):raise ValueError(name)
    if a['status']=='playing':raise RuntimeError('Command in progress')
    words=script.split()
    seq=' '.join([word if ':' in word or word in {'terrain','room','photo'} else (f'-:{word}' if word.isdigit() else f'{word}:90') for word in words])
    if name:seq=(seq+' photo').strip()
    if shell:check_shell(a,seq)
    else:check_path(a['scene'],seq)
    duration=sum(int(w.split(':')[1]) for w in seq.split() if ':' in w)*.001
    uid=send(seq)
    interrupted=False
    path=LOG/(uid+'.jsonl')
    t0=time.perf_counter()
    latest=-1
    prev=None
    with path.open('w',encoding='utf8') as f:
        while True:
            if time.perf_counter()-t0>duration+5:raise TimeoutError(f'ack timeout {uid}')
            s=read(1.8)
            if s['id']==uid and s['v']!=latest:
                latest=s['v']
                if trace and s['stage']!=prev:print(status(s))
                prev=s['stage']
                f.write(json.dumps(s,ensure_ascii=False,separators=(',',':'))+'\n')
                if s['status']=='done':break
                if s['status']=='error': raise ValueError(seq)
                if guard and (s['hp']<a['hp'] or s['blue']<a['blue'] or s['dead'] or s['paused']):
                    cancel=send('-:119')
                    interrupted=True
                    break
            time.sleep(.008)
    if interrupted:
        log('actions.jsonl',dict(id=uid,initial=tiny(a),seq=seq,final=tiny(s),frame=None,interrupted=True))
        a=s
        with (LOG/(cancel+'.jsonl')).open('w',encoding='utf8') as f:
            while True:
                if time.perf_counter()-t0>duration+5:raise TimeoutError('no release confirmation')
                s=read()
                if s['id']==cancel and s['v']!=latest:
                    latest=s['v']
                    f.write(json.dumps(s,ensure_ascii=False,separators=(',',':'))+'\n')
                    if s['status']=='done':break
                time.sleep(.006)
        log('actions.jsonl',dict(id=cancel,initial=tiny(a),seq='-:119',final=tiny(s),frame=None))
        if name:s=run('',name,False)
        s['interrupted']=True
        if verbose:print('released',status(s))
        return s
    if name:
        while True:
            try:
                if (LIVE/'screen.txt').read_text(encoding='utf-8-sig').strip()==uid:break
            except (FileNotFoundError,PermissionError):pass
            if time.perf_counter()-t0>duration+7: raise TimeoutError('capture')
            time.sleep(.018)
        shutil.copyfile(LIVE/'screen.jpg', FRAME/(name+'.jpg'))
    log('actions.jsonl',dict(id=uid,initial=tiny(a),seq=seq,final=tiny(s),frame=name))
    if verbose:print(status(s))
    return s
if __name__=='__main__':
    args=sys.argv[1:]
    if not args:print(status(read()))
    elif args[0]=='full':print(json.dumps(read(),ensure_ascii=False))
    else: run(' '.join(args[1:]),None if args[0]=='-' else args[0],trace='TRACE' in os.environ)
