"""Stage 2 Worker: Vocal melody F0 extraction (torchfcpe) + vibrato-stable note segmentation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import librosa
import numpy as np
import pretty_midi
from scipy.ndimage import median_filter

from backend.models import RawNote


def segment_f0_to_notes(
    f0_hz: np.ndarray,
    rms_env: np.ndarray,
    hop_sec: float = 0.01,
    min_note_sec: float = 0.08,
    pitch_jump_semitones: float = 0.85,
) -> list[RawNote]:
    """Convert frame-level F0 (Hz, 0=unvoiced) + RMS envelope into clean, vibrato-smoothed vocal notes."""
    n_frames = min(len(f0_hz), len(rms_env))
    if n_frames == 0:
        return []
    f0 = np.asarray(f0_hz[:n_frames], dtype=np.float64)
    rms = np.asarray(rms_env[:n_frames], dtype=np.float64)
    rms_max = float(np.max(rms)) if np.max(rms) > 0 else 1.0
    voiced = (f0 > 65.0) & (f0 < 1400.0) & (rms > 0.04 * rms_max)

    midi_curve = np.zeros(n_frames, dtype=np.float64)
    midi_curve[voiced] = 69.0 + 12.0 * np.log2(f0[voiced] / 440.0)

    # Smooth vibrato (typical 5-7Hz vibrato spans ~150-200ms -> 15-frame median removes oscillation cleanly)
    smooth_midi = midi_curve.copy()
    if np.any(voiced):
        # Median filter only over voiced segments
        idx = np.where(voiced)[0]
        splits = np.where(np.diff(idx) > 3)[0] + 1
        for seg in np.split(idx, splits):
            if len(seg) >= 5:
                k = min(15, len(seg) if len(seg) % 2 == 1 else len(seg) - 1)
                smooth_midi[seg] = median_filter(midi_curve[seg], size=max(3, k))

    notes: list[RawNote] = []
    in_note = False
    start_i = 0
    cur_pitches: list[float] = []

    def flush(end_i: int):
        nonlocal in_note, cur_pitches
        if not in_note or not cur_pitches:
            in_note = False
            cur_pitches = []
            return
        dur = (end_i - start_i) * hop_sec
        if dur >= min_note_sec:
            med_p = int(round(float(np.median(cur_pitches))))
            if 40 <= med_p <= 90:
                seg_rms = float(np.mean(rms[start_i:end_i])) / max(rms_max, 1e-9)
                vel = int(np.clip(50 + 70 * seg_rms, 48, 120))
                notes.append(
                    RawNote(
                        start_sec=round(start_i * hop_sec, 4),
                        end_sec=round(end_i * hop_sec, 4),
                        pitch=med_p,
                        velocity=vel,
                    )
                )
        in_note = False
        cur_pitches = []

    for i in range(n_frames):
        if not voiced[i]:
            flush(i)
            continue
        p = smooth_midi[i]
        if not in_note:
            in_note = True
            start_i = i
            cur_pitches = [p]
        else:
            ref = float(np.median(cur_pitches[-15:]))
            if abs(p - ref) >= pitch_jump_semitones:
                flush(i)
                in_note = True
                start_i = i
                cur_pitches = [p]
            else:
                cur_pitches.append(p)
    flush(n_frames)
    return notes


def transcribe_vocals(wav_path: Path, out_json: Path, out_mid: Path, quality: str = "high", device: str = "cuda") -> list[RawNote]:
    import torch
    import torchfcpe

    use_device = "cuda" if (device == "cuda" and torch.cuda.is_available()) else "cpu"
    sr = 16000
    y, _ = librosa.load(str(wav_path), sr=sr, mono=True)
    if len(y) < sr * 0.2:
        notes: list[RawNote] = []
    else:
        hop_len = 160  # 10ms
        audio_t = torch.from_numpy(y).float().unsqueeze(0).unsqueeze(-1).to(use_device)
        model = torchfcpe.spawn_bundled_infer_model(device=use_device)
        with torch.no_grad():
            f0 = model.infer(
                audio_t,
                sr=sr,
                decoder_mode="local_argmax",
                threshold=0.006 if quality == "high" else 0.01,
                f0_min=75.0,
                f0_max=1100.0,
                interp_uv=False,
                output_interp_target_length=len(y) // hop_len,
            )
        f0_np = f0.squeeze().cpu().numpy()
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop_len)[0]
        notes = segment_f0_to_notes(f0_np, rms, hop_sec=hop_len / sr)

    out_json.write_text(json.dumps([n.model_dump() for n in notes], indent=2), encoding="utf-8")
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    inst = pretty_midi.Instrument(program=73, name="Vocals")
    for n in notes:
        inst.notes.append(pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=n.end_sec))
    pm.instruments.append(inst)
    pm.write(str(out_mid))
    return notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-mid", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    args = ap.parse_args()
    notes = transcribe_vocals(Path(args.wav), Path(args.out_json), Path(args.out_mid), args.quality, args.device)
    print(f"[WORKER VOCALS] {len(notes)} notes", flush=True)


if __name__ == "__main__":
    main()
