import json, os, subprocess, sys

out = {}

try:
    import psutil

    vm = psutil.virtual_memory()
    out["mem"] = {
        "total_gb": round(vm.total / 2**30, 1),
        "avail_gb": round(vm.available / 2**30, 1),
        "used_gb": round(vm.used / 2**30, 1),
        "percent": vm.percent,
    }
    procs = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            rss = p.info["memory_info"].rss
            procs.append((round(rss / 2**30, 2), p.info["pid"], p.info["name"]))
        except Exception:
            pass
    procs.sort(reverse=True)
    out["top_mem_processes"] = procs[:12]
except Exception as e:
    out["psutil_error"] = repr(e)

# GPU presence evidence (without WMI)
checks = {}
for path in [
    r"C:\Windows\System32\nvidia-smi.exe",
    r"C:\Program Files\NVIDIA Corporation",
    r"C:\Program Files\NVIDIA Corporation\NVSMI",
    r"C:\Windows\System32\nvapi64.dll",
    r"C:\Windows\System32\DriverStore\FileRepository",
]:
    try:
        checks[path] = os.path.exists(path)
    except Exception as e:
        checks[path] = "ERR " + repr(e)
out["gpu_files"] = checks

if checks.get(r"C:\Windows\System32\DriverStore\FileRepository") is True:
    try:
        names = [
            n
            for n in os.listdir(r"C:\Windows\System32\DriverStore\FileRepository")
            if n.lower().startswith(("nv", "amd", "igdlh", "iigd"))
        ]
        out["driver_repository_dirs"] = names[:20]
    except Exception as e:
        out["driver_repository_dirs"] = "ERR " + repr(e)

# env vars that affect CUDA
out["cuda_env"] = {
    k: v
    for k, v in os.environ.items()
    if k.upper() in ("CUDA_VISIBLE_DEVICES", "CUDA_PATH", "HF_HOME", "HF_ENDPOINT", "TRANSFORMERS_CACHE")
}

# torch import path + libs
try:
    import torch

    out["torch_path"] = torch.__file__
    out["torch_cuda_available"] = torch.cuda.is_available()
    out["torch_cuda_device_count"] = torch.cuda.device_count()
    try:
        out["torch_cuda_build_info"] = torch.version.cuda
    except Exception:
        pass
except Exception as e:
    out["torch_probe_error"] = repr(e)

# transformers / other packages anywhere on this interpreter
for mod in ("transformers", "tokenizers", "safetensors", "datasets", "accelerate", "psutil", "huggingface_hub"):
    try:
        m = __import__(mod)
        out["pkg_" + mod] = getattr(m, "__version__", "ok")
    except Exception as e:
        out["pkg_" + mod] = "MISSING"

print(json.dumps(out, ensure_ascii=False, indent=2))
