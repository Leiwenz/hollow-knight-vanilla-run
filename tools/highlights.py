"""Cut game clips at 20 fps. Mixed edits use silence only for missing audio."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

PLAN=Path(__file__).resolve().parents[1]/'records'/'highlights.json'
RATE=48000
SAMPLES_PER_FRAME=RATE//20


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def audio_offset(src):
    """Return the first audio sample's offset from video frame zero, or None."""
    streams=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_entries','stream=codec_type,start_time,avg_frame_rate',
        '-of','json',str(src)],encoding='utf8'))['streams']
    audio=[s for s in streams if s['codec_type']=='audio']
    if not audio:
        return None
    if len(audio)!=1:
        raise ValueError(f'{src.name}: expected a single game audio track')
    video=next(s for s in streams if s['codec_type']=='video')
    if video['avg_frame_rate']!='20/1':
        raise ValueError(f'{src.name}: audio cuts require 20 fps video')
    return round((float(audio[0]['start_time'])-float(video['start_time']))*RATE)


def audio_filter(i,offset,frames,expr):
    # One audio block per video frame lets both selectors share the exact same n.
    if offset is None:
        source=f'anullsrc=r={RATE}:cl=stereo'
    else:
        source=(f'[{i}:a:0]asettb=1/{RATE},asetpts=PTS-STARTPTS+({offset}),'
                f'aresample={RATE}:ochl=stereo:async=1:first_pts=0:min_hard_comp=0.001,apad')
    return (f'{source},atrim=end_sample={frames*SAMPLES_PER_FRAME},aformat=sample_fmts=fltp,'
            f"asetnsamples=n={SAMPLES_PER_FRAME}:p=0,aselect='{expr}',"
            f'asettb=1/{RATE},asetpts=N[a{i}]')


def render(folder,output,*,plan_path=PLAN,continuous=False):
    plan=json.loads(plan_path.read_text('utf8'))
    args=['ffmpeg','-v','error','-nostdin','-n']
    filters=[]
    sound=[]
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
        if checksum(src)!=item['sha256']:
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
        sound.append((audio_offset(src),item['frames'],expr))
    for index,(start,chapter) in enumerate(markers):
        end=markers[index+1][0] if index+1<len(markers) else cursor
        chapters+=['[CHAPTER]','TIMEBASE=1/20',f'START={start}',f'END={end}',f'title={chapter}']
    n=len(plan)
    filters.append(''.join(f'[v{i}]' for i in range(n))+f'concat=n={n}:v=1:a=0,settb=1/20,setpts=N[video]')
    has_audio=any(offset is not None for offset,_,_ in sound)
    if has_audio:
        args.insert(1,'-xerror')  # Don't turn a failed audio decode into padded silence.
        for i,(offset,frames,expr) in enumerate(sound):
            if offset is None:
                print(f"Padding silent clip: {plan[i]['file']}")
            filters.append(audio_filter(i,offset,frames,expr))
        filters.append(''.join(f'[a{i}]' for i in range(n))+
                       f'concat=n={n}:v=0:a=1,asettb=1/{RATE},asetpts=N[audio]')
    with tempfile.TemporaryDirectory() as tmp:
        meta=Path(tmp)/'chapters.txt'
        meta.write_text('\n'.join(chapters)+'\n',encoding='utf-8')
        args+=['-f','ffmetadata','-i',str(meta),'-filter_complex_threads','2',
               '-filter_complex',';'.join(filters),'-map','[video]','-map_chapters',str(n),
               '-map_metadata',str(n)]
        if has_audio:
            args+=['-map','[audio]','-c:a','aac','-ar',str(RATE),'-ac','2','-b:a','192k']
        else:
            args+=['-an']
        args+=['-c:v','libx264','-pix_fmt','yuv420p','-r','20']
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
    audio=[s for s in info['streams'] if s['codec_type']=='audio']
    if (len(info['chapters'])!=len(markers) or len(audio)!=int(has_audio)
            or len(video)!=1 or int(video[0]['nb_frames'])!=cursor):
        raise RuntimeError('unexpected streams, chapters or frame count')
    if has_audio:
        a=audio[0]
        if (a['codec_name']!='aac' or a['channels']!=2 or int(a['sample_rate'])!=RATE
                or a['time_base']!=f'1/{RATE}' or a['start_pts']!=0 or video[0]['start_pts']!=0
                or video[0]['avg_frame_rate']!='20/1' or a['duration_ts']!=cursor*SAMPLES_PER_FRAME):
            raise RuntimeError('unexpected audio format, start time or sample count')
    for meta,(start,chapter) in zip(info['chapters'],markers):
        if meta['tags']['title']!=chapter or abs(float(meta['start_time'])-start/20)>.001:
            raise RuntimeError('unexpected chapter position or title')
    print(f'{len(markers)} chapters, {cursor} frames, {cursor/20:.2f} seconds')
    print(checksum(output))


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
