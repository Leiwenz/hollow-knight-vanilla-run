"""Run a single chain of controller jumps with the expected bounce locations."""
from play import *
from mushroom import Pogo

def traverse(caps,landing,name,lead=75,brake=55):
    a=read()
    if not a['ground'] or not a['scene'].startswith('Fungus2_'):raise RuntimeError(status(a))
    job=Pogo(a['x'],caps,landing,scene=a['scene'],lead_ms=lead,brake_ms=brake)
    try:
        s=resume()
        if s['hp']!=a['hp'] or not s['control'] or not s['ground']:
            s=run('-:380:move 35',None,False)
            if s['hp']!=a['hp'] or not s['control'] or not s['ground']:return
        result,why=control(job,3+len(caps)*1.9,scene=s['scene'],period=.025,
                           breakhp=s['hp']-1,label='pogo')
        print(why,job.reason,job.index,job.events)
    finally:
        try:run('',name,False)
        finally:pause()

if __name__=='__main__':
    traverse(json.loads(sys.argv[1]),json.loads(sys.argv[2]),sys.argv[3],
             int(sys.argv[4]),int(sys.argv[5]))
