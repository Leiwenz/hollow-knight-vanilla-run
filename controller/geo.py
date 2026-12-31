"""Normal guard fight and bench route through the Forgotten Crossroads."""
from play import read, status, resume, pause, control, sys
from pathing import travel

OUT='!Crossroads_47 r:5700:room,-:3966:entry,92 !Crossroads_03 x7.21 j11.88@12.4 lj:375,lc:98,l:262,lj:462,l:103,lj:453,l:115,lj:455,l:104,lj:360,l:1356:room,-:3733:entry,94 !Crossroads_21 l:2183:x<82.6,-:873:land,92'
BACK='!Crossroads_21 j92.2/580/161@7.4 x93.59 j91.06/580/258@11.7 j96.52@14.4 r:1607:room,-:3850:entry,81 !Crossroads_03 x7.28 -:1927:land,99 ~8.41 l:1653:room,-:3652:entry,90 !Crossroads_47 x29.45 u:122,1590'

class Guard:
    def __init__(self):
        self.prev=None
        self.hit=self.dash=self.spell=self.jump=self.wave=-5.
        self.t0=self.gone=self.dead=None
        self.last_x=None
        self.won=False
        self.n=0
        self.log=[]
    def __call__(self,s,t):
        if s['hp']<=2 or s['scene']!='Crossroads_21' or not 48<s['x']<91.5:return None
        if not s['control']:return ''
        enemies=[e for e in s['enemies'] if e['name']=='Zombie Guard']
        if not enemies:
            if self.gone is None:self.gone=t
            if t-self.gone>.31:
                self.won=self.n>0 and self.last_x is not None and abs(self.last_x-s['x'])<14
                return None
            return ''
        self.gone=None
        e=enemies[0]
        anim=e['anim']
        self.last_x=e['x']
        dx=s['x']-e['x']
        if dx<1.2:return None
        if anim!=self.prev:
            self.prev=anim
            self.t0=t
            if anim=='Stomp Jump':self.wave=t+.316
            if anim=='Stomp Land':self.wave=t
        age=t-self.t0
        def act(name):
            self.log.append(f"{t:.2f} {name} {anim} {dx:.1f} {s['hp']} {s['mp']}")
        def withdraw():
            if t-self.dash>.71 and s['x']<88.3:
                self.dash=t
                act('out')
                return 'rc'
            return 'r' if s['x']<90.2 else ''
        if t-self.dash<.093:return 'rc'
        if t-self.dash<.289:return ''
        if t-self.spell<.075:return 'lf'
        if t-self.spell<.40:return ''
        if t-self.hit<.094:return 'la'
        if t-self.hit<.19:return withdraw()
        if t-self.jump<.359:return 'j'
        if t-self.jump<.66:return ''
        if 0<=t-self.wave<.59 and t-self.jump>.91 and s['ground']:
            delay=max(.0,min(.395,dx/22-.269))
            if t-self.wave>=delay:
                self.jump=t
                act('jump')
                return 'j'
            return ''
        if 'Stomp' in anim and anim!='Stomp Antic':return ''
        if not s['ground']:return ''
        if s['mp']>=33 and s['face']<0 and dx>=7.5 and anim not in ('Anticipate','Stomp Antic'):
            self.spell=t; self.n+=1
            act('cast')
            return 'lf'
        if anim=='Attack2':
            if age<.34 and dx<5.8:return withdraw()
            return 'l' if age>.34 and dx>6 else ''
        if anim=='Anticipate' and age>.225:
            return withdraw() if dx<8.3 else ''
        if anim=='Stomp Antic' and age>.18:return ''
        if t-self.hit<.57:return ''
        if dx>5.15:return 'l'
        if t-self.dash<.59:return ''
        self.hit=t; self.n+=1
        act('nail')
        return 'la'

def duel(show=True):
    s=read()
    if s['scene']!='Crossroads_21' or not s['ground'] or s['hp']<3:raise RuntimeError(status(s))
    job=Guard()
    try:
        resume()
        s,why=control(job,22,scene='Crossroads_21',period=.018,breakhp=2,label='guard')
        if show:print(*job.log,sep='\n')
        return job,s
    finally:
        pause()
def circuit(count,limit):
    a=read()
    if not (1<=count<=6 and 0<limit<=2400):raise ValueError("bounds")
    for i in range(count):
        s=read()
        if (s['mode']!=0 or s['scene']!='Crossroads_47' or not s['bench']
                or abs(s['x']-29.34)>.7 or s['geo']>=limit or s['hp']!=5 or not s['claw']):break
        start=s['geo']
        print('depart',i+1,start,flush=True)
        s=travel(OUT,stop=False)
        if not (s['scene']=='Crossroads_21' and s['ground'] and 81<s['x']<83 and s['hp']>3):break
        job,s=duel(False)
        if not job.won or not job.last_x or not s['hp']>2:break
        x=max(52,min(job.last_x-8, s['x']-8))
        s=travel(f'!Crossroads_21 x{x:.2f} x89.02 '+BACK,stop=False)
        print('finish',i+1,s['geo'],s['geo']-start,flush=True)
        if not s['bench'] or s['geo']-start<20:break
    s=read()
    if not s['paused'] and not s['bench'] and not s['dead']:pause()
    print('net',s['geo']-a['geo'],status(s),flush=True)

if __name__=='__main__':
    if len(sys.argv)==3:circuit(int(sys.argv[1]),int(sys.argv[2]))
    else:duel()
