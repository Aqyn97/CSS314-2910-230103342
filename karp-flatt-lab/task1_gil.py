"""CPU-bound modular proof-of-work and prime-gap kernel: GIL vs processes."""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
import math
import common


def kernel(job):
    start, stop, seed = job
    before = common.clock()
    output = []
    for i in range(start, stop):
        candidate = 100_003 + 2*((seed+i) % 100_000)
        # A deterministic small prime sieve using trial division.
        primes = []
        for value in range(candidate, candidate+48, 2):
            prime = True
            for divisor in range(3, math.isqrt(value)+1, 2):
                if value % divisor == 0:
                    prime = False
                    break
            if prime:
                primes.append(value)
        gap = max((b-a for a,b in zip(primes, primes[1:])), default=0)
        value = (candidate+gap) % 2_147_483_647
        for _ in range(48):
            value = (value*value+candidate) % 2_147_483_647
        proof = hashlib.sha256(f'{seed}:{i}:{value}:{gap}'.encode()).digest()
        output.append(int.from_bytes(proof[:8], 'little'))
    return output, common.elapsed(before, common.clock())


def run(n, model, p):
    jobs = [(a,b,int(common.seed()[:12],16)) for a,b in common.ranges(n,p)]
    if model == 'serial':
        result = [kernel(jobs[0])]
    else:
        executor = ThreadPoolExecutor if model == 'threads' else ProcessPoolExecutor
        kwargs = {} if model == 'threads' else {'mp_context': common.pool_context()}
        with executor(max_workers=p, **kwargs) as pool:
            result = list(pool.map(kernel,jobs))
    return [v for values,_ in result for v in values], [t for _,t in result]


def main():
    args=common.parser(__doc__).parse_args()
    if args.trials < 1:
        raise SystemExit('--trials must be positive')
    calibrated = 128 if args.smoke else common.calibrate('task1', 1000, (720,900), lambda n:run(n,'serial',1), {})
    cores = common.topology()['physical_cpus']
    n = calibrated if args.smoke or cores is None or cores >= 8 else max(8, calibrated//4)
    params={'n':n,'calibrated_n':calibrated,'rounds':48,'prime_window':48}
    checksum,t1=common.baselines('task1',params,lambda:run(n,'serial',1),args)
    for model in ('threads','processes'):
        for p in (2,4,8):
            for index in range(args.trials):
                common.trial('task1',model,p,index,params,lambda:run(n,model,p),checksum,t1,args.smoke)


if __name__=='__main__':
    main()
