"""Validate genuine measurements; short/smoke data can never pass a full audit."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

TASKS=('task1','task2','task3','task4')
EXPECTED={
 'task1':{('serial',1),*((m,p) for m in ('threads','processes') for p in (2,4,8))},
 'task2':{('serial',1),*(('ipc',p) for p in (2,4,8))},
 'task3':{('serial',1),*(('shared',p) for p in (2,4,8))},
 'task4':{('serial',1),*((m,p) for m in ('static','medium','dynamic') for p in (4,8))},
}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def timing(t):
    a,b=t['start'],t['end']
    require(a['pid']>0 and a['pid']==b['pid'],'Invalid PID')
    for key in ('wall_ns','epoch_ns','cpu_ns','voluntary','involuntary'):
        require(isinstance(a[key],int) and isinstance(b[key],int),f'Noninteger {key}')
        require(b[key]>=a[key],f'Nonmonotonic {key}')
    seconds=(b['wall_ns']-a['wall_ns'])/1e9
    require(seconds>0 and math.isfinite(seconds),'Invalid elapsed duration')
    require(math.isclose(seconds,t['wall_seconds'],rel_tol=1e-12),'Inconsistent wall duration')
    require(math.isclose((b['cpu_ns']-a['cpu_ns'])/1e9,t['cpu_seconds'],rel_tol=1e-12),'Inconsistent CPU duration')
    require(b['voluntary']-a['voluntary']==t['voluntary_switches'],'Context switch mismatch')
    require(b['involuntary']-a['involuntary']==t['involuntary_switches'],'Context switch mismatch')
    # Wall clocks may be adjusted by NTP; large discrepancies invalidate audit.
    require(abs((b['epoch_ns']-a['epoch_ns'])/1e9-seconds)<5,'Wall/monotonic clock discrepancy')
    return seconds


def read_log(path,task,smoke):
    data=[]
    previous='0'*64
    for line in path.read_text().splitlines():
        require(bool(line.strip()),'Blank telemetry line')
        r=json.loads(line)
        require(r['task']==task and r['schema']==1,'Wrong task/schema')
        stored=r.pop('record_sha256')
        canonical=json.dumps(r,sort_keys=True,separators=(',',':'),allow_nan=False)
        require(hashlib.sha256(canonical.encode()).hexdigest()==stored,'Record integrity hash mismatch')
        require(r['previous_record_sha256']==previous,'Broken telemetry chain')
        previous=stored
        r['record_sha256']=stored
        timing(r['timing'])
        require(bool(r['workers']),'Missing worker telemetry')
        for worker in r['workers']:
            timing(worker)
            require(worker['start']['wall_ns']>=r['timing']['start']['wall_ns'],'Worker starts outside trial')
            require(worker['end']['wall_ns']<=r['timing']['end']['wall_ns'],'Worker ends outside trial')
        if data:
            require(r['timing']['start']['wall_ns']>=data[-1]['timing']['end']['wall_ns'],'Overlapping records')
        if r['kind']=='trial':
            require(r['smoke']==smoke,'Smoke/full data mismatch')
            require(len(r['sha256'])==64 and all(c in '0123456789abcdef' for c in r['sha256']),'Malformed output digest')
            require(r['worker_pids']==sorted({w['start']['pid'] for w in r['workers']}),'Worker PID mismatch')
        else:
            require(r['kind']=='calibration','Unknown record kind')
        data.append(r)
    require(bool(data),'Empty telemetry')
    return data


def audit(root,smoke=False,history=True,print_table=True):
    all_records={t:read_log(root/f'{t}.jsonl',t,smoke) for t in TASKS}
    trials={t:[r for r in records if r['kind']=='trial'] for t,records in all_records.items()}
    t1s={}
    seeds=set()
    hardware=set()
    sources=set()
    rows=[]
    previous_end=0
    for task in TASKS:
        records=all_records[task]
        require(records[0]['timing']['start']['epoch_ns']>=previous_end,'Phases executed out of order')
        previous_end=records[-1]['timing']['end']['epoch_ns']
        subset=trials[task]
        require(bool(subset),'No benchmark trials')
        configurations={(r['mode'],r['p']) for r in subset}
        require(configurations==EXPECTED[task],f'{task}: incomplete configuration matrix')
        require(len({json.dumps(r['params'],sort_keys=True) for r in subset})==1,'Workload changed between configurations')
        base=[r for r in subset if r['p']==1]
        require(len({r['sha256'] for r in subset})==1,f'{task}: output parity failed')
        t1=statistics.median(r['timing']['wall_seconds'] for r in base)
        t1s[task]=t1
        for mode,p in sorted(configurations):
            group=[r for r in subset if (r['mode'],r['p'])==(mode,p)]
            ids=[r['trial'] for r in group]
            require(len(ids)==len(set(ids)) and min(ids)==0,'Duplicate/nonzero-start trial indices')
            require(sorted(ids)==list(range(len(ids))),'Missing trial index')
            require(len(group)>=(1 if smoke else 3),f'{task}: fewer than three trials')
            for r in group:
                tp=r['timing']['wall_seconds']
                speed=t1/tp
                if p>1:
                    require(math.isclose(r['t1_seconds'],t1,rel_tol=1e-12),'Baseline timing mismatch')
                    require(math.isclose(r['speedup'],speed,rel_tol=1e-12),'Speedup mismatch')
                    require(math.isclose(r['efficiency'],speed/p,rel_tol=1e-12),'Efficiency mismatch')
                    require(math.isclose(r['karp_flatt'],(p*tp-t1)/(t1*(p-1)),rel_tol=1e-10,abs_tol=1e-12),'Karp-Flatt mismatch')
                seeds.add(r['seed']); hardware.add(json.dumps(r['hardware'],sort_keys=True)); sources.add(r['source_sha256'])
                if not smoke:
                    require(r['git_head'] is not None,'Missing Git provenance')
                rows.append((task,mode,p,r['trial'],t1,tp,speed,speed/p,None if p==1 else (p*tp-t1)/(t1*(p-1))))
    require(len(seeds)==1 and len(hardware)==1,'Machine/user/topology changed')
    require(len(sources)==1,'Source changed between benchmark phases')
    require(trials['task2'][0]['params']==trials['task3'][0]['params'],'Task 2/3 parameter mismatch')
    require(trials['task2'][0]['sha256']==trials['task3'][0]['sha256'],'Task 2/3 output mismatch')
    total=sum(r['timing']['wall_seconds'] for rs in trials.values() for r in rs)
    if not smoke:
        require(all(not r['smoke'] for rs in trials.values() for r in rs),'Smoke records are not full measurements')
        for task,target in [('task1',(720,900)),('task2',(270,330)),('task4',(216,264))]:
            calibrations=[r for r in all_records[task] if r['kind']=='calibration']
            require(bool(calibrations),f'{task}: no calibration')
            require(target[0]<=calibrations[-1]['timing']['wall_seconds']<=target[1],f'{task}: calibration outside target')
            expected_n=trials[task][0]['params'].get('calibrated_n',trials[task][0]['params']['n'])
            require(calibrations[-1]['n']==expected_n,'Calibrated workload mismatch')
        require(total>=7000,f'Only {total:.3f} trial seconds; at least 7000 required (calibration excluded)')
    if history and not smoke:
        verify_history(root,all_records)
    if print_table:
        print('KARP-FLATT EMPIRICAL MEASUREMENTS')
        print('task  mode       p trial       T1(s)       Tp(s)       S(p)       E(p)       e(p)')
        for task,mode,p,index,t1,tp,speed,eff,e in rows:
            estr='n/a' if e is None else f'{e:.6f}'
            print(f'{task:5} {mode:10} {p:1d} {index:5d} {t1:11.6f} {tp:11.6f} {speed:10.6f} {eff:10.6f} {estr:>10}')
        print(f'Total trial wall time: {total:.3f} seconds (calibration and nested worker durations excluded)')
        print('SMOKE CHECK ONLY - NOT SUBMISSION READY' if smoke else 'FULL MEASUREMENT AUDIT PASSED')
        print('Hashes and telemetry detect inconsistencies; they do not cryptographically attest physical hardware execution.')
    return total


def verify_history(root,records):
    repo=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=root,text=True).strip())
    commits=[]
    for task in TASKS:
        path=(root/f'{task}.jsonl').resolve().relative_to(repo).as_posix()
        lines=subprocess.check_output(['git','log','--reverse','--format=%H %ct','--',path],cwd=repo,text=True).splitlines()
        require(bool(lines),f'{task}: log has not been committed')
        require(len(lines)==1,f'{task}: raw log was edited after its phase commit')
        revision,stamp=lines[0].split()
        raw=subprocess.check_output(['git','show',f'{revision}:{path}'],cwd=repo)
        require(raw==(root/f'{task}.jsonl').read_bytes(),f'{task}: log differs from committed raw data')
        require(int(stamp)+1>=records[task][-1]['timing']['end']['epoch_ns']/1e9,'Commit predates phase completion')
        if commits:
            require(records[task][0]['timing']['start']['epoch_ns']/1e9>=commits[-1][1],'Next phase started before prior phase commit')
        commits.append((revision,int(stamp)))
    require(len({r for r,_ in commits})==4,'Four distinct phase commits required')
    require(commits[-1][1]-commits[0][1]>=0,'Nonchronological phase commits')
    count=int(subprocess.check_output(['git','rev-list','--count','HEAD'],cwd=repo,text=True))
    require(count>=6,'At least six commits required')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--logs',type=Path,default=Path(__file__).parent/'logs')
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--no-history',action='store_true',help='Data-only audit; does not certify submission history')
    args=parser.parse_args()
    try:
        audit(args.logs,args.smoke,not args.no_history)
    except (ValueError,KeyError,OSError,json.JSONDecodeError) as exc:
        print(f'AUDIT FAILED: {exc}',file=sys.stderr)
        raise SystemExit(1)


if __name__=='__main__':
    main()
