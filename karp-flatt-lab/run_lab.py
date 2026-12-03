"""Run phases sequentially, preserve raw stdout, commit each completed phase."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import verify_lab

ROOT=Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def commit(paths,message):
    git('add','--',*[str(p.relative_to(ROOT.parent)) for p in paths])
    git('diff','--cached','--check')
    subprocess.run(['git','commit','-m',message],cwd=ROOT,check=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--commit',action='store_true',help='Commit genuine full-run phase logs and final results')
    args=parser.parse_args()
    if args.smoke and args.commit:
        parser.error('Smoke logs must not be committed as full measurements')
    logs=ROOT/('smoke-logs' if args.smoke else 'logs')
    logs.mkdir(exist_ok=True)
    if any(logs.glob('*.jsonl')):
        raise SystemExit(f'Refusing to overwrite existing raw logs in {logs}')
    if args.commit and git('status','--porcelain'):
        raise SystemExit('Commit reviewed source before beginning the full run')
    for task in verify_lab.TASKS:
        filename={'task1':'task1_gil.py','task2':'task2_ipc.py','task3':'task3_shm.py','task4':'task4_granularity.py'}[task]
        path=logs/f'{task}.jsonl'
        command=[sys.executable,str(ROOT/filename)]
        if args.smoke:
            command+=['--smoke','--trials','1']
        print(f'PHASE START {task} at {time.strftime("%Y-%m-%dT%H:%M:%S%z")}',flush=True)
        with path.open('x') as output:
            child=subprocess.Popen(command,cwd=ROOT,stdout=subprocess.PIPE,text=True)
            try:
                for line in child.stdout:
                    output.write(line)
                    output.flush()
                    os.fsync(output.fileno())
                    r=json.loads(line)
                    print(f'{task} {r["kind"]}: {r.get("mode","calibration")} p={r.get("p",1)} trial={r.get("trial",r.get("attempt"))} wall={r["timing"]["wall_seconds"]:.3f}s',flush=True)
                if child.wait()!=0:
                    raise RuntimeError(f'{task} failed; preserving partial raw log')
            except BaseException:
                child.terminate()
                child.wait()
                raise
        verify_lab.read_log(path,task,args.smoke)
        if args.commit:
            commit([path],f'Record genuine {task} benchmark telemetry')
        print(f'PHASE COMPLETE {task}',flush=True)
    results=ROOT/('SMOKE_RESULTS.txt' if args.smoke else 'RESULTS.txt')
    command=[sys.executable,str(ROOT/'verify_lab.py'),'--logs',str(logs)]
    if args.smoke:
        command+=['--smoke']
    elif not args.commit:
        command+=['--no-history']
    with results.open('x') as output:
        result=subprocess.run(command,cwd=ROOT,stdout=output)
    print(results.read_text(),end='',flush=True)
    if result.returncode:
        raise SystemExit(result.returncode)
    if args.commit:
        commit([results],'Record final Karp-Flatt runtime and history audit')
    print('RUN COMPLETE; review before pushing',flush=True)


if __name__=='__main__':
    main()
