from pathlib import Path
import json
import sys
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.pipeline.stage1_separate import analyze_stem_energy, normalize_input_audio
from backend.paths import resolve_runtime_paths


def test_normalize_mono_and_unicode_input(tmp_path: Path):
    src_dir = tmp_path / "中文 目录"
    src_dir.mkdir()
    src = src_dir / "周杰伦 - 测试 (Live).wav"
    sr = 22050
    t = np.linspace(0, 1.0, sr, endpoint=False)
    mono = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    sf.write(str(src), mono, sr)

    out_wav = tmp_path / "original.wav"
    paths = resolve_runtime_paths()
    dur = normalize_input_audio(src, out_wav, paths.ffmpeg_exe)
    assert out_wav.exists()
    data, out_sr = sf.read(str(out_wav), dtype="float32")
    assert out_sr == 44100
    assert data.ndim == 2 and data.shape[1] == 2
    assert 0.9 <= dur <= 1.1


def test_silent_stem_flagged(tmp_path: Path):
    sr = 44100
    silent = np.zeros((sr, 2), dtype=np.float32)
    p_silent = tmp_path / "silent.wav"
    sf.write(str(p_silent), silent, sr)
    info_s = analyze_stem_energy(p_silent)
    assert info_s["is_silent"] is True

    t = np.linspace(0, 1.0, sr, endpoint=False)
    loud = np.stack([0.25 * np.sin(2 * np.pi * 440 * t)] * 2, axis=-1).astype(np.float32)
    p_loud = tmp_path / "loud.wav"
    sf.write(str(p_loud), loud, sr)
    info_l = analyze_stem_energy(p_loud)
    assert info_l["is_silent"] is False
    assert info_l["rms_db"] > -20.0
