"""Fight a nearby enemy on an observed stretch of level ground in Greenpath."""
from play import *
from moss_guard import MossKnight

def fight(left,right,seconds,health,name):
    a=read()
    if not a['scene'].startswith('Fungus1_') or a['scene'].startswith('Fungus1_20') or not left<=a['x']<=right:
        raise ValueError(status(a))
    unit=MossKnight(bounds=(left,right))
    last=0
    def choose(s,t):
        nonlocal last
        if s['scene']!=a['scene'] or s['x']<left-.35 or s['x']>right+.35:return None
        if s['y']<a['y']-2.0:return None
        key=unit.step(s)
        if unit.active:last=t
        if t-last>1.1:return None
        return key
    try:
        resume()
        control(choose,seconds,scene=a['scene'],breakhp=health,period=.025,label='moss')
    finally:pause(name)
if __name__=='__main__':fight(float(sys.argv[1]),float(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]),sys.argv[5])
