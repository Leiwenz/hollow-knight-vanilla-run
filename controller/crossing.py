"""Traverse two vertical hazards, then wait for the side worm to retract."""
from worms import leap
from play import *

def cross():
    s=resume()
    if s['scene']!='Crossroads_42' or abs(s['x']-73.3)>.45:raise RuntimeError(status(s))
    try:
        if not (leap(75.5,78.35,365) and leap(81.6,84.25,390)):return
        until=time.monotonic()+4.4
        while time.monotonic()<until:
            a=read()
            if a["scene"]!=s['scene'] or a["hp"]<s['hp'] or a['paused'] or not a['control']:return
            if any(e['name']=='Worm (7)' and e['anim']=='Retract' and e['w']>7 for e in a['enemies']):
                run('r:1030:x>90.39 rj:945:x>95.92 -:700:land 160',guard=True)
                return
            time.sleep(.011)
    finally:pause('nrWormStop')

if __name__=='__main__':cross()
