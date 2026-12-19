"""Portable path resolution, offline environment isolation, and Windows Unicode-safe CLI helpers."""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimePaths:
    bundle_root: Path
    app_dir: Path
    web_dist_dir: Path
    runtime_dir: Path
    python_exe: Path
    bin_dir: Path
    ffmpeg_exe: Path
    ffprobe_exe: Path
    fluidsynth_exe: Path
    musescore_exe: Path
    models_dir: Path
    separation_models_dir: Path
    transcription_models_dir: Path
    lyrics_models_dir: Path
    hf_cache_dir: Path
    soundfonts_dir: Path
    workspace_dir: Path
    logs_dir: Path


def _find_bundle_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    env_root = os.environ.get("SCORE_STUDIO_ROOT")
    if env_root:
        return Path(env_root).resolve()
    # Check if running from packaged bundle: <root>/app/backend/paths.py
    here = Path(__file__).resolve()
    cand_packaged = here.parents[2]
    if (cand_packaged / "runtime" / "python" / "python.exe").exists():
        return cand_packaged
    # Dev layout: D:\ai\score-studio\backend\paths.py -> dist\AI扒谱工作室
    cand_dev = here.parents[1] / "dist" / "AI扒谱工作室"
    if (cand_dev / "runtime" / "python" / "python.exe").exists():
        return cand_dev
    return cand_packaged


def resolve_runtime_paths(bundle_root: Path | None = None) -> RuntimePaths:
    root = _find_bundle_root(bundle_root)
    runtime_dir = root / "runtime"
    bin_dir = runtime_dir / "bin"
    models_dir = root / "models"
    return RuntimePaths(
        bundle_root=root,
        app_dir=root / "app",
        web_dist_dir=root / "app" / "web_dist",
        runtime_dir=runtime_dir,
        python_exe=runtime_dir / "python" / "python.exe",
        bin_dir=bin_dir,
        ffmpeg_exe=bin_dir / "ffmpeg.exe",
        ffprobe_exe=bin_dir / "ffprobe.exe",
        fluidsynth_exe=bin_dir / "fluidsynth.exe",
        musescore_exe=runtime_dir / "musescore" / "bin" / "MuseScore4.exe",
        models_dir=models_dir,
        separation_models_dir=models_dir / "separation",
        transcription_models_dir=models_dir / "transcription",
        lyrics_models_dir=models_dir / "lyrics",
        hf_cache_dir=models_dir / "hf_cache",
        soundfonts_dir=root / "assets" / "soundfonts",
        workspace_dir=root / "workspace",
        logs_dir=root / "logs",
    )


def build_offline_env(paths: RuntimePaths, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Construct a clean offline environment pointing all caches strictly inside the portable bundle."""
    env = dict(os.environ)
    for proxy_key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(proxy_key, None)
    # Prepend portable bin, python, and torch\lib (for ctranslate2/onnxruntime cublas64_12.dll) to PATH
    existing_path = env.get("PATH", "")
    torch_lib = paths.runtime_dir / "python" / "Lib" / "site-packages" / "torch" / "lib"
    env["PATH"] = f"{paths.bin_dir};{paths.runtime_dir / 'python'};{torch_lib};{existing_path}"
    env["SCORE_STUDIO_ROOT"] = str(paths.bundle_root)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["HF_HOME"] = str(paths.hf_cache_dir)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    env["TORCH_HOME"] = str(paths.separation_models_dir)
    env["AUDIO_SEPARATOR_MODEL_DIR"] = str(paths.separation_models_dir)
    env["XDG_CACHE_HOME"] = str(paths.models_dir / "_xdg_cache")
    if extra:
        env.update(extra)
    return env


def get_safe_cli_path(path: Path | str) -> str:
    """Return a Windows 8.3 short path when available so legacy C/C++ CLIs never choke on Chinese/spaces."""
    p = Path(path).resolve()
    raw = str(p)
    if os.name != "nt":
        return raw
    try:
        if p.exists():
            buf = ctypes.create_unicode_buffer(4096)
            res = ctypes.windll.kernel32.GetShortPathNameW(raw, buf, len(buf))
            if res > 0 and buf.value:
                return buf.value
        elif p.parent.exists():
            buf = ctypes.create_unicode_buffer(4096)
            res = ctypes.windll.kernel32.GetShortPathNameW(str(p.parent), buf, len(buf))
            if res > 0 and buf.value:
                return str(Path(buf.value) / p.name)
    except Exception:
        pass
    return raw
