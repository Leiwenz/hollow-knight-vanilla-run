"""Closed-loop walk and jump attempts using only virtual controller inputs."""
from play import *
import math

def walk(x,dest,jump=False,held=580,delay=0):
    delta=dest-x
    sign=1 if delta>0 else -1
    axis='r' if sign==1 else 'l'
    cond=(':x>' if sign==1 else ':x<')+str(round(dest-.186*sign,3))
    tt=max(35,round(abs(delta)*1000/8.3))
    if not jump:
        return (axis+':'+str(min(14900,tt+380))+cond+' 65') if abs(delta)>.19 else '50'
    parts=[]
    if delay:parts.append('j:'+str(delay))
    hold=max(15,held-delay)
    if hold<tt-20:
        parts += [axis+'j:'+str(hold),axis+':'+str(min(1250,tt-hold+135))+cond]
    else:
        parts.append(axis+'j:'+str(min(hold+120,tt+165))+cond)
        if hold-tt>5:parts.append('j:'+str(max(15,hold-tt+10)))
    return ' '.join(parts+['-:1050:land','75'])

def travel(plan,name=None,stop=True,debug=False):
    init=read()
    if init['mode'] not in (0,1) or init['game'] not in ('PLAYING','PAUSED') or init['dead']:raise RuntimeError(status(init))
    s=resume()
    try:
        for word in plan.split():
            if s.get('interrupted') or s['paused'] or s['dead'] or s['game']!='PLAYING' or s['hp']<init['hp']:
                print('STOP',word,status(s));break
            m=re.fullmatch(r'([xj])(-?[0-9.]+)(?:/(\d+))?(?:/(\d+))?(?:@(-?[.0-9]+))?',word)
            if m:
                if not s['control'] or not s['ground']:
                    s=run('-:1350:move 38',None,False,guard=True)
                    if not s['control'] or not s['ground'] or s.get('interrupted') or s['hp']<init['hp']:
                        print('not ready',word);break
                target=float(m[2])
                jump=m[1]=='j'
                seq=walk(s['x'],target,jump,int(m[3] or 580),int(m[4] or 0))
                a=s
                s=run(seq,None,False,guard=True)
                if s.get('interrupted') or s['scene']!=a['scene'] or abs(target-s['x'])>(.66 if jump else .51) or (m[5] and abs(s['y']-float(m[5]))>.54):
                    print('check',word,round(s['x'],2),round(s['y'],2));break
                if debug:print(word,s['x'],s['y'])
            elif word.startswith('!'):
                if s['scene']!=word[1:]:print('unexpected room');break
            elif word.startswith('~'):
                if abs(s['y']-float(word[1:]))>.54:print('unexpected height');break
            elif word.startswith('fight/'):
                if s['scene'].startswith('Fungus1_20'):raise ValueError('protected')
                from stand import Stand
                d=float(word[6:])
                s,why=control(Stand(d),d+.15,breakhp=init['hp']-1,label='stand')
            else:
                cmd=word.replace(',',' ')
                if s['scene'].startswith('Fungus1_20') and any(k in 'abfc' for z in cmd.split() for k in z.split(':')[0]):raise ValueError('protected')
                if any('p' in z.split(':')[0] for z in cmd.split()):raise ValueError('separate pause')
                s=run(cmd,None,False,guard=True)
        if s.get('interrupted') or s['hp']<init['hp']:
            stop=True
            print('damage or interruption; controls released')
            if s['game']=='PLAYING' and not s['control'] and not s['paused'] and not s['dead']:s=run('-:2350:move 48',None,False)
    finally:
        last=read()
        if (not last['bench'] and last['game']=='PLAYING' and not last['dead']
                and (last['hp']<init['hp'] or last['hp']<=2 or any(
                    e.get('kind') in ('enemy','projectile') and 'Pigeon' not in e['name']
                    and abs(e['y']-last['y']) < 8 and abs(e['x']-last['x']) < 14
                    for e in last['enemies']))):
            stop=True
        if stop and name and os.getenv('PEEK') and last['game']=='PLAYING' and not last['dead']:
            try:run('',name,False)
            finally:s=pause()
        elif stop:s=pause(name)
        elif name:s=run('',name)
        else:print(status(read()))
    return s
if __name__=='__main__':
    travel(' '.join(sys.argv[2:]),None if sys.argv[1]=='-' else sys.argv[1],not bool(os.getenv('FREE')),bool(os.getenv('VERBOSE')))
