from ctl import *
def leap(worm,dest,hold):
    s=read()
    assert s['scene'] in ('Crossroads_13','Crossroads_42') and s['game']=='PLAYING' and s['ground'] and s['control'] and s['hp']>=2
    assert min(s['x'],dest)<worm<max(s['x'],dest) and abs(dest-s['x'])<8.25
    direction=1 if dest>s['x'] else -1
    key='r' if direction==1 else 'l'
    hp=s['hp'];beg=time.monotonic();late=False
    while time.monotonic()-beg<4:
        s=read()
        if s['hp']!=hp or not s['control']:raise RuntimeError('interrupted')
        e=next((e for e in s['enemies'] if 'worm' in e['name'].lower() and abs(e['x']-worm)<1.3),None)
        if e and e['anim']=='Retract':
            late=True
            if e['h']<6 or e['y']<s['y']-1:break
        if not e and late:break
        time.sleep(.012)
    else:raise RuntimeError('late retraction not observed')
    cond=':x>' if direction==1 else ':x<'
    s=run(key+'j:'+str(hold)+' '+key+':735'+cond+str(round(dest-.29*direction,2))+' -:1000:land 92',guard=True)
    return s['hp']==hp and abs(s['x']-dest)<.62 and s['ground']
if __name__=='__main__':
    for arg in sys.argv[1:]:
        a,b,c=arg.split('/')
        if not leap(float(a),float(b),int(c)):break
    run('','wormlast')
