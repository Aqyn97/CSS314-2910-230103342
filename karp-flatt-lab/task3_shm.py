"""Double-buffered shared-memory stencil with a barrier per time step."""
import json
from multiprocessing.shared_memory import SharedMemory
import common
import task2_ipc


def shared_worker(name, n, steps, a, b, barrier, conn):
    before=common.clock()
    shm=None
    try:
        shm=SharedMemory(name=name)
        data=shm.buf
        for step in range(steps):
            src=(step%2)*n
            dst=((step+1)%2)*n
            for i in range(a,b):
                data[dst+i]=(data[src+max(0,i-1)]+2*data[src+i]+data[src+min(n-1,i+1)])//4
            barrier.wait(timeout=600)
        conn.send({'ok':True,'timing':common.elapsed(before,common.clock())})
    except BaseException as exc:
        barrier.abort()
        conn.send({'ok':False,'error':type(exc).__name__})
        raise
    finally:
        if shm is not None:
            shm.close()
        conn.close()


def run(n,steps,p):
    shm=SharedMemory(create=True,size=2*n)
    children=[]
    connections=[]
    try:
        shm.buf[:n]=task2_ipc.initial(n)
        shm.buf[n:2*n]=bytes(n)
        ctx=common.pool_context()
        barrier=ctx.Barrier(p)
        for a,b in common.ranges(n,p):
            parent,child=ctx.Pipe(duplex=False)
            proc=ctx.Process(target=shared_worker,args=(shm.name,n,steps,a,b,barrier,child))
            proc.start()
            child.close()
            connections.append(parent)
            children.append(proc)
        workers=[]
        for conn in connections:
            if not conn.poll(3600):
                raise TimeoutError('Shared-memory worker timed out')
            result=conn.recv()
            if not result['ok']:
                raise RuntimeError(result['error'])
            workers.append(result['timing'])
        for proc in children:
            proc.join(60)
            if proc.exitcode!=0:
                raise RuntimeError('Shared-memory worker failed')
        offset=(steps%2)*n
        return bytes(shm.buf[offset:offset+n]),workers
    finally:
        for conn in connections:
            conn.close()
        for proc in children:
            if proc.is_alive():
                proc.terminate()
            proc.join()
        shm.close()
        shm.unlink()


def source(args):
    path=args.config or common.Path(__file__).parent/('smoke-logs' if args.smoke else 'logs')/'task2.jsonl'
    records=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    records=[r for r in records if r.get('kind')=='trial']
    if not records or any(r['smoke']!=args.smoke for r in records):
        raise ValueError('Task 2 log missing or smoke/full mismatch')
    if len({json.dumps(r['params'],sort_keys=True) for r in records})!=1:
        raise ValueError('Task 2 parameters changed within the log')
    if len({r['sha256'] for r in records})!=1 or len({r['seed'] for r in records})!=1:
        raise ValueError('Task 2 hash/seed mismatch')
    if records[0]['seed']!=common.seed():
        raise ValueError('Task 2 was run with another machine/user seed')
    return records


def main():
    args=common.parser(__doc__).parse_args()
    if args.trials<1:
        raise SystemExit('--trials must be positive')
    task2=source(args)
    params=task2[0]['params']
    n,steps=params['n'],params['steps']
    expected=task2[0]['sha256']
    # Independent serial reference is preserved across both memory models.
    checksum,t1=common.baselines('task3',params,lambda:run(n,steps,1),args)
    if checksum!=expected:
        raise RuntimeError('Task 2/3 serial parity failed')
    for p in (2,4,8):
        for i in range(args.trials):
            record=common.trial('task3','shared',p,i,params,lambda:run(n,steps,p),expected,t1,args.smoke)
            ipc=[r['karp_flatt'] for r in task2 if r['p']==p]
            print(f"p={p}: shared e={record['karp_flatt']:.6f}; IPC median e={common.statistics.median(ipc):.6f}",file=common.sys.stderr,flush=True)


if __name__=='__main__':
    main()
