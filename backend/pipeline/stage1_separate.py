"""Stage 1: Audio normalization + strict serial multi-stem separation (BS-RoFormer + htdemucs_6s).
Runs as an isolated short-lived subprocess so 16 GB RAM & VRAM are 100% reclaimed on exit.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from backend.paths import get_safe_cli_path, resolve_runtime_paths

SILENT_RMS_DB = -42.0


def normalize_input_audio(input_audio: Path, output_wav: Path, ffmpeg_exe: Path) -> float:
    """Convert arbitrary MP3/WAV/FLAC/M4A/OGG (including Chinese/space paths) to 44.1kHz stereo PCM_16 WAV."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(input_audio),
        "-vn", "-ar", "44100", "-ac", "2", "-sample_fmt", "s16",
        str(output_wav),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not output_wav.exists():
        raise RuntimeError(f"音频解码失败: {r.stderr[-300:]}")
    info = sf.info(str(output_wav))
    return float(info.duration)


def analyze_stem_energy(wav_path: Path, silent_threshold_db: float = SILENT_RMS_DB) -> dict:
    data, _ = sf.read(str(wav_path), dtype="float32")
    rms = float(np.sqrt(np.mean(data ** 2))) if data.size else 0.0
    peak = float(np.max(np.abs(data))) if data.size else 0.0
    rms_db = 20.0 * math.log10(rms + 1e-9)
    return {
        "rms_db": round(rms_db, 2),
        "peak": round(peak, 4),
        "is_silent": bool(rms_db < silent_threshold_db),
    }


def _run_bs_roformer(orig_wav: Path, out_dir: Path, sep_models_dir: Path) -> tuple[Path, Path] | None:
    """Run BS-RoFormer for crisp vocal/instrumental split; returns (vocals_wav, inst_wav) or None if checkpoint absent."""
    ckpt = sep_models_dir / "model_bs_roformer_ep_317_sdr_12.9755.ckpt"
    if not ckpt.exists():
        return None
    tmp_dir = out_dir / "_roformer_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    from audio_separator.separator import Separator

    sep = Separator(
        model_file_dir=str(sep_models_dir),
        output_dir=str(tmp_dir),
        output_format="WAV",
    )
    sep.load_model(ckpt.name)
    out_files = sep.separate(str(orig_wav))
    del sep
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass

    vocals_f = None
    inst_f = None
    for f in out_files:
        p = Path(f) if Path(f).is_absolute() else tmp_dir / f
        low = p.name.lower()
        if "vocal" in low:
            vocals_f = p
        elif "instrum" in low or "no_vocal" in low:
            inst_f = p
    if vocals_f and inst_f and vocals_f.exists() and inst_f.exists():
        v_dst = out_dir / "roformer_vocals.wav"
        i_dst = out_dir / "roformer_inst.wav"
        shutil.move(str(vocals_f), str(v_dst))
        shutil.move(str(inst_f), str(i_dst))
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return v_dst, i_dst
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return None


def _run_htdemucs_6s(input_wav: Path, stems_dir: Path, device: str) -> dict[str, Path]:
    import librosa
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    use_device = "cuda" if (device == "cuda" and torch.cuda.is_available()) else "cpu"
    model = get_model("htdemucs_6s")
    model.to(use_device)
    model.eval()

    audio, sr = sf.read(str(input_wav), dtype="float32")
    if audio.ndim == 1:
        audio = np.stack([audio, audio], axis=-1)
    if sr != model.samplerate:
        audio = np.stack(
            [librosa.resample(audio[:, c], orig_sr=sr, target_sr=model.samplerate) for c in range(2)],
            axis=-1,
        )
        sr = model.samplerate

    wav_t = torch.from_numpy(audio.T).unsqueeze(0).to(use_device)
    # Chunked split=True keeps peak VRAM/RAM bounded on 16 GB machines
    with torch.no_grad():
        sources = apply_model(model, wav_t, shifts=1, split=True, overlap=0.25, progress=False)[0]
    sources_np = sources.cpu().numpy()
    out_map: dict[str, Path] = {}
    for idx, name in enumerate(list(model.sources)):
        dst = stems_dir / f"{name}.wav"
        sf.write(str(dst), sources_np[idx].T, sr, subtype="PCM_16")
        out_map[name] = dst

    del model, wav_t, sources, sources_np
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return out_map


def run_stage1(input_audio: Path, job_dir: Path, quality: str = "high", device: str = "cuda") -> dict:
    paths = resolve_runtime_paths()
    audio_dir = job_dir / "audio"
    stems_dir = job_dir / "stems"
    audio_dir.mkdir(parents=True, exist_ok=True)
    stems_dir.mkdir(parents=True, exist_ok=True)

    orig_wav = audio_dir / "original.wav"
    duration_sec = normalize_input_audio(input_audio, orig_wav, paths.ffmpeg_exe)

    roformer_vocals: Path | None = None
    demucs_input = orig_wav
    if quality == "high":
        try:
            res = _run_bs_roformer(orig_wav, stems_dir, paths.separation_models_dir)
            if res is not None:
                roformer_vocals, demucs_input = res
        except Exception as e:
            print(f"[STAGE1 WARN] BS-RoFormer fallback to htdemucs_6s: {e}", flush=True)

    _run_htdemucs_6s(demucs_input, stems_dir, device=device)

    # In High mode, replace htdemucs_6s vocals with cleaner BS-RoFormer vocals
    if roformer_vocals and roformer_vocals.exists():
        shutil.move(str(roformer_vocals), str(stems_dir / "vocals.wav"))
    if demucs_input != orig_wav and demucs_input.exists():
        demucs_input.unlink(missing_ok=True)

    stem_names = ["vocals", "drums", "bass", "guitar", "piano", "other"]
    stems_info = {}
    for s in stem_names:
        p = stems_dir / f"{s}.wav"
        if p.exists():
            stems_info[s] = analyze_stem_energy(p)
        else:
            stems_info[s] = {"rms_db": -96.0, "peak": 0.0, "is_silent": True}

    manifest = {
        "duration_sec": round(duration_sec, 3),
        "sample_rate": 44100,
        "quality": quality,
        "stems": stems_info,
    }
    (stems_dir / "stems_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[STAGE1 OK] duration={duration_sec:.1f}s stems={stems_info}", flush=True)
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    args = ap.parse_args()
    run_stage1(Path(args.input), Path(args.job_dir), quality=args.quality, device=args.device)


if __name__ == "__main__":
    main()
