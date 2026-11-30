import json, os, platform, shutil, sys

out = {
    "python": sys.version.split()[0],
    "executable": sys.executable,
    "platform": platform.platform(),
    "machine": platform.machine(),
    "cpu_count": os.cpu_count(),
}

# RAM: psutil if available, else ctypes GlobalMemoryStatusEx
try:
    import psutil
    vm = psutil.virtual_memory()
    out["ram_total_gb"] = round(vm.total / 2**30, 1)
    out["ram_avail_gb"] = round(vm.available / 2**30, 1)
    f = psutil.cpu_freq()
    out["cpu_freq_mhz_max"] = round(f.max) if f and f.max else None
    out["cpu_name"] = platform.processor()
except Exception as e:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        out["ram_total_gb"] = round(m.ullTotalPhys / 2**30, 1)
        out["ram_avail_gb"] = round(m.ullAvailPhys / 2**30, 1)
        out["ram_source"] = "ctypes"
    except Exception as e2:
        out["ram_error"] = repr(e) + " / " + repr(e2)

for d in ["C:\\", "D:\\", "F:\\", "G:\\"]:
    try:
        u = shutil.disk_usage(d)
        out["disk"] = out.get("disk", {})
        out["disk"][d] = {
            "total_gb": round(u.total / 2**30, 1),
            "free_gb": round(u.free / 2**30, 1),
        }
    except Exception as e:
        out["disk"] = out.get("disk", {})
        out["disk"][d] = "ERR " + repr(e)

try:
    import torch

    out["torch"] = torch.__version__
    out["torch_cuda_build"] = torch.version.cuda
    out["cuda_available"] = torch.cuda.is_available()
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        out["gpu"] = {
            "count": torch.cuda.device_count(),
            "name": p.name,
            "vram_total_gb": round(p.total_memory / 2**30, 1),
            "capability": f"{p.major}.{p.minor}",
        }
        try:
            a = torch.randn(1024, 1024, device="cuda", dtype=torch.float16)
            b = a @ a
            torch.cuda.synchronize()
            out["gpu_smoke_test"] = "ok " + str(b[0, 0].item())[:12]
        except Exception as e:
            out["gpu_smoke_test"] = "FAIL " + repr(e)
except Exception as e:
    out["torch_error"] = repr(e)

try:
    import transformers

    out["transformers"] = transformers.__version__
except Exception as e:
    out["transformers"] = "MISSING"

print(json.dumps(out, ensure_ascii=False, indent=2))
