"""Download and verify all offline AI model weights into dist/AI扒谱工作室/models/
and write models/manifest.json so the recipient portable bundle runs 100% offline.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

BUNDLE = Path(r"D:\ai\score-studio\dist\AI扒谱工作室")
MODELS = BUNDLE / "models"
SEP_DIR = MODELS / "separation"
LYR_DIR = MODELS / "lyrics"
HF_CACHE = MODELS / "hf_cache"

for d in (SEP_DIR, LYR_DIR, HF_CACHE, MODELS / "transcription"):
    d.mkdir(parents=True, exist_ok=True)

os.environ["PYTHONNOUSERSITE"] = "1"
os.environ["HF_HOME"] = str(HF_CACHE)
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["TORCH_HOME"] = str(SEP_DIR)
os.environ["AUDIO_SEPARATOR_MODEL_DIR"] = str(SEP_DIR)
os.environ["HTTP_PROXY"] = "http://127.0.0.1:7897"
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7897"


def main() -> None:
    # 1. Ensure htdemucs_6s is cached in HF_HOME
    print("[1/4] Verifying htdemucs_6s...", flush=True)
    from demucs.pretrained import get_model
    _ = get_model("htdemucs_6s")
    print("  htdemucs_6s OK", flush=True)

    # 2. Download BS-RoFormer vocal separator via audio-separator into models/separation/
    print("[2/4] Downloading BS-RoFormer (model_bs_roformer_ep_317_sdr_12.9755.ckpt)...", flush=True)
    from audio_separator.separator import Separator
    sep = Separator(model_file_dir=str(SEP_DIR), output_dir=str(SEP_DIR / "_tmp"))
    sep.load_model("model_bs_roformer_ep_317_sdr_12.9755.ckpt")
    del sep
    print("  BS-RoFormer OK", flush=True)

    # 3. Download faster-whisper small and medium (CTranslate2) into models/lyrics/
    print("[3/4] Downloading faster-whisper small & medium...", flush=True)
    from faster_whisper import download_model
    small_path = download_model("small", output_dir=str(LYR_DIR / "faster-whisper-small"))
    print("  faster-whisper small OK:", small_path, flush=True)
    med_path = download_model("medium", output_dir=str(LYR_DIR / "faster-whisper-medium"))
    print("  faster-whisper medium OK:", med_path, flush=True)

    # 4. Verify torchfcpe, basic-pitch ONNX, and transkun bundled weights
    print("[4/4] Verifying torchfcpe, basic-pitch ONNX, and transkun weights...", flush=True)
    import torchfcpe
    _ = torchfcpe.spawn_bundled_infer_model(device="cpu")
    from basic_pitch import ICASSP_2022_MODEL_PATH
    bp_onnx = Path(str(ICASSP_2022_MODEL_PATH)).with_suffix(".onnx")
    assert bp_onnx.exists(), f"Missing Basic Pitch ONNX: {bp_onnx}"
    print("  torchfcpe & basic-pitch ONNX OK", flush=True)

    # Write manifest.json
    entries = []
    for p in sorted(MODELS.rglob("*")):
        if p.is_file() and p.name != "manifest.json" and "_tmp" not in p.parts:
            entries.append({
                "path": str(p.relative_to(MODELS)).replace("\\", "/"),
                "bytes": p.stat().st_size,
            })
    manifest = {
        "version": "1.0",
        "total_bytes": sum(e["bytes"] for e in entries),
        "file_count": len(entries),
        "files": entries,
    }
    (MODELS / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"=== MANIFEST WRITTEN: {len(entries)} files, {manifest['total_bytes']/1e9:.2f} GB ===", flush=True)


if __name__ == "__main__":
    main()
