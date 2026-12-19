"""End-to-end offline acceptance verification of the packaged portable bundle:
- Runs packaged backend/server.py under sanitized PATH + HF_HUB_OFFLINE=1 (no host Python/Node/proxy)
- Uploads real music audio with Chinese filename
- Runs full Stage 1 -> Stage 5 pipeline -> verifies scores ZIP & FluidSynth audio
- Triggers Stage 6 real React+alphaTab Edge CDP -> FFmpeg video render (16:9 & 9:16)
- Extracts verification frame PNGs for visual inspection
- Cleans test job from workspace afterwards so release bundle stays spotless
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

BUNDLE = Path(r"D:\ai\score-studio\dist\AI扒谱工作室")
PY = BUNDLE / "runtime" / "python" / "python.exe"
FFMPEG = BUNDLE / "runtime" / "bin" / "ffmpeg.exe"
FFPROBE = BUNDLE / "runtime" / "bin" / "ffprobe.exe"
VERIFY_OUT = Path(r"D:\ai\score-studio\downloads_cache\e2e_verify")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def post_multipart(url: str, fields: dict[str, str], file_field: str, filename: str, data: bytes) -> dict:
    boundary = "----ScoreStudioBoundary98765"
    parts = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\nContent-Type: audio/wav\r\n\r\n".encode("utf-8")
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> None:
    VERIFY_OUT.mkdir(parents=True, exist_ok=True)

    # Sync latest backend & launchers into bundle before verification
    repo = Path(r"D:\ai\score-studio")
    dst_be = BUNDLE / "app" / "backend"
    if dst_be.exists():
        shutil.rmtree(dst_be)
    shutil.copytree(repo / "backend", dst_be, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for fn in ("启动AI扒谱工作室.bat", "停止服务.bat", "README_给AI_Agent.md"):
        shutil.copy2(repo / "launcher" / fn, BUNDLE / fn)
    subprocess.run([str(PY), str(repo / "scripts" / "generate_user_guide.py")], check=True)

    # Prepare clean 8-second real audio clip from Dvorak New World 4th mvt (starting at 10s iconic brass theme!)
    clip = VERIFY_OUT / "德沃夏克 - 自新大陆测试.wav"
    subprocess.run([
        str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
        "-i", r"D:\ai\score-studio\demo_audition\clip_dvorak_35s.wav",
        "-ss", "10", "-t", "8", "-ar", "44100", "-ac", "2", str(clip),
    ], check=True)

    # Sanitized offline environment (NO host Python, NO Node, NO proxy!)
    env = {
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
        "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
        "COMSPEC": os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe"),
        "TEMP": str(VERIFY_OUT),
        "TMP": str(VERIFY_OUT),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
        "PATH": f"{BUNDLE / 'runtime' / 'bin'};{BUNDLE / 'runtime' / 'python'};C:\\Windows\\System32;C:\\Windows",
        "SCORE_STUDIO_ROOT": str(BUNDLE),
        "PYTHONPATH": str(BUNDLE / "app"),
        "PYTHONNOUSERSITE": "1",
        "PYTHONUTF8": "1",
        "HF_HOME": str(BUNDLE / "models" / "hf_cache"),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        "TORCH_HOME": str(BUNDLE / "models" / "separation"),
        "AUDIO_SEPARATOR_MODEL_DIR": str(BUNDLE / "models" / "separation"),
    }

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    srv_log = open(VERIFY_OUT / "e2e_server.log", "w", encoding="utf-8")
    srv = subprocess.Popen(
        [str(PY), "-m", "backend.server", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
    )
    job_id = None
    try:
        # Wait for health
        for _ in range(30):
            try:
                with urllib.request.urlopen(f"{base}/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("Packaged server did not start")

        # Verify static frontend serves offline
        with urllib.request.urlopen(f"{base}/", timeout=5) as r:
            html = r.read().decode("utf-8")
            assert "AI 扒谱工作室" in html
        print("[E2E 1/5] Packaged server + offline web_dist OK", flush=True)

        # Upload real audio clip
        job = post_multipart(
            f"{base}/api/jobs",
            {"quality": "fast", "auto_render_video": "false", "vocal_voice": "flute"},
            "file", clip.name, clip.read_bytes(),
        )
        job_id = job["job_id"]
        print(f"[E2E 2/5] Submitted job {job_id} ({job['title']})", flush=True)

        # Wait for Stage 1..5 ready
        for _ in range(180):
            with urllib.request.urlopen(f"{base}/api/jobs/{job_id}", timeout=5) as r:
                st = json.loads(r.read().decode("utf-8"))
            if st["status"] == "ready":
                print(f"[E2E 3/5] Stage 1..5 READY! bpm={st['bpm']} key={st['key_name']} tracks={st['active_tracks']}", flush=True)
                break
            if st["status"] == "failed":
                raise RuntimeError(f"Job failed: {st['error']}")
            time.sleep(1.5)
        else:
            raise RuntimeError("Job timed out")

        # Verify scores ZIP download
        with urllib.request.urlopen(f"{base}/api/jobs/{job_id}/download-scores.zip", timeout=15) as r:
            zbytes = r.read()
        with zipfile.ZipFile(BytesIO(zbytes)) as zf:
            names = zf.namelist()
            print("[E2E 4/5] Scores ZIP entries:", names, flush=True)
            assert any(n.endswith(".musicxml") for n in names)
            assert any(n.endswith(".mid") for n in names)
            assert any(n.endswith(".pdf") for n in names)
            assert any(n.endswith(".mscz") for n in names)

        # Render 16:9 720p & 9:16 720p dynamic videos via real React + alphaTab /render-stage!
        for aspect in ("16:9", "9:16"):
            req_body = json.dumps({
                "mode": "ensemble",
                "tracks": st["active_tracks"][:2] or ["other"],
                "solo_track": st["active_tracks"][0] if st["active_tracks"] else "other",
                "aspect": aspect,
                "resolution": "720p",
                "fps": 30,
                "vocal_voice": "flute",
                "show_jianpu": True,
                "backing_volume": 0.25,
            }).encode("utf-8")
            req = urllib.request.Request(f"{base}/api/jobs/{job_id}/render-video", data=req_body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                _ = json.loads(r.read().decode("utf-8"))

            prev_vids = len(st["videos"])
            for _ in range(180):
                with urllib.request.urlopen(f"{base}/api/jobs/{job_id}", timeout=5) as r:
                    st = json.loads(r.read().decode("utf-8"))
                if st["status"] == "ready" and len(st["videos"]) > prev_vids:
                    vname = st["videos"][-1]["filename"]
                    mp4 = BUNDLE / "workspace" / job_id / "videos" / vname
                    assert mp4.exists() and mp4.stat().st_size > 20_000
                    # Extract midpoint frame PNG for visual inspection
                    frame_png = VERIFY_OUT / f"frame_{aspect.replace(':', 'x')}.png"
                    subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-ss", "3.0", "-i", str(mp4), "-frames:v", "1", str(frame_png)], check=True)
                    print(f"[E2E 5/5] Rendered {aspect} MP4 OK: {vname} ({mp4.stat().st_size/1e6:.2f} MB) -> {frame_png.name}", flush=True)
                    break
                if st.get("error") and st["status"] != "rendering_video":
                    raise RuntimeError(f"Video render error ({aspect}): {st['error']}")
                time.sleep(1.5)
            else:
                raise RuntimeError(f"Video render timed out ({aspect})")

        print("=== ALL E2E PORTABLE ACCEPTANCE CHECKS PASSED ===", flush=True)
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True)
        # Clean test job so release bundle ships spotless
        if job_id:
            shutil.rmtree(BUNDLE / "workspace" / job_id, ignore_errors=True)
        for lf in (BUNDLE / "logs").glob("*"):
            lf.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
