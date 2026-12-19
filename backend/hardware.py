"""Auto-detection of NVIDIA CUDA/NVENC, system RAM, and Windows built-in Edge/Chrome with safe CPU fallback.
IMPORTANT: Never imports torch directly in the caller process (probes CUDA in a short-lived subprocess)
so server.py stays ultra-lightweight (< 80 MB RAM).
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
from pathlib import Path

from backend.models import HardwareProfile


class _MEMORYSTATUSEX(ctypes.Structure):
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


def get_memory_gb() -> tuple[float, float]:
    """Return (total_ram_gb, available_ram_gb)."""
    if os.name == "nt":
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return (
                round(stat.ullTotalPhys / (1024 ** 3), 2),
                round(stat.ullAvailPhys / (1024 ** 3), 2),
            )
    return 16.0, 4.0


def get_available_ram_gb() -> float:
    return get_memory_gb()[1]


def find_browser_executable() -> Path | None:
    """Locate Windows built-in Microsoft Edge (preferred) or Chrome fallback."""
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / r"Microsoft\Edge\Application\msedge.exe",
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / r"Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def _probe_cuda_subprocess(python_exe: Path) -> tuple[bool, str, str]:
    """Probe CUDA availability in an isolated subprocess so server.py never loads torch."""
    code = (
        "import json, torch; "
        "ok = bool(torch.cuda.is_available()); "
        "name = torch.cuda.get_device_name(0) if ok else ''; "
        "print(json.dumps({'ok': ok, 'name': name}))"
    )
    env = dict(os.environ)
    env["PYTHONNOUSERSITE"] = "1"
    try:
        r = subprocess.run([str(python_exe), "-c", code], capture_output=True, text=True, env=env, timeout=25)
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip().splitlines()[-1])
            if data.get("ok"):
                return True, str(data.get("name", "NVIDIA GPU")), "GPU 加速已启用"
            return False, "", "未检测到可用 CUDA 显卡（或 N 卡驱动低于 572），已自动切换 CPU 兼容模式"
    except Exception as e:
        return False, "", f"CUDA 探测回退 CPU 模式（{e}）"
    return False, "", "已自动切换 CPU 兼容模式"


def _probe_nvenc(ffmpeg_exe: Path) -> bool:
    if not ffmpeg_exe.is_file():
        return False
    try:
        r = subprocess.run(
            [
                str(ffmpeg_exe), "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05",
                "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=12,
        )
        return r.returncode == 0
    except Exception:
        return False


def detect_hardware(ffmpeg_exe: Path, python_exe: Path, force_cpu: bool = False) -> HardwareProfile:
    total_gb, free_gb = get_memory_gb()
    browser = find_browser_executable()
    env_force = os.environ.get("SCORE_STUDIO_FORCE_CPU", "").strip() in ("1", "true", "True")
    if force_cpu or env_force:
        return HardwareProfile(
            device="cpu",
            cuda_available=False,
            gpu_name="",
            driver_note="已启用 CPU 兼容模式（推荐优先使用极速预览档）",
            nvenc_available=False,
            video_encoder="libx264",
            browser_exe=str(browser) if browser else None,
            ram_total_gb=total_gb,
            ram_free_gb=free_gb,
        )
    cuda_ok, gpu_name, note = _probe_cuda_subprocess(python_exe)
    nvenc_ok = _probe_nvenc(ffmpeg_exe) if cuda_ok else False
    return HardwareProfile(
        device="cuda" if cuda_ok else "cpu",
        cuda_available=cuda_ok,
        gpu_name=gpu_name,
        driver_note=note,
        nvenc_available=nvenc_ok,
        video_encoder="h264_nvenc" if nvenc_ok else "libx264",
        browser_exe=str(browser) if browser else None,
        ram_total_gb=total_gb,
        ram_free_gb=free_gb,
    )
