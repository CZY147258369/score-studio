"""Strict single-worker serial subprocess orchestrator with checkpoint resume and process-tree kill."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from backend.hardware import detect_hardware, get_available_ram_gb
from backend.models import HardwareProfile, JobConfig, JobState, StageProgress, VideoRenderRequest, VocalVoice
from backend.paths import RuntimePaths, build_offline_env

STAGE_NAMES = {
    1: "多轨音频分离",
    2: "分乐器专职扒谱",
    3: "人声歌词识别与对齐",
    4: "乐理清洗与全格式制谱",
    5: "真实采样音色演奏渲染",
    6: "动态演奏视频渲染",
}


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except Exception:
            pass


class PipelineOrchestrator:
    def __init__(self, paths: RuntimePaths, workspace_dir: Path | None = None, server_port: int = 18765, auto_start: bool = True):
        self.paths = paths
        self.workspace_dir = workspace_dir or paths.workspace_dir
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.server_port = server_port
        self._hw_cache: HardwareProfile | None = None
        self._queue: queue.Queue[tuple[str, str, dict]] = queue.Queue()
        self._lock = threading.Lock()
        self._active_proc: subprocess.Popen | None = None
        self._active_job_id: str | None = None
        self._cancelled_jobs: set[str] = set()
        self._stop = False
        if auto_start:
            self._worker = threading.Thread(target=self._run_loop, daemon=True, name="score-studio-serial-worker")
            self._worker.start()

    def get_hardware(self) -> HardwareProfile:
        if self._hw_cache is None:
            self._hw_cache = detect_hardware(self.paths.ffmpeg_exe, self.paths.python_exe)
        else:
            self._hw_cache.ram_free_gb = get_available_ram_gb()
        return self._hw_cache

    def _state_path(self, job_id: str) -> Path:
        return self.workspace_dir / job_id / "state.json"

    def save_state(self, state: JobState) -> None:
        state.updated_at = _now_iso()
        p = self._state_path(state.job_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(p)

    def load_state(self, job_id: str) -> JobState | None:
        p = self._state_path(job_id)
        if not p.exists():
            return None
        try:
            return JobState(**json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            return None

    def list_jobs(self) -> list[JobState]:
        jobs: list[JobState] = []
        for d in sorted(self.workspace_dir.iterdir(), reverse=True):
            if d.is_dir() and (d / "state.json").exists():
                st = self.load_state(d.name)
                if st:
                    jobs.append(st)
        return jobs

    def create_job(self, source_filename: str, audio_bytes: bytes, config: JobConfig) -> JobState:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_id = f"job_{ts}_{int(time.time() * 1000) % 10000:04d}"
        job_dir = self.workspace_dir / job_id
        (job_dir / "input").mkdir(parents=True, exist_ok=True)
        ext = Path(source_filename).suffix.lower() or ".wav"
        src_path = job_dir / "input" / f"source{ext}"
        src_path.write_bytes(audio_bytes)

        title = Path(source_filename).stem.strip() or job_id
        state = JobState(
            job_id=job_id,
            title=title,
            config=config,
            status="queued",
            completed_stage=0,
            progress=StageProgress(stage=0, stage_name="排队中", percent=0.0, message="等待串行引擎启动..."),
            created_at=_now_iso(),
            updated_at=_now_iso(),
        )
        self.save_state(state)
        self._queue.put(("pipeline", job_id, {}))
        return state

    def enqueue_retry(self, job_id: str) -> JobState | None:
        state = self.load_state(job_id)
        if not state:
            return None
        self._cancelled_jobs.discard(job_id)
        state.status = "queued"
        state.error = None
        state.progress = StageProgress(stage=state.completed_stage, stage_name="准备断点续跑", percent=state.completed_stage * 18.0, message="已加入串行队列")
        self.save_state(state)
        self._queue.put(("pipeline", job_id, {}))
        return state

    def enqueue_video(self, job_id: str, req: VideoRenderRequest) -> JobState | None:
        state = self.load_state(job_id)
        if not state:
            return None
        state.status = "rendering_video"
        state.error = None
        state.progress = StageProgress(stage=6, stage_name="动态演奏视频渲染", percent=1.0, message="视频渲染已入队...")
        self.save_state(state)
        self._queue.put(("video", job_id, req.model_dump()))
        return state

    def cancel_job(self, job_id: str) -> bool:
        self._cancelled_jobs.add(job_id)
        with self._lock:
            if self._active_job_id == job_id and self._active_proc is not None and self._active_proc.poll() is None:
                _kill_tree(self._active_proc.pid)
        state = self.load_state(job_id)
        if state:
            state.status = "cancelled"
            state.progress = StageProgress(stage=state.completed_stage, stage_name="已取消", percent=0.0, message="用户已取消任务")
            self.save_state(state)
            return True
        return False

    def _run_subprocess(self, job_id: str, args: list[str], extra_env: dict[str, str] | None = None) -> None:
        env = build_offline_env(self.paths, extra=extra_env)
        # Ensure project root is on PYTHONPATH in both packaged and dev layouts
        pkg_root = str(self.paths.app_dir) if (self.paths.app_dir / "backend").exists() else str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = pkg_root + (";" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        proc = subprocess.Popen(
            [str(self.paths.python_exe), "-u", *args],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation_flags,
        )
        with self._lock:
            self._active_proc = proc
            self._active_job_id = job_id
        log_file = self.workspace_dir / job_id / "pipeline.log"
        tail: list[str] = []
        try:
            assert proc.stdout is not None
            with open(log_file, "a", encoding="utf-8") as lf:
                for line in proc.stdout:
                    lf.write(line)
                    tail.append(line.rstrip())
                    if len(tail) > 25:
                        tail.pop(0)
            proc.wait()
            if job_id in self._cancelled_jobs:
                raise RuntimeError("CANCELLED")
            if proc.returncode != 0:
                raise RuntimeError(f"子进程失败 (rc={proc.returncode}): " + " | ".join(tail[-5:]))
        finally:
            with self._lock:
                self._active_proc = None
                self._active_job_id = None

    def _execute_pipeline(self, job_id: str) -> None:
        state = self.load_state(job_id)
        if not state or job_id in self._cancelled_jobs:
            return
        hw = self.get_hardware()
        job_dir = self.workspace_dir / job_id
        input_files = list((job_dir / "input").glob("source*"))
        if not input_files:
            state.status = "failed"
            state.error = "找不到源音频文件"
            self.save_state(state)
            return
        src_audio = input_files[0]

        state.status = "running"
        self.save_state(state)

        try:
            # Stage 1: Separate
            if state.completed_stage < 1:
                state.progress = StageProgress(stage=1, stage_name=STAGE_NAMES[1], percent=10.0, message="正在分离人声与 5 路乐器音轨...")
                self.save_state(state)
                self._run_subprocess(job_id, ["-m", "backend.pipeline.stage1_separate", "--input", str(src_audio), "--job-dir", str(job_dir), "--quality", state.config.quality, "--device", hw.device])
                stems_m = json.loads((job_dir / "stems" / "stems_manifest.json").read_text(encoding="utf-8"))
                state.duration_sec = float(stems_m.get("duration_sec", 0.0))
                state.completed_stage = 1
                self.save_state(state)

            # Stage 2: Transcribe
            if state.completed_stage < 2:
                state.progress = StageProgress(stage=2, stage_name=STAGE_NAMES[2], percent=32.0, message="正在逐乐器专职扒谱（单模型串行，保护内存）...")
                self.save_state(state)
                self._run_subprocess(job_id, ["-m", "backend.pipeline.stage2_transcribe", "--job-dir", str(job_dir), "--quality", state.config.quality, "--device", hw.device])
                state.completed_stage = 2
                self.save_state(state)

            # Stage 3: Lyrics
            if state.completed_stage < 3:
                state.progress = StageProgress(stage=3, stage_name=STAGE_NAMES[3], percent=54.0, message="正在识别人声歌词并动态对齐到音符下方...")
                self.save_state(state)
                self._run_subprocess(job_id, ["-m", "backend.pipeline.stage3_lyrics", "--job-dir", str(job_dir), "--quality", state.config.quality, "--device", hw.device])
                state.completed_stage = 3
                self.save_state(state)

            # Stage 4: Theory + MusicXML + MuseScore PDF/.mscz
            if state.completed_stage < 4:
                state.progress = StageProgress(stage=4, stage_name=STAGE_NAMES[4], percent=74.0, message="正在执行乐理清洗、吉他把位优化、简谱转换与 PDF/.mscz 排版...")
                self.save_state(state)
                self._run_subprocess(job_id, ["-m", "backend.pipeline.stage4_theory", "--job-dir", str(job_dir), "--title", state.title])
                tl = json.loads((job_dir / "scores" / "timeline.json").read_text(encoding="utf-8"))
                state.bpm = float(tl.get("bpm", 120.0))
                state.key_name = str(tl.get("key_name", "C major"))
                state.time_sig = str(tl.get("time_sig", "4/4"))
                state.active_tracks = tl.get("tracks", [])
                state.completed_stage = 4
                self.save_state(state)

            # Stage 5: Realistic SoundFont Synthesis
            if state.completed_stage < 5:
                state.progress = StageProgress(stage=5, stage_name=STAGE_NAMES[5], percent=90.0, message="正在用内置高质感采样音色演奏并匹配原曲 A/B 响度...")
                self.save_state(state)
                self._run_subprocess(job_id, ["-m", "backend.pipeline.stage5_synth", "--job-dir", str(job_dir), "--vocal-voice", state.config.vocal_voice])
                state.completed_stage = 5
                self.save_state(state)

            state.status = "ready"
            state.progress = StageProgress(stage=5, stage_name="扒谱与采样演奏已就绪", percent=100.0, message="可立即试听、原曲 A/B 对比或导出动态演奏视频")
            self.save_state(state)

            if state.config.auto_render_video:
                default_tracks = state.active_tracks[:3] if state.active_tracks else ["piano"]
                req = VideoRenderRequest(mode="ensemble", tracks=default_tracks, aspect="16:9", resolution="720p", vocal_voice=state.config.vocal_voice)
                self._execute_video(job_id, req)

        except Exception as e:
            if str(e) == "CANCELLED" or job_id in self._cancelled_jobs:
                state.status = "cancelled"
                state.progress = StageProgress(stage=state.completed_stage, stage_name="已取消", percent=0.0, message="任务已取消")
            else:
                state.status = "failed"
                state.error = str(e)
                state.progress = StageProgress(stage=state.completed_stage, stage_name="执行出错", percent=0.0, message=str(e)[:200])
            self.save_state(state)

    def _execute_video(self, job_id: str, req: VideoRenderRequest) -> None:
        state = self.load_state(job_id)
        if not state:
            return
        hw = self.get_hardware()
        job_dir = self.workspace_dir / job_id
        videos_dir = job_dir / "videos"
        videos_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%H%M%S")
        tag = f"{req.mode}_{req.aspect.replace(':', 'x')}_{req.resolution}_{ts}"
        out_mp4 = videos_dir / f"{tag}.mp4"
        req_json = videos_dir / f"{tag}_req.json"
        req_json.write_text(req.model_dump_json(indent=2), encoding="utf-8")

        state.status = "rendering_video"
        state.progress = StageProgress(stage=6, stage_name=STAGE_NAMES[6], percent=5.0, message=f"正在渲染 {req.aspect} {req.resolution} 动态演奏视频...")
        self.save_state(state)

        try:
            args = [
                "-m", "backend.pipeline.stage6_video",
                "--job-dir", str(job_dir),
                "--server-url", f"http://127.0.0.1:{self.server_port}",
                "--request-json", str(req_json),
                "--out-mp4", str(out_mp4),
            ]
            if hw.nvenc_available:
                args.append("--nvenc")
            self._run_subprocess(job_id, args)
            state.videos.append({
                "filename": out_mp4.name,
                "mode": req.mode,
                "aspect": req.aspect,
                "resolution": req.resolution,
                "created_at": _now_iso(),
            })
            state.status = "ready"
            state.progress = StageProgress(stage=6, stage_name="视频渲染完成", percent=100.0, message=f"已生成 {out_mp4.name}")
            self.save_state(state)
        except Exception as e:
            state.status = "ready" if state.completed_stage >= 5 else "failed"
            state.error = f"视频渲染失败: {e}"
            state.progress = StageProgress(stage=6, stage_name="视频渲染失败", percent=0.0, message=str(e)[:200])
            self.save_state(state)

    def _run_loop(self) -> None:
        while not self._stop:
            try:
                kind, job_id, payload = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if kind == "pipeline":
                    self._execute_pipeline(job_id)
                elif kind == "video":
                    self._execute_video(job_id, VideoRenderRequest(**payload))
            finally:
                self._queue.task_done()
