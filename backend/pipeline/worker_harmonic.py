"""Stage 2 Worker: Guitar, Bass, and Other harmonic transcription via Basic Pitch ONNX
with instrument-specific pitch ranges, thresholds, and monophonic bass F0 octave correction.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import librosa
import numpy as np
import pretty_midi

from backend.models import RawNote

TRACK_PROFILES = {
    "guitar": {"program": 25, "min_f": 82.4, "max_f": 1397.0, "lo": 40, "hi": 88, "onset": 0.45, "frame": 0.30, "min_ms": 65.0},
    "bass": {"program": 33, "min_f": 38.0, "max_f": 280.0, "lo": 28, "hi": 60, "onset": 0.42, "frame": 0.28, "min_ms": 75.0},
    "other": {"program": 48, "min_f": 55.0, "max_f": 2400.0, "lo": 36, "hi": 96, "onset": 0.42, "frame": 0.28, "min_ms": 65.0},
}


def _refine_bass_monophonic(wav_path: Path, notes: list[RawNote]) -> list[RawNote]:
    """Suppress octave-up harmonic hallucinations on bass using low-pass YIN F0 check and monophonic overlap trim."""
    if not notes:
        return notes
    y, sr = librosa.load(str(wav_path), sr=22050, mono=True)
    refined: list[RawNote] = []
    for n in sorted(notes, key=lambda x: (x.start_sec, -x.velocity)):
        i0 = max(0, int(n.start_sec * sr))
        i1 = min(len(y), int(n.end_sec * sr))
        pitch = n.pitch
        if i1 - i0 >= 1024:
            f0 = librosa.yin(y[i0:i1], fmin=36.0, fmax=250.0, sr=sr)
            med_f0 = float(np.median(f0[np.isfinite(f0)])) if np.any(np.isfinite(f0)) else 0.0
            if 36.0 <= med_f0 <= 250.0:
                yin_midi = int(round(librosa.hz_to_midi(med_f0)))
                # If Basic Pitch jumped an octave above fundamental, snap down
                if abs((pitch - 12) - yin_midi) <= 1 and pitch - 12 >= 28:
                    pitch -= 12
        # Trim previous note if overlapping (bass is primarily monophonic)
        if refined and n.start_sec < refined[-1].end_sec:
            if n.start_sec - refined[-1].start_sec < 0.05:
                continue
            refined[-1].end_sec = round(max(refined[-1].start_sec + 0.05, n.start_sec - 0.01), 4)
        refined.append(RawNote(start_sec=n.start_sec, end_sec=n.end_sec, pitch=pitch, velocity=n.velocity))
    return refined


def transcribe_harmonic(wav_path: Path, track: str, out_json: Path, out_mid: Path, quality: str = "high") -> list[RawNote]:
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    prof = TRACK_PROFILES[track]
    onset_t = prof["onset"] + (0.05 if quality == "fast" else 0.0)
    frame_t = prof["frame"] + (0.04 if quality == "fast" else 0.0)
    onnx_model = str(Path(str(ICASSP_2022_MODEL_PATH)).with_suffix(".onnx"))

    _, midi_data, _ = predict(
        str(wav_path),
        model_or_model_path=onnx_model,
        onset_threshold=onset_t,
        frame_threshold=frame_t,
        minimum_note_length=prof["min_ms"],
        minimum_frequency=prof["min_f"],
        maximum_frequency=prof["max_f"],
        melodia_trick=True,
    )

    notes: list[RawNote] = []
    for inst in midi_data.instruments:
        for n in inst.notes:
            if n.end - n.start >= prof["min_ms"] / 1000.0 and n.velocity >= 24:
                p = int(n.pitch)
                if prof["lo"] <= p <= prof["hi"]:
                    notes.append(
                        RawNote(
                            start_sec=round(float(n.start), 4),
                            end_sec=round(float(n.end), 4),
                            pitch=p,
                            velocity=max(28, min(124, int(n.velocity))),
                        )
                    )
    notes.sort(key=lambda x: (x.start_sec, x.pitch))
    if track == "bass" and quality == "high":
        notes = _refine_bass_monophonic(wav_path, notes)

    out_json.write_text(json.dumps([n.model_dump() for n in notes], indent=2), encoding="utf-8")
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    inst = pretty_midi.Instrument(program=prof["program"], name=track.capitalize())
    for n in notes:
        inst.notes.append(pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=n.end_sec))
    pm.instruments.append(inst)
    pm.write(str(out_mid))
    return notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--track", choices=["guitar", "bass", "other"], required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-mid", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    args = ap.parse_args()
    notes = transcribe_harmonic(Path(args.wav), args.track, Path(args.out_json), Path(args.out_mid), args.quality)
    print(f"[WORKER {args.track.upper()}] {len(notes)} notes", flush=True)


if __name__ == "__main__":
    main()
