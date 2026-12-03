"""Iterative byte stencil with full-slice pickle IPC on every step."""
import hashlib
import common


def initial(n):
    pattern=hashlib.sha256(common.seed().encode()).digest()
    return bytearray((pattern*((n+31)//32))[:n])


def update_slice(job):
    before=common.clock()
    index, padded = job
    out=bytearray(len(padded)-2)
    for i in range(len(out)):
        out[i]=(padded[i]+2*padded[i+1]+padded[i+2])//4
    return index,bytes(out),common.elapsed(before,common.clock())


def run(n, steps, p):
    grid=initial(n)
    if p==1:
        before=common.clock()
        for _ in range(steps):
            _,out,_=update_slice((0,bytes(grid[:1]+grid+grid[-1:])))
            grid=bytearray(out)
        return bytes(grid),[common.elapsed(before,common.clock())]
    workers={}
    with common.pool_context().Pool(p) as pool:
        for _ in range(steps):
            jobs=[]
            for a,b in common.ranges(n,p):
                jobs.append((a,bytes(grid[max(0,a-1):a] or grid[:1])+bytes(grid[a:b])+bytes(grid[b:b+1] or grid[-1:])))
            for a,out,timing in pool.map_async(update_slice,jobs,chunksize=1).get(timeout=3600):
                grid[a:a+len(out)]=out
                pid=timing['start']['pid']
                if pid not in workers:
                    workers[pid]=timing
                else:
                    workers[pid]=common.elapsed(workers[pid]['start'],timing['end'])
    return bytes(grid),list(workers.values())


def parameters(args):
    steps=5 if args.smoke else 500
    n=67 if args.smoke else common.calibrate('task2',1000,(270,330),lambda n:run(n,steps,1),{'steps':steps})
    return {'n':n,'steps':steps,'boundary':'clamped','rule':'(left+2*center+right)//4'}


def main():
    args=common.parser(__doc__).parse_args()
    if args.trials < 1:
        raise SystemExit('--trials must be positive')
    params=parameters(args)
    n,steps=params['n'],params['steps']
    checksum,t1=common.baselines('task2',params,lambda:run(n,steps,1),args)
    for p in (2,4,8):
        for i in range(args.trials):
            common.trial('task2','ipc',p,i,params,lambda:run(n,steps,p),checksum,t1,args.smoke)


if __name__=='__main__':
    main()
