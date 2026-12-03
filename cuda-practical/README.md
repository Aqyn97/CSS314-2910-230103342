# CUDA practical

Open `230103342_CUDA_Exam.ipynb` in Google Colab, select a T4 GPU, enter your full name, confirm student ID 230103342, and run every cell in order. Download the executed notebook with its outputs intact.

Implemented: Q1 grid-stride transformation; Q2 cooperative clamped halo stencil and defect diagnosis; Q3 coalesced tiled reads, shared-memory row reduction, atomic accumulation, reset and square-root kernels. Timings exclude host transfers. Q3 includes reset, reduction and square-root launches in every timed iteration, with warm-up and ten timed iterations for both pipelines.

The provided baseline already has coalesced reads across adjacent column threads. The optimized implementation increases row parallelism. Its required 3x speedup is asserted, not claimed as verified.

## Verification — 2026-12-03

Python syntax checks and CUDA simulator regression tests passed. Q1/Q2 tested lengths 1, 2, 255, 257 and 513; Q3 tested shapes (1,1), (9,33) and (129,35). These include grid-stride reuse, both boundaries, partial tiles and multiple row blocks. Separate source review checked barrier participation, per-iteration accumulator reset, reduction bounds and timing scope.

Run simulator checks with system Python and NumPy/Numba installed:

```sh
NUMBA_ENABLE_CUDASIM=1 python3 test_kernels.py
```

Unverified: native CUDA compilation, full seeded GPU execution, CUDA event timings and the T4 speedup target. Notebook outputs and execution counts remain empty intentionally. Simulator execution is not evidence of GPU performance or complete submission readiness.
