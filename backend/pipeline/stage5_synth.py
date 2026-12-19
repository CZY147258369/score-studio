"""Stage 5: FluidSynth realistic multi-track SoundFont rendering & EBU R128 loudness-matched A/B mix."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pretty_midi
import soundfile as sf

from backend.models import ALL_TRACKS, VocalVoice
from backend.paths import resolve_runtime_paths

VOCAL_PROGRAM: dict[VocalVoice, int] = {
    "flute": 73,
    "violin": 40,
    "synth_lead": 81,
    "choir": 52,
}

TRACK_PROGRAMS: dict[str, int] = {
    "piano": 0,
    "guitar": 25,
    "bass": 33,
    "other": 48,
}


def _rewrite_midi_program(src_mid: Path, dst_mid: Path, program: int, is_drum: bool = False) -> None:
    pm = pretty_midi.PrettyMIDI(str(src_mid))
    for inst in pm.instruments:
        inst.is_drum = is_drum
        if not is_drum:
            inst.program = program
    pm.write(str(dst_mid))


def _render_single_midi(
    fluidsynth_exe: Path,
    ffmpeg_exe: Path,
    mid_path: Path,
    out_wav: Path,
    soundfonts: list[Path],
    target_dur: float,
    gain: float = 0.60,
) -> None:
    raw_wav = out_wav.with_suffix(".raw.wav")
    sfs = [str(s) for s in soundfonts if s.exists()]
    if not sfs:
        raise RuntimeError("未找到内置 SoundFont 音色库")
    cmd = [
        str(fluidsynth_exe), "-ni", "-g", f"{gain:.2f}", "-r", "44100", "-R", "1",
        "-o", "synth.reverb.room-size=0.58",
        "-o", "synth.reverb.damp=0.35",
        "-o", "synth.reverb.width=0.75",
        "-o", "synth.reverb.level=0.32",
        "-o", "synth.chorus.active=1",
        "-o", "synth.chorus.level=0.20",
        "-o", "synth.polyphony=256",
        "-F", str(raw_wav),
        *sfs,
        str(mid_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not raw_wav.exists():
        raise RuntimeError(f"FluidSynth 渲染失败: {r.stderr[-300:]}")
    # Pad/trim to exact target_dur and prevent clipping
    subprocess.run(
        [
            str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_wav),
            "-af", f"apad=whole_dur={target_dur:.3f},alimiter=limit=0.95",
            "-t", f"{target_dur:.3f}", "-ar", "44100", "-ac", "2",
            str(out_wav),
        ],
        check=True, capture_output=True, text=True,
    )
    raw_wav.unlink(missing_ok=True)


def _select_soundfonts(sf_dir: Path, track: str) -> list[Path]:
    base = sf_dir / "MuseScore_General.sf2"
    if not base.exists():
        base = sf_dir / "GeneralUser_GS_v1_471.sf2"
    if track == "piano":
        steinway = sf_dir / "Nice-Steinway-v3.8.sf2"
        return [base, steinway] if steinway.exists() else [base]
    return [base]


def _mix_stems_to_master(synth_dir: Path, active_wavs: list[Path], out_mix: Path, ffmpeg_exe: Path, target_dur: float) -> float:
    if not active_wavs:
        silent = np.zeros((int(44100 * target_dur), 2), dtype=np.float32)
        sf.write(str(out_mix), silent, 44100, subtype="PCM_16")
        return -96.0
    if len(active_wavs) == 1:
        subprocess.run(
            [
                str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(active_wavs[0]),
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-t", f"{target_dur:.3f}", "-ar", "44100", "-ac", "2", str(out_mix),
            ],
            check=True, capture_output=True, text=True,
        )
    else:
        cmd = [str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error"]
        for w in active_wavs:
            cmd += ["-i", str(w)]
        cmd += [
            "-filter_complex",
            f"amix=inputs={len(active_wavs)}:duration=longest:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11",
            "-t", f"{target_dur:.3f}", "-ar", "44100", "-ac", "2", str(out_mix),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    data, _ = sf.read(str(out_mix), dtype="float32")
    return round(20.0 * math.log10(float(np.sqrt(np.mean(data ** 2))) + 1e-9), 2)


def rerender_vocal_voice(job_dir: Path, vocal_voice: VocalVoice = "flute") -> Path:
    """Fast 1-2s vocal voice switch re-rendering only vocals_<voice>.wav and updating synth_mix.wav."""
    paths = resolve_runtime_paths()
    scores_dir = job_dir / "scores"
    synth_dir = job_dir / "synth"
    synth_dir.mkdir(parents=True, exist_ok=True)
    tl = json.loads((scores_dir / "timeline.json").read_text(encoding="utf-8"))
    target_dur = float(tl.get("duration_sec", 30.0))

    v_mid = scores_dir / "vocals.mid"
    out_wav = synth_dir / f"vocals_{vocal_voice}.wav"
    if v_mid.exists():
        tmp_mid = synth_dir / f"_vocals_{vocal_voice}.mid"
        _rewrite_midi_program(v_mid, tmp_mid, VOCAL_PROGRAM[vocal_voice], is_drum=False)
        _render_single_midi(paths.fluidsynth_exe, paths.ffmpeg_exe, tmp_mid, out_wav, _select_soundfonts(paths.soundfonts_dir, "vocals"), target_dur, gain=0.68)
        tmp_mid.unlink(missing_ok=True)
    else:
        sf.write(str(out_wav), np.zeros((int(44100 * target_dur), 2), dtype=np.float32), 44100, subtype="PCM_16")

    # Update master mix with new vocal stem
    stem_wavs = [synth_dir / f"{t}.wav" for t in ("piano", "guitar", "bass", "drums", "other") if (synth_dir / f"{t}.wav").exists()]
    if out_wav.exists():
        stem_wavs.append(out_wav)
    _mix_stems_to_master(synth_dir, stem_wavs, synth_dir / "synth_mix.wav", paths.ffmpeg_exe, target_dur)
    return out_wav


def run_stage5(job_dir: Path, vocal_voice: VocalVoice = "flute") -> dict:
    paths = resolve_runtime_paths()
    scores_dir = job_dir / "scores"
    synth_dir = job_dir / "synth"
    synth_dir.mkdir(parents=True, exist_ok=True)
    tl = json.loads((scores_dir / "timeline.json").read_text(encoding="utf-8"))
    target_dur = float(tl.get("duration_sec", 30.0))

    active_wavs: list[Path] = []
    for track in ALL_TRACKS:
        mid = scores_dir / f"{track}.mid"
        if not mid.exists():
            continue
        pm = pretty_midi.PrettyMIDI(str(mid))
        if sum(len(i.notes) for i in pm.instruments) == 0:
            continue
        if track == "vocals":
            out_wav = synth_dir / f"vocals_{vocal_voice}.wav"
            tmp_mid = synth_dir / f"_vocals_{vocal_voice}.mid"
            _rewrite_midi_program(mid, tmp_mid, VOCAL_PROGRAM[vocal_voice], is_drum=False)
            _render_single_midi(paths.fluidsynth_exe, paths.ffmpeg_exe, tmp_mid, out_wav, _select_soundfonts(paths.soundfonts_dir, "vocals"), target_dur, gain=0.68)
            tmp_mid.unlink(missing_ok=True)
        else:
            out_wav = synth_dir / f"{track}.wav"
            _render_single_midi(
                paths.fluidsynth_exe, paths.ffmpeg_exe, mid, out_wav,
                _select_soundfonts(paths.soundfonts_dir, track), target_dur,
                gain=0.62 if track == "piano" else 0.56,
            )
        active_wavs.append(out_wav)

    mix_rms = _mix_stems_to_master(synth_dir, active_wavs, synth_dir / "synth_mix.wav", paths.ffmpeg_exe, target_dur)

    # Loudness-normalize original.wav for seamless 0-jump A/B comparison
    orig_wav = job_dir / "audio" / "original.wav"
    orig_norm = synth_dir / "original_norm.wav"
    orig_rms = -16.0
    if orig_wav.exists():
        subprocess.run(
            [
                str(paths.ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(orig_wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-t", f"{target_dur:.3f}", "-ar", "44100", "-ac", "2", str(orig_norm),
            ],
            check=True, capture_output=True, text=True,
        )
        odata, _ = sf.read(str(orig_norm), dtype="float32")
        orig_rms = round(20.0 * math.log10(float(np.sqrt(np.mean(odata ** 2))) + 1e-9), 2)

    res = {"vocal_voice": vocal_voice, "rendered_tracks": [w.name for w in active_wavs], "mix_rms_db": mix_rms, "orig_rms_db": orig_rms}
    (synth_dir / "synth_manifest.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[STAGE5 OK] {res}", flush=True)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--vocal-voice", choices=["flute", "violin", "synth_lead", "choir"], default="flute")
    ap.add_argument("--only-vocal", action="store_true")
    args = ap.parse_args()
    if args.only_vocal:
        rerender_vocal_voice(Path(args.job_dir), args.vocal_voice)
    else:
        run_stage5(Path(args.job_dir), args.vocal_voice)


if __name__ == "__main__":
    main()
