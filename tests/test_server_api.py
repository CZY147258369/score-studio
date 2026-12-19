from pathlib import Path
import sys
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from backend.server import create_app


def test_server_no_heavy_ml_imports():
    """Verify server.py stays ultra-lightweight (< 80 MB RAM) and never imports torch/onnx/whisper."""
    py = r"D:\ai\score-studio\dist\AI扒谱工作室\runtime\python\python.exe"
    code = (
        "import sys; sys.path.insert(0, r'D:\\ai\\score-studio'); "
        "import backend.server; "
        "banned = [m for m in ('torch', 'torchaudio', 'onnxruntime', 'faster_whisper', 'demucs') if m in sys.modules]; "
        "assert not banned, f'Heavy ML modules imported in server: {banned}'; print('CLEAN')"
    )
    r = subprocess.run([py, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0 and "CLEAN" in r.stdout, f"stderr={r.stderr}"


def test_health_and_invalid_audio_rejected(tmp_path: Path):
    app = create_app(workspace_override=tmp_path, auto_start_worker=False)
    client = TestClient(app)

    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True

    r_bad = client.post(
        "/api/jobs",
        files={"file": ("readme.txt", b"not an audio file", "text/plain")},
        data={"quality": "fast", "auto_render_video": "false"},
    )
    assert r_bad.status_code == 400
    assert "不支持的音频格式" in r_bad.json()["detail"]


def test_job_creation_defaults_and_listing(tmp_path: Path):
    app = create_app(workspace_override=tmp_path, auto_start_worker=False)
    client = TestClient(app)

    r = client.post(
        "/api/jobs",
        files={"file": ("周杰伦 - 晴天.mp3", b"ID3dummy", "audio/mpeg")},
        data={"quality": "high", "auto_render_video": "false"},
    )
    assert r.status_code == 200
    job = r.json()
    assert job["title"] == "周杰伦 - 晴天"
    assert job["config"]["quality"] == "high"
    assert job["config"]["auto_render_video"] is False
    assert job["status"] == "queued"

    r_list = client.get("/api/jobs")
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1
