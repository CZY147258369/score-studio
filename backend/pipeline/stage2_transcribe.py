"""Stage 2 Dispatcher: Runs one isolated short-lived subprocess per non-silent instrument sequentially
so two AI transcription models are NEVER simultaneously resident in RAM or VRAM.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pretty_midi


def should_skip_stem(manifest: dict, track: str) -> bool:
    info = (manifest.get("stems") or {}).get(track) or {}
    return bool(info.get("is_silent", True))


def _write_empty(out_json: Path, out_mid: Path, is_drum: bool = False) -> None:
    out_json.write_text("[]", encoding="utf-8")
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    pm.instruments.append(pretty_midi.Instrument(program=0, is_drum=is_drum))
    pm.write(str(out_mid))


def run_stage2(job_dir: Path, quality: str = "high", device: str = "cuda") -> dict[str, int]:
    stems_dir = job_dir / "stems"
    raw_dir = job_dir / "raw_notes"
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((stems_dir / "stems_manifest.json").read_text(encoding="utf-8"))

    counts: dict[str, int] = {}
    tracks = ["piano", "guitar", "bass", "other", "vocals", "drums"]
    for track in tracks:
        wav = stems_dir / f"{track}.wav"
        out_json = raw_dir / f"{track}.json"
        out_mid = raw_dir / f"{track}.mid"
        if not wav.exists() or should_skip_stem(manifest, track):
            _write_empty(out_json, out_mid, is_drum=(track == "drums"))
            counts[track] = 0
            print(f"[STAGE2 SKIP] {track} (silent)", flush=True)
            continue

        if track == "piano":
            cmd = [sys.executable, "-m", "backend.pipeline.worker_piano", "--wav", str(wav), "--out-json", str(out_json), "--out-mid", str(out_mid), "--quality", quality, "--device", device]
        elif track in ("guitar", "bass", "other"):
            cmd = [sys.executable, "-m", "backend.pipeline.worker_harmonic", "--wav", str(wav), "--track", track, "--out-json", str(out_json), "--out-mid", str(out_mid), "--quality", quality]
        elif track == "vocals":
            cmd = [sys.executable, "-m", "backend.pipeline.worker_vocals", "--wav", str(wav), "--out-json", str(out_json), "--out-mid", str(out_mid), "--quality", quality, "--device", device]
        else:
            cmd = [sys.executable, "-m", "backend.pipeline.worker_drums", "--wav", str(wav), "--out-json", str(out_json), "--out-mid", str(out_mid), "--quality", quality]

        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"[STAGE2 WARN] {track} failed rc={r.returncode}: {r.stderr[-250:]}", flush=True)
            _write_empty(out_json, out_mid, is_drum=(track == "drums"))
            counts[track] = 0
        else:
            data = json.loads(out_json.read_text(encoding="utf-8"))
            counts[track] = len(data)
            print(f"[STAGE2 OK] {track}: {len(data)} notes", flush=True)

    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    args = ap.parse_args()
    run_stage2(Path(args.job_dir), args.quality, args.device)


if __name__ == "__main__":
    main()
