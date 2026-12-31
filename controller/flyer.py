"""Dodge and downward nail on horizontal dives, upslash on vertical ones."""
from play import read, resume, pause, control, run, sys

class Intercept:
    def __init__(self):
        self.wind = self.struck = None
        self.strategy = None
    def __call__(self,s,t):
        if not s['control']:return ''
        if self.struck is not None and t-self.struck<.72:
            if t-self.struck<.089:return 'da' if self.strategy=='jump' else 'ua'
            return ''
        enemies = [e for e in s['enemies'] if e['name'].startswith('Mantis Flyer') and e['anim'] not in ('Death','Dead')]
        if not enemies:return None
        e=min(enemies,key=lambda v:(s['x']-v['x'])**2+(s['y']-v['y'])**2)
        dx=abs(e['x']-s['x'])
        dy=e['y']-s['y']
        if e['anim']=='Attack Antic':
            if self.wind is None:self.wind=t
        elif e['anim']!='Attack' or (self.wind is not None and t-self.wind>1.1):
            self.wind=None
            self.strategy=None
            return ''
        if self.wind is None:return ''
        elapsed=t-self.wind
        if elapsed<.342:return ''
        if self.strategy is None:
            self.strategy='jump' if dx>2.7 and dy<dx*.98 else 'up'
            print(round(t,3),self.strategy,round(dx,2),round(dy,2))
        if self.strategy=='jump':
            if elapsed<.565:return 'j'
            if elapsed<.616:return 'd'
            self.struck=t
            return 'da'
        if elapsed<.544:return ''
        self.struck=t
        return 'ua'

if __name__=='__main__':
    s=read()
    if not s['scene'].startswith('Fungus2_') or not s['ground']:raise RuntimeError('not here')
    resume()
    try:control(Intercept(),float(sys.argv[1]),breakhp=s['hp']-1,period=.018,label='flyer')
    finally:pause()
