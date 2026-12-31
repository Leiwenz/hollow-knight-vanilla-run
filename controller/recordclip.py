"""Silent, fixed-size capture of the Hollow Knight game window. No desktop or microphone."""
from pilot.native import window,snap
from ctl import ROOT,read,end,now
import re,sys,time,subprocess,hashlib,json

def record(name,seconds,fps=20):
    if not re.fullmatch('[a-z0-9-]{1,52}',name) or not (1<=seconds<=200):raise ValueError('range')
    if time.time()+seconds+15>=end:raise RuntimeError('too late')
    target=ROOT/'clips'
    target.mkdir(exist_ok=True)
    outfile=target/(name+'.mp4')
    if outfile.exists():raise ValueError('choose a new name')
    h=window()
    proc=subprocess.Popen(['ffmpeg','-nostdin','-loglevel','error','-n','-f','rawvideo','-pix_fmt','rgb24',
        '-s:v','960x540','-r',str(fps),'-i','pipe:0','-an','-map_metadata','-1','-threads','2',
        '-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(outfile)],
        stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    t0=time.monotonic(); stamp=now();scenes=set(); samples=0;frames=0;maxlag=0
    try:
        while frames<seconds*fps:
            t=time.monotonic()-t0
            if t<frames/fps:time.sleep(frames/fps-t)
            if time.time()>=end or h!=window():raise RuntimeError('capture ended')
            s=read()
            if s['scene']=='Menu_Title' or not s['attached']:break
            scenes.add(s['scene'])
            im=snap(h)
            if im.size!=(960,540):raise ValueError('game resized')
            rgb=im.tobytes()
            lag=max(0,int((time.monotonic()-t0)*fps)-frames)
            if lag>=fps:raise RuntimeError('capture stalled')
            maxlag=max(lag,maxlag);samples+=1
            for k in range(min(lag+1,seconds*fps-frames)):
                proc.stdin.write(rgb);frames+=1
    finally:
        proc.stdin.close()
        proc.wait(timeout=12)
    if proc.returncode or not frames:raise RuntimeError('encode failed')
    record=dict(name=outfile.name,start=stamp,seconds=frames/fps,frames=frames,captures=samples,
        max_repeats=maxlag,scenes=sorted(scenes),bytes=outfile.stat().st_size,
        sha256=hashlib.sha256(outfile.read_bytes()).hexdigest())
    outfile.with_suffix('.json').write_text(json.dumps(record,indent=2),encoding='utf8')
    print(json.dumps(record))
if __name__=='__main__':record(sys.argv[1],int(sys.argv[2]))
