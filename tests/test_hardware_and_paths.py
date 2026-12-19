from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models import HardwareProfile, JobConfig, JobState, VideoRenderRequest
from backend.paths import resolve_runtime_paths, build_offline_env, get_safe_cli_path
from backend.hardware import detect_hardware, get_available_ram_gb, find_browser_executable


def test_chinese_space_path_safe_resolution(tmp_path: Path):
    target_dir = tmp_path / "测试 音乐目录" / "AI 扒谱"
    target_dir.mkdir(parents=True)
    f = target_dir / "周杰伦 - 晴天 (Live).wav"
    f.write_bytes(b"RIFF0000WAVE")
    safe = get_safe_cli_path(f)
    assert Path(safe).exists()
    assert Path(safe).read_bytes() == b"RIFF0000WAVE"


def test_offline_env_isolated():
    bundle = Path(r"D:\ai\score-studio\dist\AI扒谱工作室")
    paths = resolve_runtime_paths(bundle)
    env = build_offline_env(paths)
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["TRANSFORMERS_OFFLINE"] == "1"
    assert str(bundle / "models") in env["HF_HOME"]
    assert str(bundle / "models") in env["TORCH_HOME"]
    assert str(bundle / "models") in env["AUDIO_SEPARATOR_MODEL_DIR"]
    assert "HTTP_PROXY" not in env
    assert "HTTPS_PROXY" not in env


def test_hardware_cpu_and_x264_fallback():
    bundle = Path(r"D:\ai\score-studio\dist\AI扒谱工作室")
    paths = resolve_runtime_paths(bundle)
    hw = detect_hardware(paths.ffmpeg_exe, paths.python_exe, force_cpu=True)
    assert isinstance(hw, HardwareProfile)
    assert hw.device == "cpu"
    assert hw.cuda_available is False
    assert hw.video_encoder == "libx264"
    assert hw.ram_free_gb > 0


def test_detect_hardware_live_gpu():
    bundle = Path(r"D:\ai\score-studio\dist\AI扒谱工作室")
    paths = resolve_runtime_paths(bundle)
    hw = detect_hardware(paths.ffmpeg_exe, paths.python_exe, force_cpu=False)
    assert hw.cuda_available is True
    assert hw.device == "cuda"
    assert "RTX" in hw.gpu_name or "NVIDIA" in hw.gpu_name
    assert hw.browser_exe is not None and Path(hw.browser_exe).exists()
    assert get_available_ram_gb() > 0
    assert find_browser_executable() is not None


def test_models_validation_defaults():
    cfg = JobConfig(source_filename="晴天.mp3")
    assert cfg.quality == "high"
    assert cfg.auto_render_video is False
    req = VideoRenderRequest()
    assert req.mode == "ensemble"
    assert req.aspect == "16:9"
    assert req.resolution == "720p"
    assert req.fps == 30
