# Empirical scalability and Karp-Flatt laboratory

Standard-library-only Python experiments for Tulegen Yerassyl (230103342), kept in the existing course repository as requested. There is no nested Git repository. Requires Python 3.9+ on macOS/Linux with POSIX resource telemetry, multiprocessing and shared-memory support.

## Experiments

- `task1_gil.py`: hostname/user-seeded modular arithmetic, prime-gap search and SHA-256 proof-of-work; serial, threads and spawned processes, three trials per configuration.
- `task2_ipc.py`: 500-step clamped integer stencil; full slices with ghost cells are pickled through `Pool.map` every step.
- `task3_shm.py`: identical input and update rule, disjoint shared-memory writes, double buffering and an unconditional barrier per step. The final digest must match Task 2 bit-for-bit. The p=1 reference uses the shared-memory implementation too.
- `task4_granularity.py`: spatially clustered Mandelbrot escape costs; p=4/8 under static, medium and single-item dynamic dispatch. Results are placed back in input order before hashing.

Every trial records parent and worker PID, monotonic/epoch/CPU clocks, voluntary/involuntary context-switch counters, output digest, hardware topology, seed digest, source digest and current Git revision. Each raw log has a SHA-256 chain. Usernames and hostnames are hashed, not printed. Hashes check consistency; they are not hardware attestation and cannot prove that arbitrary logs are genuine.

## Running

From this directory:

```sh
python3 -m unittest -v
python3 run_lab.py --smoke
python3 run_lab.py --commit
```

Smoke outputs go into ignored `smoke-logs/` and `SMOKE_RESULTS.txt`; they can never pass the full audit. Remove these ignored files before repeating smoke mode. Full mode refuses to overwrite existing raw logs, calibrates with real work and commits each phase before starting the next. It requires a clean working tree and reviewed source committed in advance. It does not push automatically.

The full run can exceed two hours: the PDF's aggregate time estimates conflict with its required 12–15 minute baseline and trial counts. The detailed configurations are followed: Task 1 has 21 trials; Tasks 2 and 3 have 12 each; Task 4 has 21 (three baselines plus three trials of each of six configurations). No synthetic durations, timestamp modifications, idle-time padding or forced scaling trends are used. The Task 1 sweep uses N/4 only when the detected physical-core count is below eight; its sweep baseline uses exactly the same reduced N.

After the four phase commits:

```sh
set -o pipefail
python3 verify_lab.py | tee RESULTS.txt
```

`run_lab.py` captures the exact verifier stdout in `RESULTS.txt` itself, checks its exit status and commits that file as the sixth laboratory commit (source + four phase commits + results). A standalone rerun with `tee` is equivalent. Default verification requires full configuration coverage, at least three trials per configuration, calibration targets, identical workload/seed/hardware/source, output parity, consistent metrics/telemetry, nonoverlapping sequential phases, at least 7,000 real trial seconds and distinct chronological phase commits. Calibration time and nested worker time are excluded from the 7,000-second total. `--no-history` checks data only and does not certify submission history.

Unexpected scaling is an experimental result: increasing workers need not increase the IPC serial fraction monotonically, shared-memory Python byte access can be slower than IPC, and dynamic scheduling may lose to chunked dispatch. The suite preserves these outcomes rather than fitting timings to a predicted curve. Inspect per-worker durations to diagnose stragglers. The shared-memory model leaves adjacent partitions unpadded so coherence costs are included; it does not claim a separate isolated false-sharing measurement.

## Verification status — 2026-12-03

Implementation regression and smoke verification are recorded as they complete. Full measurements are verified only when the default `verify_lab.py` succeeds and `RESULTS.txt` exists with its final audit status. A failed/partial run remains incomplete and must not be presented as a finished laboratory.
