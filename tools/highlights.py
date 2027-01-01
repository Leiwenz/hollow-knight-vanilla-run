"""Assemble a continuous cut or the original silent highlights from game clips."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

PLAN=Path(__file__).resolve().parents[1]/'records'/'highlights.json'


def render(folder,output,*,plan_path=PLAN,continuous=False):
    plan=json.loads(plan_path.read_text('utf8'))
    args=['ffmpeg','-v','error','-nostdin','-n']
    filters=[]
    title='空洞骑士一代 · 第四槽实战连续版' if continuous else '空洞骑士一代 · 第四槽实战选段'
    chapters=[';FFMETADATA1',f'title={title}']
    markers=[]
    cursor=0
    for i,item in enumerate(plan):
        if not re.fullmatch(r'[0-9]{2}-[a-z0-9-]+\.mp4',item['file']):
            raise ValueError('invalid source name')
        if not item['keep'] or not item['chapter'].strip() or '\n' in item['chapter']:
            raise ValueError('missing cut or invalid chapter')
        if continuous:
            if cursor!=item['output_start']:
                raise ValueError('incorrect output position')
            if i and plan[i-1]['started_at']>=item['started_at']:
                raise ValueError('recordings out of order')
        if not markers or markers[-1][1]!=item['chapter']:
            markers.append((cursor,item['chapter']))
        src=folder/item['file']
        if hashlib.sha256(src.read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('source differs from recording')
        args+=['-threads','1','-i',str(src)]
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
    for index,(start,chapter) in enumerate(markers):
        end=markers[index+1][0] if index+1<len(markers) else cursor
        chapters+=['[CHAPTER]','TIMEBASE=1/20',f'START={start}',f'END={end}',f'title={chapter}']
    n=len(plan)
    filters.append(''.join(f'[v{i}]' for i in range(n))+f'concat=n={n}:v=1:a=0,settb=1/20,setpts=N[video]')
    with tempfile.TemporaryDirectory() as tmp:
        meta=Path(tmp)/'chapters.txt'
        meta.write_text('\n'.join(chapters)+'\n',encoding='utf-8')
        args+=['-f','ffmetadata','-i',str(meta),'-filter_complex_threads','2',
               '-filter_complex',';'.join(filters),'-map','[video]','-map_chapters',str(n),
               '-map_metadata',str(n),'-an','-c:v','libx264','-pix_fmt','yuv420p','-r','20']
        if continuous:
            args+=['-threads','6','-crf','15','-preset','medium','-g','100',
                   '-x264-params','aq-mode=3:aq-strength=0.9','-force_key_frames','chapters']
        else:
            args+=['-threads','3','-crf','19','-preset','fast']
        args+=['-movflags','+faststart',str(output)]
        subprocess.run(args,check=True)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-show_streams',
                                             '-of','json',str(output)],encoding='utf8'))
    video=[s for s in info['streams'] if s['codec_type']=='video']
    if (len(info['chapters'])!=len(markers) or any(s['codec_type']=='audio' for s in info['streams'])
            or len(video)!=1 or int(video[0]['nb_frames'])!=cursor):
        raise RuntimeError('unexpected streams, chapters or frame count')
    for meta,(start,chapter) in zip(info['chapters'],markers):
        if meta['tags']['title']!=chapter or abs(float(meta['start_time'])-start/20)>.001:
            raise RuntimeError('unexpected chapter position or title')
    print(f'{len(markers)} chapters, {cursor} frames, {cursor/20:.2f} seconds')
    print(hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clip_folder',type=Path)
    p.add_argument('output',type=Path)
    choice=p.add_mutually_exclusive_group()
    choice.add_argument('--part',type=int,choices=(1,2),default=1)
    choice.add_argument('--continuous',action='store_true',help='join all 31 recordings in capture order')
    a=p.parse_args()
    path=PLAN if a.part==1 else PLAN.with_name('highlights-02.json')
    if a.continuous:path=PLAN.with_name('continuous.json')
    render(a.clip_folder,a.output,plan_path=path,continuous=a.continuous)
