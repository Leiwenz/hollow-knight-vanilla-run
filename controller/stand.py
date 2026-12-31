from play import *
class Stand:
    def __init__(self,duration=5):
        self.last=-2;self.held='';self.clear=0;self.end=duration;self.recent=None
        self.windup=None
    def __call__(self,s,t):
        if t>=self.end:return None
        if not s['control']:return ''
        if t<self.last+.059:return self.held
        targets=[e for e in s['enemies'] if e['kind']=='enemy' and not any(w in e['anim'].casefold() for w in ('death','dead'))]
        if not targets:
            self.clear+=1
            if self.clear>13:return None
            return ''
        self.clear=0
        e=min(targets,key=lambda e:(e['x']-s['x'])**2+(e['y']-s['y'])**2)
        dx=e['x']-s['x']+max(-.75,min(.75,e['vx']*.069))
        dy=e['y']-s['y']+max(-.75,min(.75,e['vy']*.069))
        mantis=e['name'].startswith('Mantis Flyer')
        if mantis and e['anim']=='Attack Antic':
            if self.windup is None:self.windup=t
        else:self.windup=None
        aim='r' if dx>0 else 'l'
        ax=abs(dx)
        if t<self.last+.449:
            return ''
        attack=''
        if (mantis and ax<4.1 and abs(dy)<3.52 and
                (e['anim']=='Attack' or (self.windup is not None and t-self.windup>.516))):
            if dy>ax*.85:attack='ua'
            else:attack='a' if s['face']==(1 if dx>0 else -1) else aim+'a'
        elif dy>=.85 and ax<1.82 and dy<3.05 and (dy>ax*.65):attack='ua'
        elif ax<3.26 and -.99<=dy<=1.15:attack='a' if s['face']==(1 if dx>0 else -1) else aim+'a'
        elif ax<2.7 and -1.43<=dy<=1.65:attack='a' if s['face']==(1 if dx>0 else -1) else aim+'a'
        if attack:
            self.last=t;self.held=attack
            print('hit?',round(t,2),e['name'],round(dx,2),round(dy,2),attack)
            return attack
        if ax>2.2 and ax<6.5 and s['face']!=(1 if dx>0 else -1):return aim
        return ''
if __name__=='__main__':
    dur=float(sys.argv[1]) if len(sys.argv)>1 else 4
    resume()
    try:control(Stand(dur),dur+.15,breakhp=1,label='stand',detail='VERBOSE' in os.environ)
    finally:pause('stand')
