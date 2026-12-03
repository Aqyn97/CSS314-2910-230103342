"""Spatially skewed Mandelbrot workload under three scheduling granularities."""
import common


def item(index, n, limit):
    # Sorted real coordinates cluster expensive near-interior points in a tail.
    x=-2.0+2.0*index/max(1,n-1)
    y=0.12+0.025*((index*37)%101)/100
    zr=zi=0.0
    count=0
    while zr*zr+zi*zi <= 4.0 and count<limit:
        zr,zi=zr*zr-zi*zi+x,2*zr*zi+y
        count+=1
    return count


def chunk(job):
    a,b,n,limit=job
    before=common.clock()
    result=[item(i,n,limit) for i in range(a,b)]
    return a,result,common.elapsed(before,common.clock())


def run(n,limit,p,mode):
    if p==1:
        _,values,timing=chunk((0,n,n,limit))
        return values,[timing]
    workers={}
    out=[0]*n
    ctx=common.pool_context()
    with ctx.Pool(p) as pool:
        if mode=='static':
            jobs=[(a,b,n,limit) for a,b in common.ranges(n,p)]
            # Exactly p chunks, each assigned once; no repartitioning of a tail.
        else:
            size=max(1,n//(8*p)) if mode=='medium' else 1
            jobs=((a,min(n,a+size),n,limit) for a in range(0,n,size))
        results=pool.imap_unordered(chunk,jobs,chunksize=1)
        count=p if mode=='static' else (n+size-1)//size
        for _ in range(count):
            a,values,timing=results.next(timeout=3600)
            out[a:a+len(values)]=values
            pid=timing['start']['pid']
            workers[pid]=timing if pid not in workers else common.elapsed(workers[pid]['start'],timing['end'])
    return out,list(workers.values())


def main():
    args=common.parser(__doc__).parse_args()
    if args.trials<1:
        raise SystemExit('--trials must be positive')
    limit=128 if args.smoke else 4000
    n=41 if args.smoke else common.calibrate('task4',1000,(216,264),lambda n:run(n,limit,1,'serial'),{'limit':limit})
    params={'n':n,'limit':limit,'region':'x=[-2,0], y=[0.12,0.145]'}
    checksum,t1=common.baselines('task4',params,lambda:run(n,limit,1,'serial'),args)
    for mode in ('static','medium','dynamic'):
        for p in (4,8):
            for i in range(args.trials):
                common.trial('task4',mode,p,i,params,lambda:run(n,limit,p,mode),checksum,t1,args.smoke)


if __name__=='__main__':
    main()
