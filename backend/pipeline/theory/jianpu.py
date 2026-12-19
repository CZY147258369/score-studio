"""Movable-do numbered notation (简谱) pitch converter with octave dots above/below."""
from __future__ import annotations

_KEY_TONIC_PC: dict[str, int] = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}

# Chromatic offset from major tonic -> movable-do Jianpu symbol
_SEMITONE_TO_JIANPU = [
    "1", "#1", "2", "#2", "3", "4", "#4", "5", "#5", "6", "b7", "7",
]

DOT_ABOVE = "\u0307"  # combining dot above (高音点)
DOT_BELOW = "\u0323"  # combining dot below (低音点)


def _major_tonic_midi_center(key_name: str) -> int:
    """Return reference middle-register tonic MIDI note (around C4..B4) for movable-do."""
    parts = key_name.strip().split()
    tonic_str = parts[0] if parts else "C"
    mode = parts[1].lower() if len(parts) > 1 else "major"
    pc = _KEY_TONIC_PC.get(tonic_str, 0)
    if mode == "minor":
        # Relative major tonic is +3 semitones (A minor -> C major -> 6=la)
        pc = (pc + 3) % 12
    # Anchor C4 = 60 .. B4 = 71
    return 60 + pc


def pitch_to_jianpu(midi_pitch: int, key_name: str = "C major") -> str:
    """Convert MIDI pitch to movable-do Jianpu symbol (e.g. '1', '#4', '1̇', '5̣')."""
    ref_tonic = _major_tonic_midi_center(key_name)
    diff = midi_pitch - ref_tonic
    octave_shift, semitone = divmod(diff, 12)
    sym = _SEMITONE_TO_JIANPU[semitone]
    if octave_shift > 0:
        sym = sym + (DOT_ABOVE * min(octave_shift, 2))
    elif octave_shift < 0:
        sym = sym + (DOT_BELOW * min(-octave_shift, 2))
    return sym
