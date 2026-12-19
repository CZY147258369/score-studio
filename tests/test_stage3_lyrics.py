from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models import LyricToken, RawNote
from backend.pipeline.stage3_lyrics import tokenize_lyric_words, align_lyrics_to_notes


def test_empty_vocals_returns_empty_lyrics():
    tokens = [LyricToken(text="测", start_sec=0.5, end_sec=0.8)]
    assert align_lyrics_to_notes(tokens, []) == []
    assert align_lyrics_to_notes([], [RawNote(start_sec=0.5, end_sec=0.9, pitch=60)]) == []


def test_chinese_char_tokenization_and_traditional_to_simplified():
    words = [{"word": "晴天聽見", "start": 1.0, "end": 3.0}]
    tokens = tokenize_lyric_words(words, language="zh")
    assert [t.text for t in tokens] == ["晴", "天", "听", "见"]
    assert abs(tokens[0].start_sec - 1.0) < 1e-6
    assert abs(tokens[-1].end_sec - 3.0) < 1e-6


def test_dp_alignment_and_melisma_extender():
    tokens = [
        LyricToken(text="明", start_sec=0.0, end_sec=0.45),
        LyricToken(text="天", start_sec=0.5, end_sec=1.45),
        LyricToken(text="好", start_sec=1.5, end_sec=2.0),
    ]
    notes = [
        RawNote(start_sec=0.0, end_sec=0.45, pitch=60),
        RawNote(start_sec=0.5, end_sec=0.95, pitch=62),
        RawNote(start_sec=0.98, end_sec=1.42, pitch=64),  # melisma continuation of "天"
        RawNote(start_sec=1.5, end_sec=2.0, pitch=67),
    ]
    aligned = align_lyrics_to_notes(tokens, notes)
    by_idx = {a["note_index"]: a for a in aligned}
    assert by_idx[0]["text"] == "明"
    assert by_idx[1]["text"] == "天"
    assert by_idx[2]["extend"] is True
    assert by_idx[3]["text"] == "好"


def test_english_word_alignment():
    words = [
        {"word": "hello", "start": 0.0, "end": 0.4},
        {"word": "world", "start": 0.5, "end": 0.9},
        {"word": "today", "start": 1.0, "end": 1.5},
    ]
    tokens = tokenize_lyric_words(words, language="en")
    assert [t.text for t in tokens] == ["hello", "world", "today"]
    notes = [
        RawNote(start_sec=0.02, end_sec=0.42, pitch=60),
        RawNote(start_sec=0.52, end_sec=0.92, pitch=64),
        RawNote(start_sec=1.02, end_sec=1.48, pitch=67),
    ]
    aligned = align_lyrics_to_notes(tokens, notes)
    assert [a["text"] for a in aligned] == ["hello", "world", "today"]
