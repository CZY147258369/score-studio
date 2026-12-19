"""Stage 6: Deterministic Windows Edge Headless CDP -> FFmpeg pipe video renderer.
- Zero PNG files written to disk
- Pure Stage 5 AI SoundFont audio (ensemble or solo + optional light AI backing)
- Supports 16:9 (1280x720 / 854x480) & 9:16 (720x1280 / 480x854) @ 30fps
- Automatic h264_nvenc -> libx264 fallback and guaranteed Edge process-tree cleanup
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import websockets

from backend.hardware import find_browser_executable
from backend.models import VideoRenderRequest
from backend.paths import RuntimePaths, resolve_runtime_paths

RESOLUTION_MAP: dict[tuple[str, str], tuple[int, int]] = {
    ("16:9", "720p"): (1280, 720),
    ("16:9", "480p"): (854, 480),
    ("9:16", "720p"): (720, 1280),
    ("9:16", "480p"): (480, 854),
}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except Exception:
            pass


def build_video_audio_mix(job_dir: Path, req: VideoRenderRequest, ffmpeg_exe: Path) -> Path:
    """Build Stage-5-only audio track for the exported video (never uses original.wav)."""
    synth_dir = job_dir / "synth"
    videos_dir = job_dir / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)
    out_wav = videos_dir / "_video_audio.wav"

    if req.mode == "ensemble":
        mix = synth_dir / "synth_mix.wav"
        if not mix.exists():
            raise RuntimeError("缺少 Stage 5 合成合奏音频 synth_mix.wav")
        shutil.copy2(mix, out_wav)
        return out_wav

    # Solo practice mode: primary solo track at 1.0 + optional lowered other AI tracks
    solo_name = f"vocals_{req.vocal_voice}.wav" if req.solo_track == "vocals" else f"{req.solo_track}.wav"
    solo_wav = synth_dir / solo_name
    if not solo_wav.exists():
        solo_wav = synth_dir / "synth_mix.wav"

    others: list[Path] = []
    if req.backing_volume > 0.01:
        for t in ("piano", "guitar", "bass", "drums", "other", f"vocals_{req.vocal_voice}"):
            fn = f"{t}.wav"
            p = synth_dir / fn
            if p.exists() and p.resolve() != solo_wav.resolve():
                others.append(p)

    if not others:
        shutil.copy2(solo_wav, out_wav)
        return out_wav

    cmd = [str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error", "-i", str(solo_wav)]
    for o in others:
        cmd += ["-i", str(o)]
    bg_vol = max(0.0, min(0.8, float(req.backing_volume)))
    weights = " ".join(["1.0"] + [f"{bg_vol:.2f}"] * len(others))
    cmd += [
        "-filter_complex", f"amix=inputs={1 + len(others)}:duration=longest:weights='{weights}':normalize=0,alimiter=limit=0.95",
        "-ar", "44100", "-ac", "2", str(out_wav),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return out_wav


def _start_ffmpeg_pipe(ffmpeg_exe: Path, audio_wav: Path, out_mp4: Path, fps: int, use_nvenc: bool) -> subprocess.Popen:
    vcodec = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23"] if use_nvenc else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22"]
    cmd = [
        str(ffmpeg_exe), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "pipe:0",
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        *vcodec,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


async def _cdp_render_loop(
    ws_url: str,
    width: int,
    height: int,
    fps: int,
    duration_sec: float,
    ffmpeg_proc: subprocess.Popen,
    progress_file: Path,
) -> None:
    msg_id = 0

    async def send(ws, method: str, params: dict | None = None) -> dict:
        nonlocal msg_id
        msg_id += 1
        cid = msg_id
        await ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            raw = await ws.recv()
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP {method} error: {data['error']}")
                return data.get("result", {})

    async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
        await send(ws, "Page.enable")
        await send(ws, "Runtime.enable")
        await send(ws, "Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": 1, "mobile": False,
        })

        # Wait for window.__SCORE_STUDIO_RENDER__.ready === true (up to 30s)
        deadline = time.time() + 30.0
        ready = False
        while time.time() < deadline:
            res = await send(ws, "Runtime.evaluate", {
                "expression": "Boolean(window.__SCORE_STUDIO_RENDER__ && window.__SCORE_STUDIO_RENDER__.ready)",
                "returnByValue": True,
            })
            if res.get("result", {}).get("value") is True:
                ready = True
                break
            await asyncio.sleep(0.2)
        if not ready:
            raise RuntimeError("视频渲染舞台未能在 30 秒内就绪")

        total_frames = max(1, int(round(duration_sec * fps)))
        assert ffmpeg_proc.stdin is not None
        for idx in range(total_frames):
            t = idx / float(fps)
            eval_res = await send(ws, "Runtime.evaluate", {
                "expression": f"window.__SCORE_STUDIO_RENDER__.seekTo({t:.5f})",
                "awaitPromise": True,
                "returnByValue": True,
            })
            if "exceptionDetails" in eval_res:
                raise RuntimeError(f"seekTo 渲染异常: {eval_res['exceptionDetails']}")
            shot = await send(ws, "Page.captureScreenshot", {"format": "jpeg", "quality": 90})
            jpeg_bytes = base64.b64decode(shot["data"])
            ffmpeg_proc.stdin.write(jpeg_bytes)
            if idx % 15 == 0 or idx == total_frames - 1:
                pct = round(100.0 * (idx + 1) / total_frames, 1)
                progress_file.write_text(json.dumps({"frame": idx + 1, "total_frames": total_frames, "percent": pct}), encoding="utf-8")


def render_video_cdp(
    job_dir: Path,
    server_url: str,
    req: VideoRenderRequest,
    out_mp4: Path,
    paths: RuntimePaths | None = None,
    use_nvenc: bool = False,
    max_duration_sec: float | None = None,
) -> Path:
    paths = paths or resolve_runtime_paths()
    browser_exe = find_browser_executable()
    if browser_exe is None:
        raise RuntimeError("未检测到 Microsoft Edge 或 Chrome 浏览器，无法渲染动态演奏视频")

    tl = json.loads((job_dir / "scores" / "timeline.json").read_text(encoding="utf-8"))
    duration_sec = float(tl.get("duration_sec", 30.0))
    if max_duration_sec is not None:
        duration_sec = min(duration_sec, max_duration_sec)

    width, height = RESOLUTION_MAP.get((req.aspect, req.resolution), (1280, 720))
    audio_wav = build_video_audio_mix(job_dir, req, paths.ffmpeg_exe)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    progress_file = job_dir / "videos" / "video_progress.json"

    qs = urllib.parse.urlencode({
        "job": job_dir.name,
        "mode": req.mode,
        "tracks": ",".join(req.tracks),
        "solo": req.solo_track,
        "aspect": req.aspect,
        "w": str(width),
        "h": str(height),
        "jianpu": "1" if req.show_jianpu else "0",
    })
    stage_url = f"{server_url.rstrip('/')}/render-stage?{qs}"

    port = _find_free_port()
    tmp_profile = Path(tempfile.mkdtemp(prefix="score_edge_"))
    edge_cmd = [
        str(browser_exe),
        "--headless=new",
        "--disable-gpu-sandbox",
        "--hide-scrollbars",
        "--mute-audio",
        "--no-first-run",
        "--no-default-browser-check",
        f"--window-size={width},{height}",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={tmp_profile}",
        stage_url,
    ]

    edge_proc = subprocess.Popen(edge_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ff_proc: subprocess.Popen | None = None
    try:
        # Wait for CDP JSON target list
        ws_url = None
        deadline = time.time() + 15.0
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                    tabs = json.loads(r.read().decode("utf-8"))
                for tab in tabs:
                    if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl"):
                        ws_url = tab["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Edge 无头 CDP 调试端口未能启动")

        # Try requested encoder; fallback to libx264 on NVENC failure
        attempts = [True, False] if use_nvenc else [False]
        last_err: Exception | None = None
        for nv in attempts:
            ff_proc = _start_ffmpeg_pipe(paths.ffmpeg_exe, audio_wav, out_mp4, req.fps, use_nvenc=nv)
            try:
                asyncio.run(_cdp_render_loop(ws_url, width, height, req.fps, duration_sec, ff_proc, progress_file))
                if ff_proc.stdin:
                    ff_proc.stdin.close()
                _, err_bytes = ff_proc.communicate(timeout=60)
                if ff_proc.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 1000:
                    last_err = None
                    break
                last_err = RuntimeError(f"FFmpeg 编码失败 (nvenc={nv}, rc={ff_proc.returncode}): {err_bytes.decode('utf-8', 'ignore')[-300:]}")
            except Exception as e:
                last_err = e
                if ff_proc.poll() is None:
                    ff_proc.kill()
        if last_err is not None:
            raise last_err
        return out_mp4
    finally:
        if ff_proc is not None and ff_proc.poll() is None:
            ff_proc.kill()
        _kill_process_tree(edge_proc.pid)
        shutil.rmtree(tmp_profile, ignore_errors=True)
        audio_wav.unlink(missing_ok=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--server-url", required=True)
    ap.add_argument("--request-json", required=True)
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--nvenc", action="store_true")
    args = ap.parse_args()
    req = VideoRenderRequest(**json.loads(Path(args.request_json).read_text(encoding="utf-8")))
    render_video_cdp(Path(args.job_dir), args.server_url, req, Path(args.out_mp4), use_nvenc=args.nvenc)
    print(f"[STAGE6 OK] {args.out_mp4}", flush=True)


if __name__ == "__main__":
    main()
