"""Read only the published input log. Account for complete bench-to-bench trips."""
import argparse
import datetime as dt
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOG=ROOT/'records'/'progress.jsonl'
OUT=ROOT/'records'/'guard-trips.md'
STATION='Crossroads_47'
SHAFT='Crossroads_03'
HALL='Crossroads_21'
ROOMS={STATION,SHAFT,HALL}


def trips(rows):
    current=[]
    for row in rows:
        a,b=row['initial'],row['final']
        if (a['scene']==STATION and b['scene']==SHAFT and abs(a['x']-29.34)<.75
                and row['seq'].startswith('r:5700:room') and a['mode']==0):
            current=[]
        elif not current:
            continue
        if (a['scene'] not in ROOMS or b['scene'] not in ROOMS or min(a['hp'],b['hp'])==0
                or a['mode'] or b['mode'] or (current and current[-1]['n']+1!=row['n'])):
            current=[]
            continue
        current.append(row)
        if (a['scene']==b['scene']==STATION and row['seq'].startswith('u:')
                and abs(b['x']-29.34)<.2 and not b['control']):
            # Exclude possible shade recovery and unrelated travel.
            changes=[r for r in current if r['initial']['geo']!=r['final']['geo']]
            if (any(r['initial']['scene']==HALL and r['ack'].startswith('observed') for r in current)
                    and all(r['initial']['scene']==HALL and r['final']['scene']==HALL for r in changes)
                    and all(r['initial']['geo']==p['final']['geo'] for p,r in zip(current,current[1:]))):
                yield current
            current=[]


def render(rows):
    report=[]
    total=0
    for i, group in enumerate(trips(rows),1):
        a,b=group[0]['initial'],group[-1]['final']
        duration=dt.datetime.fromisoformat(b['t'])-dt.datetime.fromisoformat(a['t'])
        delta=b['geo']-a['geo']
        total+=delta
        hp=min(min(r['initial']['hp'],r['final']['hp']) for r in group)
        report.append(f"| {i} | {group[0]['n']}–{group[-1]['n']} | {a['t'][11:19]} | {duration.total_seconds():.1f} | {hp} | {a['geo']} → {b['geo']} | {delta:+d} |")
    return '\n'.join([
        '# 遗忘十字路守卫往返记录','',
        f'可核对的完整往返共 **{len(report)} 趟**，净收入 **{total} 吉欧**。','',
        '从[手柄记录](progress.jsonl)筛出站内长椅出发、在守卫房交战、回到原椅休息的连续操作。'
        '吉欧变化须出现在守卫房内。排除死亡、暗影回收所在的首次返场、其他路线及未完成的往返。'
        '每趟用时按北京时间计算，含操作间的暂停。生命一栏取各组起点和终点中的最低值。','',
        '用 `python -B tools/guard_trips.py --check` 可从公开日志复核此表。','',
        '| 趟数 | 记录序号 | 出发时间 | 用时（秒） | 生命 | 余额变化 | 实收 |',
        '| ---: | --- | --- | ---: | ---: | ---: | ---: |',*report
    ])+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    with LOG.open(encoding='utf-8-sig') as stream:
        result=render(json.loads(line) for line in stream)
    if args.check:
        if OUT.read_text(encoding='utf-8')!=result:
            raise SystemExit('guard table differs from published log')
    else:
        OUT.write_text(result,encoding='utf-8',newline='\n')
    print(result.splitlines()[2])


if __name__=='__main__':
    main()
