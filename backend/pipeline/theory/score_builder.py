"""Clean MusicXML 4.0 and MIDI builder supporting:
- Piano grand staff (Treble + Bass with <backup>)
- Guitar 6-string TAB + standard staff (or compact single TAB staff for ensemble video)
- Bass 4-string TAB + bass clef
- Standard 5-line Drums (<unpitched> with canonical noteheads)
- Vocals with lyrics below notes + optional movable-do Jianpu above notes
- Other unified staff
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

import pretty_midi

from backend.models import TimelineData, TimelineNote, TrackName
from backend.pipeline.theory.rhythm_key import KEY_TO_FIFTHS

DIVISIONS = 4  # 4 divisions per quarter note -> 1 = 16th note

_STEP_ALTER = [
    ("C", 0), ("C", 1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
    ("F", 1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0),
]

_DRUM_LAYOUT: dict[int, tuple[str, int, str]] = {
    36: ("F", 4, "normal"),  # Kick
    35: ("F", 4, "normal"),
    38: ("C", 5, "normal"),  # Snare
    42: ("G", 5, "x"),       # Closed Hi-Hat
    46: ("G", 5, "circle-x"),# Open Hi-Hat
    45: ("D", 5, "normal"),  # Tom
    49: ("A", 5, "x"),       # Crash
    51: ("F", 5, "x"),       # Ride
}

_TRACK_META = {
    "vocals": ("人声 Vocals", "Voc.", 73),
    "piano": ("钢琴 Piano", "Pno.", 0),
    "guitar": ("吉他 Guitar", "Gtr.", 25),
    "bass": ("贝斯 Bass", "Bass", 33),
    "drums": ("鼓组 Drums", "Dr.", 0),
    "other": ("其他乐器 Other", "Oth.", 48),
}


def _midi_to_step(midi_pitch: int) -> tuple[str, int, int]:
    octave = (midi_pitch // 12) - 1
    step, alter = _STEP_ALTER[midi_pitch % 12]
    return step, alter, octave


def _dur_to_type_dots(divs: int) -> list[tuple[int, str, bool]]:
    """Decompose an integer duration in 16th-note divisions into standard MusicXML note types."""
    table = [
        (16, "whole", False),
        (12, "half", True),
        (8, "half", False),
        (6, "quarter", True),
        (4, "quarter", False),
        (3, "eighth", True),
        (2, "eighth", False),
        (1, "16th", False),
    ]
    out: list[tuple[int, str, bool]] = []
    rem = max(1, divs)
    while rem > 0:
        for d, ntype, dot in table:
            if d <= rem:
                out.append((d, ntype, dot))
                rem -= d
                break
    return out


def _render_voice_measure(
    notes_in_measure: list[TimelineNote],
    measure_divs: int,
    staff: int,
    voice: int,
    is_drum: bool = False,
    is_tab: bool = False,
    include_lyrics: bool = False,
    include_jianpu: bool = False,
) -> str:
    """Serialize one voice inside one measure with exact duration sum == measure_divs."""
    by_pos: dict[int, list[TimelineNote]] = defaultdict(list)
    for n in notes_in_measure:
        pos = int(round((n.start_beat % (measure_divs / DIVISIONS)) * DIVISIONS))
        pos = max(0, min(measure_divs - 1, pos))
        by_pos[pos].append(n)

    xml_parts: list[str] = []
    cursor = 0
    for pos in sorted(by_pos.keys()):
        if pos > cursor:
            for d, ntype, dot in _dur_to_type_dots(pos - cursor):
                dot_xml = "<dot/>" if dot else ""
                xml_parts.append(f"<note><rest/><duration>{d}</duration><voice>{voice}</voice><type>{ntype}</type>{dot_xml}<staff>{staff}</staff></note>")
            cursor = pos
        if pos < cursor:
            continue

        chord = sorted(by_pos[pos], key=lambda x: x.pitch)
        # Cap duration so it does not cross next onset or measure boundary
        next_onsets = [p for p in by_pos.keys() if p > pos]
        max_avail = (min(next_onsets) if next_onsets else measure_divs) - pos
        raw_d = max(1, int(round(chord[0].duration_beats * DIVISIONS)))
        dur_divs = max(1, min(raw_d, max_avail))
        d0, ntype, dot = _dur_to_type_dots(dur_divs)[0]
        dot_xml = "<dot/>" if dot else ""

        for c_idx, n in enumerate(chord):
            chord_tag = "<chord/>" if c_idx > 0 else ""
            if is_drum:
                step, octv, head = _DRUM_LAYOUT.get(n.pitch, ("C", 5, "normal"))
                pitch_xml = f"<unpitched><display-step>{step}</display-step><display-octave>{octv}</display-octave></unpitched>"
                head_xml = f"<notehead>{head}</notehead>" if head != "normal" else ""
            else:
                step, alter, octv = _midi_to_step(n.pitch)
                alter_xml = f"<alter>{alter}</alter>" if alter != 0 else ""
                pitch_xml = f"<pitch><step>{step}</step>{alter_xml}<octave>{octv}</octave></pitch>"
                head_xml = ""

            notations = ""
            if is_tab and n.string is not None and n.fret is not None:
                notations = f"<notations><technical><string>{n.string}</string><fret>{n.fret}</fret></technical></notations>"

            lyrics_xml = ""
            if c_idx == 0 and include_lyrics:
                if n.lyric:
                    lyrics_xml += f'<lyric number="1" placement="below"><syllabic>single</syllabic><text>{escape(n.lyric)}</text></lyric>'
                elif n.lyric_extend:
                    lyrics_xml += '<lyric number="1" placement="below"><extend/></lyric>'
            if c_idx == 0 and include_jianpu and n.jianpu:
                lyrics_xml += f'<lyric number="jianpu" placement="above"><syllabic>single</syllabic><text>{escape(n.jianpu)}</text></lyric>'

            xml_parts.append(
                f"<note>{chord_tag}{pitch_xml}<duration>{d0}</duration><voice>{voice}</voice>"
                f"<type>{ntype}</type>{dot_xml}{head_xml}<staff>{staff}</staff>{notations}{lyrics_xml}</note>"
            )
        cursor += d0

    if cursor < measure_divs:
        for d, ntype, dot in _dur_to_type_dots(measure_divs - cursor):
            dot_xml = "<dot/>" if dot else ""
            xml_parts.append(f"<note><rest/><duration>{d}</duration><voice>{voice}</voice><type>{ntype}</type>{dot_xml}<staff>{staff}</staff></note>")
    return "".join(xml_parts)


def _part_attributes_xml(track: TrackName, fifths: int, beats: int, beat_type: int, bpm: float, is_first_part: bool, compact_single_staff: bool) -> str:
    tempo_xml = f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{int(round(bpm))}</per-minute></metronome></direction-type><sound tempo="{bpm:.1f}"/></direction>' if is_first_part else ""
    if track == "piano":
        return (
            f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
            f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
            "<staves>2</staves>"
            '<clef number="1"><sign>G</sign><line>2</line></clef>'
            '<clef number="2"><sign>F</sign><line>4</line></clef></attributes>' + tempo_xml
        )
    if track == "guitar":
        tuning = (
            "<staff-details number=\"{s}\"><staff-lines>6</staff-lines>"
            "<staff-tuning line=\"1\"><tuning-step>E</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"2\"><tuning-step>A</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"3\"><tuning-step>D</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"4\"><tuning-step>G</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"5\"><tuning-step>B</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"6\"><tuning-step>E</tuning-step><tuning-octave>4</tuning-octave></staff-tuning>"
            "</staff-details>"
        )
        if compact_single_staff:
            return (
                f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
                f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
                '<clef><sign>TAB</sign><line>5</line></clef>' + tuning.format(s=1) + "</attributes>" + tempo_xml
            )
        return (
            f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
            f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
            "<staves>2</staves>"
            '<clef number="1"><sign>G</sign><line>2</line><clef-octave-change>-1</clef-octave-change></clef>'
            '<clef number="2"><sign>TAB</sign><line>5</line></clef>' + tuning.format(s=2) + "</attributes>" + tempo_xml
        )
    if track == "bass":
        tuning = (
            "<staff-details number=\"{s}\"><staff-lines>4</staff-lines>"
            "<staff-tuning line=\"1\"><tuning-step>E</tuning-step><tuning-octave>1</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"2\"><tuning-step>A</tuning-step><tuning-octave>1</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"3\"><tuning-step>D</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>"
            "<staff-tuning line=\"4\"><tuning-step>G</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>"
            "</staff-details>"
        )
        if compact_single_staff:
            return (
                f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
                f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
                '<clef><sign>TAB</sign><line>5</line></clef>' + tuning.format(s=1) + "</attributes>" + tempo_xml
            )
        return (
            f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
            f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
            "<staves>2</staves>"
            '<clef number="1"><sign>F</sign><line>4</line><clef-octave-change>-1</clef-octave-change></clef>'
            '<clef number="2"><sign>TAB</sign><line>5</line></clef>' + tuning.format(s=2) + "</attributes>" + tempo_xml
        )
    if track == "drums":
        return (
            f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>0</fifths></key>"
            f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
            '<clef><sign>percussion</sign><line>2</line></clef></attributes>' + tempo_xml
        )
    # vocals / other
    return (
        f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
        f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
        '<clef><sign>G</sign><line>2</line></clef></attributes>' + tempo_xml
    )


def build_musicxml(
    timeline: TimelineData,
    tracks: list[TrackName],
    include_jianpu: bool = False,
    compact_single_staff: bool = False,
) -> str:
    """Build valid MusicXML 4.0 string for selected tracks."""
    selected = [t for t in tracks if t in timeline.tracks] or list(timeline.tracks)
    if not selected:
        selected = ["piano"]

    beats, beat_type = (4, 4)
    if "/" in timeline.time_sig:
        a, b = timeline.time_sig.split("/", 1)
        beats, beat_type = int(a), int(b)
    measure_divs = beats * DIVISIONS
    fifths = KEY_TO_FIFTHS.get(timeline.key_name, 0)

    total_beats = max(beats * 2, timeline.duration_sec * (timeline.bpm / 60.0))
    n_measures = max(1, int(math.ceil(total_beats / beats)))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
        '<score-partwise version="4.0">',
        f'  <work><work-title>{escape(timeline.title)}</work-title></work>',
        '  <identification><creator type="software">AI 扒谱工作室 ScoreStudio</creator></identification>',
        '  <part-list>',
    ]
    for idx, t in enumerate(selected, start=1):
        name, abbr, prog = _TRACK_META[t]
        pid = f"P{idx}"
        ch_xml = "<midi-channel>10</midi-channel>" if t == "drums" else f"<midi-channel>{idx if idx < 10 else idx + 1}</midi-channel>"
        lines.append(
            f'    <score-part id="{pid}"><part-name>{escape(name)}</part-name>'
            f'<part-abbreviation>{escape(abbr)}</part-abbreviation>'
            f'<midi-instrument id="{pid}-I1">{ch_xml}<midi-program>{prog + 1}</midi-program></midi-instrument></score-part>'
        )
    lines.append('  </part-list>')

    notes_by_track: dict[TrackName, list[TimelineNote]] = defaultdict(list)
    for n in timeline.notes:
        notes_by_track[n.track].append(n)

    for idx, t in enumerate(selected, start=1):
        pid = f"P{idx}"
        lines.append(f'  <part id="{pid}">')
        t_notes = notes_by_track.get(t, [])
        by_measure: dict[int, list[TimelineNote]] = defaultdict(list)
        for n in t_notes:
            m_idx = max(0, min(n_measures - 1, int(n.start_beat // beats)))
            by_measure[m_idx].append(n)

        for m in range(n_measures):
            lines.append(f'    <measure number="{m + 1}">')
            if m == 0:
                lines.append("      " + _part_attributes_xml(t, fifths, beats, beat_type, timeline.bpm, idx == 1, compact_single_staff))
            m_notes = by_measure.get(m, [])

            if t == "piano":
                rh = [n for n in m_notes if (n.hand or "right") == "right"]
                lh = [n for n in m_notes if n.hand == "left"]
                v1 = _render_voice_measure(rh, measure_divs, staff=1, voice=1)
                v2 = _render_voice_measure(lh, measure_divs, staff=2, voice=2)
                lines.append(f"      {v1}<backup><duration>{measure_divs}</duration></backup>{v2}")
            elif t in ("guitar", "bass") and not compact_single_staff:
                v1 = _render_voice_measure(m_notes, measure_divs, staff=1, voice=1, is_tab=False)
                v2 = _render_voice_measure(m_notes, measure_divs, staff=2, voice=2, is_tab=True)
                lines.append(f"      {v1}<backup><duration>{measure_divs}</duration></backup>{v2}")
            elif t in ("guitar", "bass") and compact_single_staff:
                v1 = _render_voice_measure(m_notes, measure_divs, staff=1, voice=1, is_tab=True)
                lines.append(f"      {v1}")
            elif t == "drums":
                v1 = _render_voice_measure(m_notes, measure_divs, staff=1, voice=1, is_drum=True)
                lines.append(f"      {v1}")
            elif t == "vocals":
                v1 = _render_voice_measure(m_notes, measure_divs, staff=1, voice=1, include_lyrics=True, include_jianpu=include_jianpu)
                lines.append(f"      {v1}")
            else:
                v1 = _render_voice_measure(m_notes, measure_divs, staff=1, voice=1)
                lines.append(f"      {v1}")

            lines.append("    </measure>")
        lines.append("  </part>")

    lines.append("</score-partwise>")
    return "\n".join(lines)


def write_midi_files(timeline: TimelineData, scores_dir: Path) -> None:
    """Write full_score.mid and per-track <track>.mid synchronized to exact timeline seconds."""
    full_pm = pretty_midi.PrettyMIDI(initial_tempo=timeline.bpm)
    by_track: dict[TrackName, list[TimelineNote]] = defaultdict(list)
    for n in timeline.notes:
        by_track[n.track].append(n)

    for track in timeline.tracks:
        _, _, prog = _TRACK_META[track]
        is_drum = track == "drums"
        t_pm = pretty_midi.PrettyMIDI(initial_tempo=timeline.bpm)
        inst_single = pretty_midi.Instrument(program=prog, is_drum=is_drum, name=track)
        inst_full = pretty_midi.Instrument(program=prog, is_drum=is_drum, name=track)
        for n in by_track.get(track, []):
            end = max(n.start_sec + 0.05, n.end_sec)
            note_obj = pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=end)
            inst_single.notes.append(note_obj)
            inst_full.notes.append(pretty_midi.Note(velocity=n.velocity, pitch=n.pitch, start=n.start_sec, end=end))
        t_pm.instruments.append(inst_single)
        t_pm.write(str(scores_dir / f"{track}.mid"))
        full_pm.instruments.append(inst_full)

    full_pm.write(str(scores_dir / "full_score.mid"))
