"""Assemble chaptered silent highlights from previously recorded source clips."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

PLAN=Path(__file__).resolve().parents[1]/'records'/'highlights.json'


def render(folder,output):
    plan=json.loads(PLAN.read_text('utf8'))
    args=['ffmpeg','-v','error','-nostdin','-n']
    filters=[]
    chapters=[';FFMETADATA1','title=空洞骑士一代 · 第四槽实战选段']
    cursor=0
    for i,item in enumerate(plan):
        if not re.fullmatch(r'[0-9]{2}-[a-z0-9-]+\.mp4',item['file']):
            raise ValueError('invalid source name')
        src=folder/item['file']
        if hashlib.sha256(src.read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('source differs from recording')
        args+=['-threads','1','-i',str(src)]
        before=cursor
        prev=0
        tests=[]
        for a,b in item['keep']:
            if not prev<=a<b<=item['frames']:
                raise ValueError('invalid cut')
            prev=b
            cursor+=b-a
            tests.append(f'between(n,{a},{b-1})')
        expr='+'.join(tests)
        filters.append(f"[{i}:v]select='{expr}',settb=1/20,setpts=N[v{i}]")
        chapters+=['[CHAPTER]','TIMEBASE=1/20',f'START={before}',f'END={cursor}',f"title={item['chapter']}"]
    n=len(plan)
    filters.append(''.join(f'[v{i}]' for i in range(n))+f'concat=n={n}:v=1:a=0,settb=1/20,setpts=N[video]')
    with tempfile.TemporaryDirectory() as tmp:
        meta=Path(tmp)/'chapters.txt'
        meta.write_text('\n'.join(chapters)+'\n',encoding='utf-8')
        args+=['-f','ffmetadata','-i',str(meta),'-filter_complex_threads','2',
               '-filter_complex',';'.join(filters),'-map','[video]','-map_chapters',str(n),
               '-map_metadata',str(n),'-an','-c:v','libx264','-pix_fmt','yuv420p','-r','20',
               '-threads','3','-crf','19','-preset','fast','-movflags','+faststart',str(output)]
        subprocess.run(args,check=True)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-show_streams',
                                             '-of','json',str(output)],encoding='utf8'))
    video=[s for s in info['streams'] if s['codec_type']=='video']
    if (len(info['chapters'])!=n or any(s['codec_type']=='audio' for s in info['streams'])
            or len(video)!=1 or int(video[0]['nb_frames'])!=cursor):
        raise RuntimeError('unexpected streams, chapters or frame count')
    print(f'{n} chapters, {cursor} frames, {cursor/20:.2f} seconds')
    print(hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clip_folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--part',type=int,choices=(1,2),default=1)
    a=p.parse_args()
    if a.part==2:PLAN=PLAN.with_name('highlights-02.json')
    render(a.clip_folder,a.output)
