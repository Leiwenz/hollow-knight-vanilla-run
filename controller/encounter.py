from play import *
def fight(what,term,low=None,photo=None):
    a=read();scene=a['scene']
    if a['mode'] not in (0,1) or a['dead']:raise RuntimeError(status(a))
    if what=='aspid':
        from aspid import Aspid
        assert scene=='Crossroads_08'
        unit=Aspid()
    elif what=='fk':
        from fight.false_knight import FalseKnight, Tuning
        assert scene=='Crossroads_10'
        unit=FalseKnight(Tuning(focus_limit=1.96,nail_interval=.487,left=10.4,right=45.5))
    elif what=='hornet':
        from hornet import Hornet
        assert scene.startswith("Fungus1_04")
        unit=Hornet()
    elif what=='baldur':
        from baldur import Baldur
        assert scene in {"Crossroads_ShamanTemple","Crossroads_11_alt"}
        unit=Baldur()
    else:raise ValueError(what)
    prev=None;nextprint=0;lastmp=0;idle=0
    snapshots=set()
    def f(s,t):
        nonlocal prev,nextprint,lastmp,idle
        if s['enemies']:idle=t
        elif t-idle>3.5 and what in ('fk','baldur','hornet') and s['control'] and s['ground']:
            return None
        k=unit.step(s)
        if what=='aspid' and unit.seen and unit.quiet>1.8:return None
        phase=getattr(unit,'phase',getattr(unit,'action',''))
        why=getattr(unit,'reason','')
        if what=='fk' and phase=='open' and any(e['name']=='Head' for e in s['enemies']):phase='head'
        if what=='fk' and phase not in snapshots and phase in ('open','roll','rage','leap','duel','windup','head') and t>.25:
            snapshots.add(phase)
            from pilot.native import snap,window
            try:snap(window()).save(FRAME/(photo+'-'+phase+'.jpg'),quality=93)
            except Exception:pass
        if t>=nextprint or s['mp']>lastmp and s['mp']>=99:
            print(round(t,2),round(s['x'],1),round(s['y'],1),s['hp'],s['mp'],phase,why,k,[(e['name'],e['anim'],round(e['x'],1),round(e['y'],1)) for e in s['enemies'][:3]])
            nextprint=t+3.5
        prev=phase;lastmp=s['mp']
        return k
    try:
        if a['paused']:
            resume()
        control(f,term,scene=scene,breakhp=low if low is not None else 2,period=.029 if what=='fk' else .025,label=what)
    finally:pause(photo or what+'now')
if __name__=='__main__':fight(sys.argv[1],float(sys.argv[2]),int(sys.argv[3]),sys.argv[4])
