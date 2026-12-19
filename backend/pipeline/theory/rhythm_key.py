"""Global tempo/key estimation (Krumhansl-Schmuckler), 16th-note quantization, and ghost note cleanup."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from backend.models import RawNote, TrackName

# Krumhansl-Schmuckler pitch-class profiles
_MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_PC_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

KEY_TO_FIFTHS: dict[str, int] = {
    "C major": 0, "G major": 1, "D major": 2, "A major": 3, "E major": 4, "B major": 5, "F# major": 6,
    "F major": -1, "Bb major": -2, "Eb major": -3, "Ab major": -4, "C# major": -5,
    "A minor": 0, "E minor": 1, "B minor": 2, "F# minor": 3, "C# minor": 4, "Ab minor": 5,
    "D minor": -1, "G minor": -2, "C minor": -3, "F minor": -4, "Bb minor": -5, "Eb minor": -6,
}


def estimate_key_from_notes(raw_notes: dict[TrackName, list[RawNote]]) -> str:
    hist = np.zeros(12, dtype=np.float64)
    for track, notes in raw_notes.items():
        if track == "drums":
            continue
        weight = 1.5 if track in ("piano", "guitar", "bass") else 1.0
        for n in notes:
            dur = max(0.05, n.end_sec - n.start_sec)
            hist[n.pitch % 12] += dur * weight
    if hist.sum() <= 0:
        return "C major"
    best_corr = -1e9
    best_key = "C major"
    for shift in range(12):
        rot = np.roll(hist, -shift)
        c_maj = float(np.corrcoef(rot, _MAJOR_PROFILE)[0, 1])
        if c_maj > best_corr:
            best_corr = c_maj
            best_key = f"{_PC_NAMES[shift]} major"
        c_min = float(np.corrcoef(rot, _MINOR_PROFILE)[0, 1])
        if c_min > best_corr:
            best_corr = c_min
            best_key = f"{_PC_NAMES[shift]} minor"
    return best_key


def estimate_bpm_and_key(original_wav: Path, raw_notes: dict[TrackName, list[RawNote]]) -> tuple[float, str, str]:
    import librosa

    y, sr = librosa.load(str(original_wav), sr=22050, mono=True, duration=120.0)
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0]) if tempo is not None else 120.0
    if not (45.0 <= bpm <= 210.0):
        bpm = 120.0
    bpm = round(bpm, 1)
    key_name = estimate_key_from_notes(raw_notes)
    return bpm, key_name, "4/4"


def quantize_to_grid(sec: float, bpm: float, grid_div: int = 4) -> float:
    """Snap seconds to nearest beat subdivision (grid_div=4 -> 16th note = 0.25 beat)."""
    beats = sec * (bpm / 60.0)
    return round(beats * grid_div) / grid_div
