from pathlib import Path
import json
import math
import sys
import time
import numpy as np
import pretty_midi
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.pipeline.stage5_synth import run_stage5, rerender_vocal_voice


def _setup_mock_job(job_dir: Path):
    (job_dir / "audio").mkdir(parents=True)
    (job_dir / "scores").mkdir(parents=True)
    sr = 44100
    t = np.linspace(0, 3.0, sr * 3, endpoint=False)
    orig = np.stack([0.22 * np.sin(2 * np.pi * 440 * t)] * 2, axis=-1).astype(np.float32)
    sf.write(str(job_dir / "audio" / "original.wav"), orig, sr, subtype="PCM_16")

    def mk_mid(path: Path, prog: int, pitches: list[int], is_drum: bool = False):
        pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
        inst = pretty_midi.Instrument(program=prog, is_drum=is_drum)
        for i, p in enumerate(pitches):
            inst.notes.append(pretty_midi.Note(velocity=95, pitch=p, start=i * 0.5, end=i * 0.5 + 0.45))
        pm.instruments.append(inst)
        pm.write(str(path))

    mk_mid(job_dir / "scores" / "piano.mid", 0, [60, 64, 67, 72])
    mk_mid(job_dir / "scores" / "vocals.mid", 73, [64, 67, 69, 72])
    mk_mid(job_dir / "scores" / "drums.mid", 0, [36, 38, 42, 36], is_drum=True)
    (job_dir / "scores" / "timeline.json").write_text(
        json.dumps({"title": "test", "duration_sec": 3.0, "bpm": 120.0, "key_name": "C major", "time_sig": "4/4", "tracks": ["vocals", "piano", "drums"], "notes": []}),
        encoding="utf-8",
    )


def test_synth_full_render_and_vocal_voice_switch(tmp_path: Path):
    _setup_mock_job(tmp_path)
    res = run_stage5(tmp_path, vocal_voice="flute")
    synth_dir = tmp_path / "synth"
    for fn in ("piano.wav", "vocals_flute.wav", "drums.wav", "synth_mix.wav", "original_norm.wav"):
        p = synth_dir / fn
        assert p.exists(), f"Missing {fn}"
        a, sr = sf.read(str(p), dtype="float32")
        assert sr == 44100
        rms_db = 20 * math.log10(float(np.sqrt(np.mean(a ** 2))) + 1e-9)
        peak = float(np.max(np.abs(a)))
        assert rms_db > -45.0, f"{fn} too quiet: {rms_db}"
        assert peak <= 0.995, f"{fn} clipped: {peak}"
    assert abs(res["mix_rms_db"] - res["orig_rms_db"]) <= 6.0

    t0 = time.time()
    v_wav = rerender_vocal_voice(tmp_path, "violin")
    dt = time.time() - t0
    assert v_wav.exists() and dt < 10.0
