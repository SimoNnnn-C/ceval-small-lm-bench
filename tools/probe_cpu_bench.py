"""CPU capability probe: matmul GFLOPS + memory bandwidth, to bound 0.5B tokens/s.

Not a benchmark of the real model - it only estimates whether this CPU can run
a 0.5B transformer at a usable speed. Label results as approximation.
"""
import time

import torch

torch.set_num_threads(torch.get_num_threads())
print("torch", torch.__version__, "| threads", torch.get_num_threads(), "| cuda", torch.cuda.is_available())


def timeit(fn, warmup=1, iters=3):
    for _ in range(warmup):
        fn()
    t0 = time.perf_counter()
    for _ in range(iters):
        fn()
    return (time.perf_counter() - t0) / iters


# 1) fp32 matmul (compute proxy)
for n in (1024, 2048):
    a = torch.randn(n, n)
    b = torch.randn(n, n)
    t = timeit(lambda: a @ b, warmup=1, iters=3)
    gflops = 2 * n**3 / t / 1e9
    print(f"matmul {n}x{n}: {t*1000:.1f} ms  -> {gflops:.1f} GFLOPS (fp32)")

# 2) memory bandwidth (read a 2 GB tensor, sum) - bandwidth proxy
n = 512 * 1024 * 1024 // 4  # 512M float32 = 2 GiB
x = torch.empty(n, dtype=torch.float32).normal_()
t = timeit(lambda: x.sum(), warmup=1, iters=3)
gb = x.numel() * 4 / 2**30
print(f"read-sum 2GiB: {t:.3f} s -> {gb/t:.1f} GiB/s (single-threaded sum)")

# 3) a small realistic-ish matmul chain at 0.5B weight scale: y = x @ W (1 x 1024) @ (1024 x 2048)
# per-token memory traffic for 0.5B fp16 weights = 1 GiB; bandwidth bound estimate
bw = gb / t
for params, bytes_per in ((0.5e9, 2), (1.5e9, 2)):
    weights_gib = params * bytes_per / 2**30
    print(
        f"estimate {params/1e9:.1f}B @ {bytes_per}B/param: weights {weights_gib:.2f} GiB "
        f"-> upper bound {bw/weights_gib:.1f} tok/s (bandwidth-bound, single token)"
    )
