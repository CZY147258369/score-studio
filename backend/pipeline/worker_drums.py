"""Stage 2 Worker: Multi-band drum/percussion onset & piece classifier -> GM Channel 10 MIDI."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import librosa
import numpy as np
import pretty_midi
from scipy.signal import butter, sosfiltfilt

from backend.models import RawNote

GM_DRUM_NAMES = {
    36: "kick",
    38: "snare",
    42: "closed_hihat",
    46: "open_hihat",
    45: "tom",
    49: "crash",
    51: "ride",
}


def transcribe_drums_audio(wav_path: Path, quality: str = "high") -> list[RawNote]:
    y, sr = librosa.load(str(wav_path), sr=44100, mono=True)
    if len(y) == 0:
        return []
    rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(y ** 2))) + 1e-9)
    if rms_db < -42.0:
        return []

    def band(sig: np.ndarray, lo: float, hi: float) -> np.ndarray:
        sos = butter(4, [lo / (sr / 2), hi / (sr / 2)], btype="band", output="sos")
        return sosfiltfilt(sos, sig)

    def detect(sig: np.ndarray, delta: float, wait: int):
        env = librosa.onset.onset_strength(y=sig, sr=sr, hop_length=256)
        peaks = librosa.onset.onset_detect(
            onset_envelope=env, sr=sr, hop_length=256, backtrack=False,
            pre_max=3, post_max=3, pre_avg=5, post_avg=5, delta=delta, wait=wait,
        )
        times = librosa.frames_to_time(peaks, sr=sr, hop_length=256)
        strengths = env[peaks] if len(peaks) else np.array([])
        return times, strengths

    notes: list[RawNote] = []

    # 1. Kick (35-130 Hz) vs Tom (130-260 Hz)
    y_kick = band(y, 35, 130)
    y_tom = band(y, 130, 260)
    tk, sk = detect(y_kick, delta=0.28 if quality == "high" else 0.35, wait=10)
    sk_max = float(np.max(sk)) if len(sk) else 1.0
    for t, s in zip(tk, sk):
        vel = int(np.clip(55 + 65 * (s / max(sk_max, 1e-6)), 48, 122))
        notes.append(RawNote(start_sec=round(float(t), 4), end_sec=round(float(t + 0.14), 4), pitch=36, velocity=vel, drum_piece="kick"))

    if quality == "high":
        tt, st = detect(y_tom, delta=0.45, wait=12)
        st_max = float(np.max(st)) if len(st) else 1.0
        for t, s in zip(tt, st):
            if s < 0.45 * st_max:
                continue
            # Skip if coinciding with strong kick
            if any(abs(t - n.start_sec) < 0.04 and n.pitch == 36 for n in notes):
                continue
            vel = int(np.clip(50 + 60 * (s / max(st_max, 1e-6)), 45, 112))
            notes.append(RawNote(start_sec=round(float(t), 4), end_sec=round(float(t + 0.16), 4), pitch=45, velocity=vel, drum_piece="tom"))

    # 2. Snare (200-2200 Hz)
    y_snare = band(y, 200, 2200)
    ts, ss = detect(y_snare, delta=0.35 if quality == "high" else 0.42, wait=10)
    ss_max = float(np.max(ss)) if len(ss) else 1.0
    for t, s in zip(ts, ss):
        if s < 0.25 * ss_max:
            continue
        vel = int(np.clip(50 + 68 * (s / max(ss_max, 1e-6)), 45, 120))
        notes.append(RawNote(start_sec=round(float(t), 4), end_sec=round(float(t + 0.12), 4), pitch=38, velocity=vel, drum_piece="snare"))

    # 3. High-frequency Cymbals & Hi-Hats (4500-15000 Hz)
    y_hi = band(y, 4500, 15000)
    th, sh = detect(y_hi, delta=0.30 if quality == "high" else 0.40, wait=8)
    sh_max = float(np.max(sh)) if len(sh) else 1.0
    for t, s in zip(th, sh):
        if s < 0.22 * sh_max:
            continue
        i0 = int(t * sr)
        tail_early = float(np.sqrt(np.mean(y_hi[i0 : i0 + int(0.05 * sr)] ** 2))) + 1e-9
        tail_late = float(np.sqrt(np.mean(y_hi[i0 + int(0.08 * sr) : i0 + int(0.22 * sr)] ** 2))) + 1e-9
        sustain_ratio = tail_late / tail_early
        rel = s / max(sh_max, 1e-6)
        if sustain_ratio > 0.48 and rel > 0.65:
            pitch, piece = 49, "crash"
        elif quality == "high" and sustain_ratio > 0.42:
            pitch, piece = (46, "open_hihat") if rel < 0.65 else (51, "ride")
        else:
            pitch, piece = 42, "closed_hihat"
        vel = int(np.clip(44 + 66 * rel, 40, 114))
        notes.append(RawNote(start_sec=round(float(t), 4), end_sec=round(float(t + 0.10), 4), pitch=pitch, velocity=vel, drum_piece=piece))

    notes.sort(key=lambda x: (x.start_sec, x.pitch))
    return notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-mid", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    args = ap.parse_args()
    notes = transcribe_drums_audio(Path(args.wav), quality=args.quality)
    Path(args.out_json).write_text(json.dumps([n.model_dump() for n in notes], indent=2), encoding="utf-8")
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    inst = pretty_midi.Instrument(program=0, is_drum=True, name="Drums")
    for n in notes:
        inst.notes.append(pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=n.end_sec))
    pm.instruments.append(inst)
    pm.write(args.out_mid)
    print(f"[WORKER DRUMS] {len(notes)} hits", flush=True)


if __name__ == "__main__":
    main()
