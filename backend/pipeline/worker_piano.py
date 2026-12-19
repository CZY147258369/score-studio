"""Stage 2 Worker: Piano/Keys transcription (Transkun in High mode, Basic Pitch ONNX in Fast mode)."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pretty_midi

from backend.models import RawNote


def _save_notes(notes: list[RawNote], out_json: Path, out_mid: Path) -> None:
    out_json.write_text(json.dumps([n.model_dump() for n in notes], indent=2), encoding="utf-8")
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    inst = pretty_midi.Instrument(program=0, name="Piano")
    for n in notes:
        inst.notes.append(pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=n.end_sec))
    pm.instruments.append(inst)
    pm.write(str(out_mid))


def transcribe_piano(wav_path: Path, out_json: Path, out_mid: Path, quality: str = "high", device: str = "cuda") -> list[RawNote]:
    if quality == "high":
        tmp_mid = out_mid.with_suffix(".transkun.mid")
        r = subprocess.run(
            [sys.executable, "-m", "transkun.transcribe", str(wav_path), str(tmp_mid), "--device", device],
            capture_output=True, text=True,
        )
        if r.returncode == 0 and tmp_mid.exists():
            pm = pretty_midi.PrettyMIDI(str(tmp_mid))
            notes = [
                RawNote(
                    start_sec=round(float(n.start), 4),
                    end_sec=round(float(n.end), 4),
                    pitch=int(n.pitch),
                    velocity=max(24, min(124, int(n.velocity))),
                )
                for inst in pm.instruments
                for n in inst.notes
                if n.end - n.start >= 0.045
            ]
            notes.sort(key=lambda x: (x.start_sec, x.pitch))
            tmp_mid.unlink(missing_ok=True)
            _save_notes(notes, out_json, out_mid)
            return notes

    # Fast mode or fallback: Basic Pitch ONNX
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    onnx_model = str(Path(str(ICASSP_2022_MODEL_PATH)).with_suffix(".onnx"))
    _, midi_data, _ = predict(
        str(wav_path),
        model_or_model_path=onnx_model,
        onset_threshold=0.45,
        frame_threshold=0.30,
        minimum_note_length=60.0,
        minimum_frequency=27.5,
        maximum_frequency=4186.0,
        melodia_trick=True,
    )
    notes = [
        RawNote(
            start_sec=round(float(n.start), 4),
            end_sec=round(float(n.end), 4),
            pitch=int(n.pitch),
            velocity=max(24, min(124, int(n.velocity))),
        )
        for inst in midi_data.instruments
        for n in inst.notes
        if n.end - n.start >= 0.055 and n.velocity >= 24
    ]
    notes.sort(key=lambda x: (x.start_sec, x.pitch))
    _save_notes(notes, out_json, out_mid)
    return notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-mid", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    args = ap.parse_args()
    notes = transcribe_piano(Path(args.wav), Path(args.out_json), Path(args.out_mid), args.quality, args.device)
    print(f"[WORKER PIANO] {len(notes)} notes", flush=True)


if __name__ == "__main__":
    main()
