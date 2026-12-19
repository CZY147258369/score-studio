"""Stage 3: Offline faster-whisper vocal lyric transcription + monotonic DP alignment to vocal notes."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from backend.models import LyricToken, RawNote
from backend.paths import resolve_runtime_paths

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def _to_simplified(text: str) -> str:
    try:
        from opencc import OpenCC
        return OpenCC("t2s").convert(text)
    except Exception:
        return text


def tokenize_lyric_words(words: list[dict], language: str = "zh") -> list[LyricToken]:
    """Split CJK words into single characters with proportional timestamps; keep Latin words intact."""
    tokens: list[LyricToken] = []
    for w in words:
        raw = str(w.get("word", "")).strip()
        if not raw:
            continue
        raw = re.sub(r"[，。！？、,.!?;:\"“”'‘’()（）\[\]【】]", "", raw).strip()
        if not raw:
            continue
        t0 = float(w.get("start", 0.0))
        t1 = max(t0 + 0.05, float(w.get("end", t0 + 0.2)))
        if language.startswith("zh") or _CJK_RE.search(raw):
            simp = _to_simplified(raw)
            chars = [c for c in simp if not c.isspace()]
            if not chars:
                continue
            dt = (t1 - t0) / len(chars)
            for idx, ch in enumerate(chars):
                tokens.append(LyricToken(text=ch, start_sec=round(t0 + idx * dt, 4), end_sec=round(t0 + (idx + 1) * dt, 4)))
        else:
            tokens.append(LyricToken(text=raw, start_sec=round(t0, 4), end_sec=round(t1, 4)))
    return tokens


def align_lyrics_to_notes(tokens: list[LyricToken], vocal_notes: list[RawNote]) -> list[dict]:
    """Monotonic alignment matching each lyric token to the closest vocal note onset and marking melisma ties."""
    if not tokens or not vocal_notes:
        return []
    notes = sorted(vocal_notes, key=lambda n: n.start_sec)
    n_tok = len(tokens)
    n_note = len(notes)

    # DP table: align subset of tokens monotonically to notes minimizing |token_start - note_start|
    INF = 1e9
    dp = [[INF] * (n_note + 1) for _ in range(n_tok + 1)]
    back = [[None] * (n_note + 1) for _ in range(n_tok + 1)]
    for j in range(n_note + 1):
        dp[0][j] = 0.0

    for i in range(1, n_tok + 1):
        t_center = tokens[i - 1].start_sec
        for j in range(1, n_note + 1):
            # Option 1: skip note j-1 (melisma or instrumental vocalization)
            if dp[i][j - 1] < dp[i][j]:
                dp[i][j] = dp[i][j - 1]
                back[i][j] = ("skip_note", i, j - 1)
            # Option 2: match token i-1 to note j-1
            cost = abs(t_center - notes[j - 1].start_sec)
            if cost <= 1.8 and dp[i - 1][j - 1] + cost < dp[i][j]:
                dp[i][j] = dp[i - 1][j - 1] + cost
                back[i][j] = ("match", i - 1, j - 1)
            # Option 3: skip unmatched token (noise/hallucination) with penalty
            if dp[i - 1][j] + 2.5 < dp[i][j]:
                dp[i][j] = dp[i - 1][j] + 2.5
                back[i][j] = ("skip_tok", i - 1, j)

    matched: dict[int, LyricToken] = {}
    i, j = n_tok, n_note
    while i > 0 and j > 0:
        step = back[i][j]
        if step is None:
            break
        kind, pi, pj = step
        if kind == "match":
            matched[pj] = tokens[pi]
        i, j = pi, pj

    aligned: list[dict] = []
    active_tok: LyricToken | None = None
    for idx, note in enumerate(notes):
        if idx in matched:
            tok = matched[idx]
            aligned.append({"note_index": idx, "text": tok.text, "extend": False})
            active_tok = tok
        elif active_tok is not None and note.start_sec < active_tok.end_sec - 0.02:
            aligned.append({"note_index": idx, "text": "", "extend": True})
        else:
            active_tok = None
    return aligned


def run_stage3(job_dir: Path, quality: str = "high", device: str = "cuda") -> dict:
    paths = resolve_runtime_paths()
    lyrics_dir = job_dir / "lyrics"
    lyrics_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((job_dir / "stems" / "stems_manifest.json").read_text(encoding="utf-8"))
    vocal_wav = job_dir / "stems" / "vocals.wav"
    vocal_notes_path = job_dir / "raw_notes" / "vocals.json"
    vocal_notes = [RawNote(**x) for x in json.loads(vocal_notes_path.read_text(encoding="utf-8"))] if vocal_notes_path.exists() else []

    if (manifest.get("stems") or {}).get("vocals", {}).get("is_silent", True) or not vocal_wav.exists():
        res = {"language": "", "full_text": "", "aligned_notes": [], "lines": []}
        (lyrics_dir / "lyrics.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print("[STAGE3 SKIP] vocals silent", flush=True)
        return res

    model_name = "faster-whisper-medium" if quality == "high" else "faster-whisper-small"
    model_dir = paths.lyrics_models_dir / model_name
    if not model_dir.exists():
        alt = paths.lyrics_models_dir / ("faster-whisper-small" if quality == "high" else "faster-whisper-medium")
        model_dir = alt if alt.exists() else model_dir

    from faster_whisper import WhisperModel
    import librosa

    audio_16k, _ = librosa.load(str(vocal_wav), sr=16000, mono=True)
    use_device = "cuda" if device == "cuda" else "cpu"
    compute_type = "int8_float16" if use_device == "cuda" else "int8"

    def _run_whisper(dev: str, ctype: str):
        m = WhisperModel(str(model_dir), device=dev, compute_type=ctype, local_files_only=True)
        segs_iter, inf = m.transcribe(audio_16k, word_timestamps=True, vad_filter=True)
        return list(segs_iter), inf

    try:
        segments, info = _run_whisper(use_device, compute_type)
    except Exception as e:
        print(f"[STAGE3 WARN] Whisper {use_device} failed ({e}), falling back to CPU int8", flush=True)
        segments, info = _run_whisper("cpu", "int8")
    language = getattr(info, "language", "zh") or "zh"
    words: list[dict] = []
    lines: list[dict] = []
    for seg in segments:
        txt = _to_simplified(seg.text.strip()) if language.startswith("zh") else seg.text.strip()
        if txt:
            lines.append({"start_sec": round(float(seg.start), 3), "end_sec": round(float(seg.end), 3), "text": txt})
        for w in (seg.words or []):
            words.append({"word": w.word, "start": float(w.start), "end": float(w.end)})

    tokens = tokenize_lyric_words(words, language=language)
    aligned = align_lyrics_to_notes(tokens, vocal_notes)
    res = {
        "language": language,
        "full_text": "\n".join(l["text"] for l in lines),
        "aligned_notes": aligned,
        "lines": lines,
    }
    (lyrics_dir / "lyrics.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[STAGE3 OK] lang={language} lines={len(lines)} aligned={len(aligned)}", flush=True)
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--quality", choices=["fast", "high"], default="high")
    ap.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    args = ap.parse_args()
    run_stage3(Path(args.job_dir), args.quality, args.device)


if __name__ == "__main__":
    main()
