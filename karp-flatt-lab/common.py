"""Standard-library-only workload, telemetry, calibration and metric helpers."""
import argparse
import concurrent.futures
import getpass
import hashlib
import json
import math
import multiprocessing as mp
import os
import platform
import resource
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = 1
_PREVIOUS = "0"*64
WORKERS = (1, 2, 4, 8)


def seed():
    try:
        username = os.getlogin()
    except OSError:
        username = getpass.getuser()
    return hashlib.sha256(f'{os.uname().nodename}:{username}'.encode()).hexdigest()


def topology():
    physical = None
    if sys.platform == 'darwin':
        result = subprocess.run(['sysctl', '-n', 'hw.physicalcpu'], capture_output=True, text=True, check=True)
        physical = int(result.stdout)
    elif sys.platform.startswith('linux'):
        try:
            pairs = set()
            for block in Path('/proc/cpuinfo').read_text().split('\n\n'):
                fields = dict(line.split(':', 1) for line in block.splitlines() if ':' in line)
                fields = {k.strip(): v.strip() for k, v in fields.items()}
                if 'physical id' in fields and 'core id' in fields:
                    pairs.add((fields['physical id'], fields['core id']))
            physical = len(pairs) or None
        except OSError:
            pass
    return {'logical_cpus': os.cpu_count(), 'physical_cpus': physical,
            'system': platform.system(), 'machine': platform.machine(),
            'python': platform.python_version(), 'start_method': 'spawn'}


def clock():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {'pid': os.getpid(), 'wall_ns': time.perf_counter_ns(),
            'epoch_ns': time.time_ns(), 'cpu_ns': time.process_time_ns(),
            'voluntary': usage.ru_nvcsw, 'involuntary': usage.ru_nivcsw}


def elapsed(before, after):
    return {'start': before, 'end': after,
            'wall_seconds': (after['wall_ns'] - before['wall_ns']) / 1e9,
            'cpu_seconds': (after['cpu_ns'] - before['cpu_ns']) / 1e9,
            'voluntary_switches': after['voluntary'] - before['voluntary'],
            'involuntary_switches': after['involuntary'] - before['involuntary']}


def digest(values):
    h = hashlib.sha256()
    for value in values:
        h.update(struct.pack('<Q', value))
    return h.hexdigest()


def ranges(n, p):
    return [(n*i//p, n*(i+1)//p) for i in range(p)]


def measure(fn, *args):
    before = clock()
    output, workers = fn(*args)
    after = clock()
    return output, workers, elapsed(before, after)


def metric(t1, tp, p):
    speedup = t1/tp
    return {'t1_seconds': t1, 'speedup': speedup, 'efficiency': speedup/p,
            'karp_flatt': None if p == 1 else (p*tp-t1)/(t1*(p-1))}


def emit(record):
    global _PREVIOUS
    record['previous_record_sha256'] = _PREVIOUS
    canonical = json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False)
    record['record_sha256'] = hashlib.sha256(canonical.encode()).hexdigest()
    _PREVIOUS = record['record_sha256']
    print(json.dumps(record, sort_keys=True, allow_nan=False), flush=True)


def trial(task, mode, p, index, params, fn, expected=None, t1=None, smoke=False):
    output, workers, timing = measure(fn)
    checksum = hashlib.sha256(output).hexdigest() if isinstance(output, (bytes, bytearray)) else digest(output)
    if expected is not None and checksum != expected:
        raise RuntimeError(f'{task}/{mode}/{p}: numerical output differs from baseline')
    record = {'schema': SCHEMA, 'kind': 'trial', 'task': task, 'mode': mode,
              'p': p, 'trial': index, 'params': params, 'seed': seed(),
              'hardware': topology(), 'smoke': smoke, 'sha256': checksum,
              'worker_pids': sorted({w['start']['pid'] for w in workers}),
              'workers': workers, 'timing': timing, 'source_sha256': source_hash(), 'git_head': git_head()}
    if t1 is not None:
        record.update(metric(t1, timing['wall_seconds'], p))
    emit(record)
    return record


def calibrate(task, initial, target, run, params):
    """Measure genuine work; accept only an actual run in the target interval."""
    n = initial
    for attempt in range(12):
        output, workers, timing = measure(run, n)
        checksum = hashlib.sha256(output).hexdigest() if isinstance(output, (bytes, bytearray)) else digest(output)
        seconds = timing['wall_seconds']
        emit({'schema': SCHEMA, 'kind': 'calibration', 'task': task,
              'attempt': attempt, 'n': n, 'target_seconds': target,
              'params': params, 'seed': seed(), 'hardware': topology(),
              'workers': workers, 'timing': timing, 'source_sha256': source_hash(), 'git_head': git_head()})
        if target[0] <= seconds <= target[1]:
            return n
        factor = min(100.0, max(0.1, sum(target)/2/max(seconds, 1e-9)))
        n = max(8, int(n*factor))
    raise RuntimeError('Calibration did not converge; no timing is fabricated')


def parser(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument('--smoke', action='store_true', help='Short validation only; not submission measurements')
    p.add_argument('--trials', type=int, default=3)
    p.add_argument('--config', type=Path, help='Reuse calibrated parameters from Task 2 for Task 3')
    return p


def baselines(task, params, fn, args):
    records = [trial(task, 'serial', 1, i, params, fn, smoke=args.smoke)
               for i in range(args.trials)]
    if len({r['sha256'] for r in records}) != 1:
        raise RuntimeError('Nondeterministic serial baseline')
    return records[0]['sha256'], statistics.median(r['timing']['wall_seconds'] for r in records)


def pool_context():
    return mp.get_context('spawn')


def source_hash():
    h=hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        h.update(path.name.encode()+b'\0'+path.read_bytes())
    return h.hexdigest()


def git_head():
    result=subprocess.run(['git','rev-parse','HEAD'],cwd=Path(__file__).parent,capture_output=True,text=True)
    return result.stdout.strip() if result.returncode==0 else None
