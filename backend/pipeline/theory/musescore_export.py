"""Headless portable MuseScore 4 exporter (-j batch with direct -o fallback and Chinese-path safety)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from backend.paths import get_safe_cli_path


def export_musescore_batch(musescore_exe: Path, jobs: list[tuple[Path, list[Path]]], timeout_sec: int = 180) -> list[str]:
    """Convert MusicXML inputs into .mscz / .pdf via portable MuseScore 4 CLI."""
    warnings: list[str] = []
    if not musescore_exe.is_file():
        return ["未找到便携 MuseScore 4，已跳过 PDF/.mscz 排版导出"]
    if not jobs:
        return []

    batch_data = []
    work_dir = jobs[0][0].parent
    for src_xml, out_paths in jobs:
        if not src_xml.exists():
            continue
        batch_data.append({
            "in": src_xml.resolve().as_posix(),
            "out": [p.resolve().as_posix() for p in out_paths],
        })
    if not batch_data:
        return []

    job_json = work_dir / "_mscore_batch.json"
    job_json.write_bytes(json.dumps(batch_data, indent=2, ensure_ascii=False).encode("utf-8"))
    try:
        subprocess.run(
            [str(musescore_exe), "-j", str(job_json.resolve())],
            capture_output=True, text=True, timeout=timeout_sec,
        )
    except Exception as e:
        warnings.append(f"MuseScore 批处理异常: {e}")
    finally:
        job_json.unlink(missing_ok=True)

    # Verify every target exists; fall back to direct `-o` for any missing file
    for src_xml, out_paths in jobs:
        if not src_xml.exists():
            continue
        src_str = str(src_xml.resolve())
        for out_p in out_paths:
            if out_p.exists() and out_p.stat().st_size > 100:
                continue
            try:
                r = subprocess.run(
                    [str(musescore_exe), "-o", str(out_p.resolve()), src_str],
                    capture_output=True, text=True, timeout=90,
                )
                if not (out_p.exists() and out_p.stat().st_size > 100):
                    warnings.append(f"MuseScore 导出 {out_p.name} 失败 (rc={r.returncode})")
            except Exception as e:
                warnings.append(f"MuseScore 导出 {out_p.name} 异常: {e}")
    return warnings
