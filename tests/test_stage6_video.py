from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import subprocess
import sys
import threading
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models import VideoRenderRequest
from backend.paths import resolve_runtime_paths
from backend.pipeline.stage6_video import build_video_audio_mix, render_video_cdp

MOCK_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#141416;overflow:hidden;}</style></head>
<body><canvas id="c" width="1280" height="720"></canvas>
<script>
const c = document.getElementById('c');
const ctx = c.getContext('2d');
const params = new URLSearchParams(location.search);
const w = parseInt(params.get('w') || '1280', 10);
const h = parseInt(params.get('h') || '720', 10);
c.width = w; c.height = h;
window.__SCORE_STUDIO_RENDER__ = {
  ready: true,
  durationSec: 2.0,
  seekTo: async (t) => {
    ctx.fillStyle = '#141416';
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = '#f59e0b';
    ctx.fillRect(Math.floor((t / 2.0) * (w - 80)), Math.floor(h * 0.4), 80, 80);
    ctx.fillStyle = '#faf8f4';
    ctx.font = '32px sans-serif';
    ctx.fillText('t=' + t.toFixed(2), 40, 60);
    await new Promise(r => requestAnimationFrame(r));
  }
};
</script></body></html>"""


def _start_mock_server():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(MOCK_HTML.encode("utf-8"))
        def log_message(self, *args): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{port}"


def _prepare_synth_job(job_dir: Path):
    (job_dir / "synth").mkdir(parents=True)
    (job_dir / "scores").mkdir(parents=True)
    sr = 44100
    t = np.linspace(0, 2.0, sr * 2, endpoint=False)
    sig = np.stack([0.2 * np.sin(2 * np.pi * 440 * t)] * 2, axis=-1).astype(np.float32)
    sf.write(str(job_dir / "synth" / "synth_mix.wav"), sig, sr, subtype="PCM_16")
    sf.write(str(job_dir / "synth" / "piano.wav"), sig, sr, subtype="PCM_16")
    sf.write(str(job_dir / "synth" / "drums.wav"), sig * 0.5, sr, subtype="PCM_16")
    (job_dir / "scores" / "timeline.json").write_text(
        json.dumps({"title": "test", "duration_sec": 2.0, "bpm": 120.0, "key_name": "C major", "time_sig": "4/4", "tracks": ["piano", "drums"], "notes": []}),
        encoding="utf-8",
    )


def test_video_audio_mix_only_stage5(tmp_path: Path):
    _prepare_synth_job(tmp_path)
    paths = resolve_runtime_paths()
    req = VideoRenderRequest(mode="solo", solo_track="piano", backing_volume=0.25)
    mix_wav = build_video_audio_mix(tmp_path, req, paths.ffmpeg_exe)
    assert mix_wav.exists()
    assert mix_wav.parent == tmp_path / "videos"


def test_cdp_render_landscape_and_portrait_mp4(tmp_path: Path):
    _prepare_synth_job(tmp_path)
    paths = resolve_runtime_paths()
    srv, base_url = _start_mock_server()
    try:
        for aspect, exp_w, exp_h in [("16:9", 1280, 720), ("9:16", 720, 1280)]:
            req = VideoRenderRequest(mode="ensemble", aspect=aspect, resolution="720p", fps=30)
            out_mp4 = tmp_path / "videos" / f"out_{aspect.replace(':', 'x')}.mp4"
            render_video_cdp(tmp_path, base_url, req, out_mp4, paths=paths, use_nvenc=False, max_duration_sec=2.0)
            assert out_mp4.exists() and out_mp4.stat().st_size > 10_000
            r = subprocess.run(
                [str(paths.ffprobe_exe), "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height,r_frame_rate,codec_name", "-of", "json", str(out_mp4)],
                capture_output=True, text=True, check=True,
            )
            st = json.loads(r.stdout)["streams"][0]
            assert st["width"] == exp_w and st["height"] == exp_h
            assert st["codec_name"] == "h264"
            assert st["r_frame_rate"] == "30/1"
            assert list((tmp_path / "videos").glob("*.png")) == []
    finally:
        srv.shutdown()
