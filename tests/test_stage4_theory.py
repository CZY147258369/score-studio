from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models import TimelineData, TimelineNote
from backend.pipeline.theory.tab_solver import GUITAR_STD_TUNING, BASS_STD_TUNING, solve_frets
from backend.pipeline.theory.piano_split import split_piano_hands
from backend.pipeline.theory.jianpu import pitch_to_jianpu
from backend.pipeline.theory.score_builder import build_musicxml
from backend.pipeline.theory.musescore_export import export_musescore_batch
from backend.paths import resolve_runtime_paths


def _mk_note(nid, track, beat, dur, pitch, vel=80, lyric=None, jianpu=None, drum_piece=None):
    return TimelineNote(
        id=nid, track=track, start_sec=beat * 0.5, end_sec=(beat + dur) * 0.5,
        start_beat=beat, duration_beats=dur, pitch=pitch, velocity=vel,
        lyric=lyric, jianpu=jianpu, drum_piece=drum_piece,
    )


def test_guitar_viterbi_open_chords_playable():
    # Open C major arpeggio + simultaneous C-E-G triad
    notes = [
        _mk_note(1, "guitar", 0.0, 1.0, 48),  # C3
        _mk_note(2, "guitar", 1.0, 1.0, 52),  # E3
        _mk_note(3, "guitar", 2.0, 1.0, 55),  # G3
        _mk_note(4, "guitar", 3.0, 1.0, 60),  # C4
        _mk_note(5, "guitar", 4.0, 1.0, 48),
        _mk_note(6, "guitar", 4.0, 1.0, 52),
        _mk_note(7, "guitar", 4.0, 1.0, 55),
    ]
    solved = solve_frets(notes, GUITAR_STD_TUNING, max_fret=20)
    assert all(1 <= n.string <= 6 and 0 <= n.fret <= 20 for n in solved)
    # Simultaneous chord at beat 4.0 must use 3 distinct strings and compact fret span <= 4
    chord = [n for n in solved if n.start_beat == 4.0]
    assert len({n.string for n in chord}) == 3
    frets_nonzero = [n.fret for n in chord if n.fret > 0]
    if frets_nonzero:
        assert max(frets_nonzero) - min(frets_nonzero) <= 4
    assert sum(n.fret for n in solved) / len(solved) <= 5.0


def test_bass_4string_fret_bounds():
    notes = [_mk_note(i, "bass", float(i), 1.0, p) for i, p in enumerate([28, 31, 33, 36, 40, 43])]
    solved = solve_frets(notes, BASS_STD_TUNING, max_fret=18)
    assert all(1 <= n.string <= 4 and 0 <= n.fret <= 15 for n in solved)


def test_piano_dp_hand_continuity():
    # Right-hand melody dipping briefly to B3 (59) while left hand plays bass C3 (48) & G3 (55)
    notes = [
        _mk_note(1, "piano", 0.0, 1.0, 62),
        _mk_note(2, "piano", 0.0, 2.0, 48),
        _mk_note(3, "piano", 1.0, 1.0, 60),
        _mk_note(4, "piano", 2.0, 1.0, 59),
        _mk_note(5, "piano", 2.0, 2.0, 55),
        _mk_note(6, "piano", 3.0, 1.0, 60),
    ]
    split = split_piano_hands(notes)
    by_id = {n.id: n.hand for n in split}
    assert by_id[2] == "left" and by_id[5] == "left"
    assert by_id[1] == "right" and by_id[3] == "right" and by_id[4] == "right" and by_id[6] == "right"


def test_jianpu_movable_do():
    assert pitch_to_jianpu(60, "C major") == "1"
    assert pitch_to_jianpu(66, "C major") == "#4"
    assert pitch_to_jianpu(72, "C major") == "1\u0307"
    assert pitch_to_jianpu(55, "C major") == "5\u0323"
    assert pitch_to_jianpu(67, "G major") == "1"
    assert pitch_to_jianpu(66, "G major") == "7\u0323"


def test_musicxml_and_musescore_export(tmp_path: Path):
    g_notes = solve_frets([_mk_note(10, "guitar", 0.0, 1.0, 48), _mk_note(11, "guitar", 1.0, 1.0, 52)], GUITAR_STD_TUNING)
    p_notes = split_piano_hands([_mk_note(20, "piano", 0.0, 2.0, 60), _mk_note(21, "piano", 0.0, 2.0, 48)])
    v_notes = [_mk_note(30, "vocals", 0.0, 1.0, 60, lyric="晴", jianpu="1"), _mk_note(31, "vocals", 1.0, 1.0, 64, lyric="天", jianpu="3")]
    d_notes = [_mk_note(40, "drums", 0.0, 0.5, 36, drum_piece="kick"), _mk_note(41, "drums", 1.0, 0.5, 38, drum_piece="snare")]
    tl = TimelineData(
        title="测试曲目", duration_sec=4.0, bpm=120.0, key_name="C major", time_sig="4/4",
        tracks=["vocals", "piano", "guitar", "drums"],
        notes=v_notes + p_notes + g_notes + d_notes,
    )
    xml_str = build_musicxml(tl, tracks=["vocals", "piano", "guitar", "drums"], include_jianpu=True)
    root = ET.fromstring(xml_str)
    assert root.tag == "score-partwise"
    assert "<technical><string>" in xml_str
    assert "<unpitched>" in xml_str
    assert "晴" in xml_str
    assert 'number="jianpu"' in xml_str

    xml_path = tmp_path / "full_score.musicxml"
    xml_path.write_text(xml_str, encoding="utf-8")
    paths = resolve_runtime_paths()
    pdf_path = tmp_path / "full_score.pdf"
    mscz_path = tmp_path / "full_score.mscz"
    export_musescore_batch(paths.musescore_exe, [(xml_path, [pdf_path, mscz_path])])
    assert pdf_path.exists() and pdf_path.read_bytes().startswith(b"%PDF-")
    assert mscz_path.exists() and mscz_path.stat().st_size > 1000
