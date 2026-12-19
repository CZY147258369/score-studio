from pathlib import Path
import json
import sys
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.pipeline.worker_vocals import segment_f0_to_notes
from backend.pipeline.worker_drums import transcribe_drums_audio
from backend.pipeline.stage2_transcribe import should_skip_stem


def test_skip_silent_stem():
    manifest = {"stems": {"drums": {"rms_db": -72.0, "is_silent": True}, "piano": {"rms_db": -18.0, "is_silent": False}}}
    assert should_skip_stem(manifest, "drums") is True
    assert should_skip_stem(manifest, "piano") is False


def test_worker_vocals_vibrato_stability():
    # Simulate 1.5s sustained A4 (440Hz, MIDI 69) with +/-35 cents 5.5Hz vibrato
    hop_sec = 0.01
    n = 150
    t = np.arange(n) * hop_sec
    f0 = 440.0 * (2.0 ** (0.35 * np.sin(2 * np.pi * 5.5 * t) / 12.0))
    rms = np.ones(n, dtype=np.float32) * 0.2
    notes = segment_f0_to_notes(f0, rms, hop_sec=hop_sec)
    assert 1 <= len(notes) <= 2
    assert notes[0].pitch == 69
    assert notes[0].end_sec - notes[0].start_sec >= 1.2


def test_worker_drums_gm_mapping(tmp_path: Path):
    sr = 44100
    y = np.zeros(sr * 3, dtype=np.float32)
    # 0.5s: kick (65Hz decaying burst)
    tk = np.linspace(0, 0.12, int(0.12 * sr), endpoint=False)
    y[int(0.5 * sr) : int(0.5 * sr) + len(tk)] += 0.9 * np.sin(2 * np.pi * 65 * tk) * np.exp(-tk * 25)
    # 1.5s: snare (bandpass noise burst + 220Hz body)
    rng = np.random.default_rng(42)
    ts = np.linspace(0, 0.10, int(0.10 * sr), endpoint=False)
    snare = (0.5 * np.sin(2 * np.pi * 220 * ts) + 0.5 * rng.normal(0, 0.4, len(ts))) * np.exp(-ts * 30)
    y[int(1.5 * sr) : int(1.5 * sr) + len(ts)] += snare
    # 2.5s: hi-hat (high-freq crisp burst)
    th = np.linspace(0, 0.05, int(0.05 * sr), endpoint=False)
    hihat = 0.7 * np.sin(2 * np.pi * 8500 * th) * np.exp(-th * 60)
    y[int(2.5 * sr) : int(2.5 * sr) + len(th)] += hihat

    wav = tmp_path / "drums.wav"
    sf.write(str(wav), y, sr)
    notes = transcribe_drums_audio(wav, quality="high")
    pitches = {n.pitch for n in notes}
    assert 36 in pitches  # Kick
    assert 38 in pitches  # Snare
    assert (42 in pitches) or (46 in pitches) or (49 in pitches)  # Hi-hat / cymbal
