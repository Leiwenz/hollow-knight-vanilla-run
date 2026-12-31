from ctl import *
def leap(worm,dest,hold):
    s=read()
    assert s['scene'] in ('Crossroads_13','Crossroads_42') and s['game']=='PLAYING' and s['ground'] and s['control'] and s['hp']>=2
    assert s['x']<worm<dest and dest-s['x']<8.2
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
    if not late:raise RuntimeError('not observed')
    s=run('rj:'+str(hold)+' r:735:x>'+str(round(dest-.29,2))+' -:1000:land 92')
    return s['hp']==hp and abs(s['x']-dest)<.62 and s['ground']
if __name__=='__main__':
    for arg in sys.argv[1:]:
        a,b,c=arg.split('/')
        if not leap(float(a),float(b),int(c)):break
    run('','wormlast')
