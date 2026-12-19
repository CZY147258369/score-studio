"""Stage 4: Unified music-theory cleanup, idiomatic layout, MusicXML/MIDI/timeline.json, and MuseScore PDF/.mscz."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from backend.models import ALL_TRACKS, LyricLine, RawNote, TimelineData, TimelineNote, TrackName
from backend.paths import resolve_runtime_paths
from backend.pipeline.theory.jianpu import pitch_to_jianpu
from backend.pipeline.theory.musescore_export import export_musescore_batch
from backend.pipeline.theory.piano_split import split_piano_hands
from backend.pipeline.theory.rhythm_key import estimate_bpm_and_key, quantize_to_grid
from backend.pipeline.theory.score_builder import build_musicxml, write_midi_files
from backend.pipeline.theory.tab_solver import BASS_STD_TUNING, GUITAR_STD_TUNING, solve_frets


def run_stage4(job_dir: Path, title: str = "未命名曲目") -> TimelineData:
    paths = resolve_runtime_paths()
    scores_dir = job_dir / "scores"
    scores_dir.mkdir(parents=True, exist_ok=True)

    stems_manifest = json.loads((job_dir / "stems" / "stems_manifest.json").read_text(encoding="utf-8"))
    duration_sec = float(stems_manifest.get("duration_sec", 30.0))

    raw_by_track: dict[TrackName, list[RawNote]] = {}
    for t in ALL_TRACKS:
        p = job_dir / "raw_notes" / f"{t}.json"
        if p.exists():
            raw_by_track[t] = [RawNote(**x) for x in json.loads(p.read_text(encoding="utf-8"))]
        else:
            raw_by_track[t] = []

    lyrics_path = job_dir / "lyrics" / "lyrics.json"
    lyrics_data = json.loads(lyrics_path.read_text(encoding="utf-8")) if lyrics_path.exists() else {}
    aligned_map = {int(a["note_index"]): a for a in lyrics_data.get("aligned_notes", [])}
    lyric_lines = [LyricLine(**l) for l in lyrics_data.get("lines", [])]

    bpm, key_name, time_sig = estimate_bpm_and_key(job_dir / "audio" / "original.wav", raw_by_track)

    all_notes: list[TimelineNote] = []
    active_tracks: list[TrackName] = []
    next_id = 1

    for t in ALL_TRACKS:
        raw_list = [n for n in raw_by_track[t] if (n.end_sec - n.start_sec) >= 0.055]
        if not raw_list:
            continue
        active_tracks.append(t)
        t_notes: list[TimelineNote] = []
        for idx, rn in enumerate(sorted(raw_list, key=lambda x: (x.start_sec, x.pitch))):
            sb = quantize_to_grid(rn.start_sec, bpm, grid_div=4)
            eb = quantize_to_grid(rn.end_sec, bpm, grid_div=4)
            dur_b = max(0.25, eb - sb)
            lyric_txt = None
            lyric_ext = False
            jp = None
            if t == "vocals":
                al = aligned_map.get(idx)
                if al:
                    lyric_txt = al.get("text") or None
                    lyric_ext = bool(al.get("extend", False))
                jp = pitch_to_jianpu(rn.pitch, key_name)
            t_notes.append(
                TimelineNote(
                    id=next_id,
                    track=t,
                    start_sec=round(rn.start_sec, 4),
                    end_sec=round(max(rn.start_sec + 0.06, rn.end_sec), 4),
                    start_beat=round(sb, 3),
                    duration_beats=round(dur_b, 3),
                    pitch=rn.pitch,
                    velocity=rn.velocity,
                    drum_piece=rn.drum_piece,
                    lyric=lyric_txt,
                    lyric_extend=lyric_ext,
                    jianpu=jp,
                )
            )
            next_id += 1

        if t == "piano":
            t_notes = split_piano_hands(t_notes)
        elif t == "guitar":
            t_notes = solve_frets(t_notes, GUITAR_STD_TUNING, max_fret=20)
        elif t == "bass":
            t_notes = solve_frets(t_notes, BASS_STD_TUNING, max_fret=18)
        all_notes.extend(t_notes)

    if not active_tracks:
        active_tracks = ["piano"]

    beats_per_bar = 4
    total_bars = max(1, int(math.ceil((duration_sec * bpm / 60.0) / beats_per_bar)))
    sec_per_bar = beats_per_bar * (60.0 / bpm)
    measures = [
        {"number": i + 1, "start_sec": round(i * sec_per_bar, 4), "end_sec": round((i + 1) * sec_per_bar, 4)}
        for i in range(total_bars)
    ]

    timeline = TimelineData(
        title=title,
        duration_sec=round(duration_sec, 3),
        bpm=bpm,
        key_name=key_name,
        time_sig=time_sig,
        tracks=active_tracks,
        notes=all_notes,
        lyric_lines=lyric_lines,
        measures=measures,
    )
    (scores_dir / "timeline.json").write_text(timeline.model_dump_json(indent=2), encoding="utf-8")

    # Export MusicXML (full + per-track) and MIDI
    full_xml = scores_dir / "full_score.musicxml"
    full_xml.write_text(build_musicxml(timeline, active_tracks, include_jianpu=False), encoding="utf-8")
    ms_jobs: list[tuple[Path, list[Path]]] = [(full_xml, [scores_dir / "full_score.mscz", scores_dir / "full_score.pdf"])]

    for t in active_tracks:
        txml = scores_dir / f"{t}.musicxml"
        txml.write_text(build_musicxml(timeline, [t], include_jianpu=(t == "vocals")), encoding="utf-8")
        ms_jobs.append((txml, [scores_dir / f"{t}.pdf"]))

    write_midi_files(timeline, scores_dir)
    warns = export_musescore_batch(paths.musescore_exe, ms_jobs)
    if warns:
        print("[STAGE4 WARN]", warns, flush=True)
    print(f"[STAGE4 OK] bpm={bpm} key={key_name} tracks={active_tracks} notes={len(all_notes)}", flush=True)
    return timeline


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--title", default="未命名曲目")
    args = ap.parse_args()
    run_stage4(Path(args.job_dir), title=args.title)


if __name__ == "__main__":
    main()
