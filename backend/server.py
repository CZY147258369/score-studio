"""Ultra-lightweight FastAPI web server (< 80 MB RAM, strictly zero torch/onnx/whisper imports)."""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.models import JobConfig, TimelineData, TrackName, VideoRenderRequest, VocalVoice
from backend.paths import resolve_runtime_paths
from backend.pipeline.orchestrator import PipelineOrchestrator
from backend.pipeline.theory.score_builder import build_musicxml

ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma", ".opus"}


def create_app(
    bundle_root: Path | None = None,
    workspace_override: Path | None = None,
    server_port: int = 18765,
    auto_start_worker: bool = True,
) -> FastAPI:
    paths = resolve_runtime_paths(bundle_root)
    orch = PipelineOrchestrator(paths, workspace_dir=workspace_override, server_port=server_port, auto_start=auto_start_worker)

    app = FastAPI(title="AI 扒谱工作室 ScoreStudio", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": "1.0.0"}

    @app.get("/api/system")
    def system_info():
        hw = orch.get_hardware()
        return hw.model_dump()

    @app.get("/api/jobs")
    def list_jobs():
        return [j.model_dump() for j in orch.list_jobs()]

    @app.post("/api/jobs")
    async def create_job(
        file: UploadFile = File(...),
        quality: str = Form("high"),
        auto_render_video: bool = Form(False),
        vocal_voice: str = Form("flute"),
    ):
        fname = file.filename or "audio.wav"
        ext = Path(fname).suffix.lower()
        if ext not in ALLOWED_AUDIO_EXTS:
            raise HTTPException(status_code=400, detail=f"不支持的音频格式「{ext}」，请上传 MP3 / WAV / FLAC / M4A / OGG 文件。")
        data = await file.read()
        if len(data) < 4:
            raise HTTPException(status_code=400, detail="上传的音频文件为空，请重新选择。")
        cfg = JobConfig(
            source_filename=fname,
            quality="fast" if quality == "fast" else "high",
            auto_render_video=bool(auto_render_video),
            vocal_voice=vocal_voice if vocal_voice in ("flute", "violin", "synth_lead", "choir") else "flute",
        )
        state = orch.create_job(fname, data, cfg)
        return state.model_dump()

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        st = orch.load_state(job_id)
        if not st:
            raise HTTPException(status_code=404, detail="找不到该任务")
        # Include live Stage 6 video progress if active
        vprog = orch.workspace_dir / job_id / "videos" / "video_progress.json"
        out = st.model_dump()
        if st.status == "rendering_video" and vprog.exists():
            try:
                vp = json.loads(vprog.read_text(encoding="utf-8"))
                out["progress"]["percent"] = vp.get("percent", out["progress"]["percent"])
                out["progress"]["message"] = f"正在逐帧渲染视频 ({vp.get('frame', 0)}/{vp.get('total_frames', 0)} 帧)"
            except Exception:
                pass
        return out

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str):
        async def gen():
            last_payload = ""
            for _ in range(1800):
                st = orch.load_state(job_id)
                if not st:
                    yield f"data: {json.dumps({'error': 'not_found'})}\n\n"
                    break
                payload = json.dumps(get_job(job_id), ensure_ascii=False)
                if payload != last_payload:
                    yield f"data: {payload}\n\n"
                    last_payload = payload
                if st.status in ("ready", "failed", "cancelled"):
                    break
                await asyncio.sleep(0.8)
        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        if not orch.cancel_job(job_id):
            raise HTTPException(status_code=404, detail="找不到该任务")
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str):
        st = orch.enqueue_retry(job_id)
        if not st:
            raise HTTPException(status_code=404, detail="找不到该任务")
        return st.model_dump()

    @app.delete("/api/jobs/{job_id}")
    def delete_job(job_id: str):
        orch.cancel_job(job_id)
        d = orch.workspace_dir / job_id
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        return {"ok": True}

    @app.get("/api/jobs/{job_id}/timeline")
    def get_timeline(job_id: str):
        p = orch.workspace_dir / job_id / "scores" / "timeline.json"
        if not p.exists():
            raise HTTPException(status_code=404, detail="乐谱时间轴尚未生成")
        return Response(content=p.read_bytes(), media_type="application/json")

    @app.get("/api/jobs/{job_id}/score.musicxml")
    def get_score_musicxml(
        job_id: str,
        tracks: str = Query("", description="Comma-separated track names"),
        jianpu: int = Query(0),
        compact: int = Query(0),
    ):
        p = orch.workspace_dir / job_id / "scores" / "timeline.json"
        if not p.exists():
            raise HTTPException(status_code=404, detail="乐谱尚未生成")
        tl = TimelineData(**json.loads(p.read_text(encoding="utf-8")))
        req_tracks: list[TrackName] = [t.strip() for t in tracks.split(",") if t.strip() in tl.tracks] if tracks else list(tl.tracks)
        xml_str = build_musicxml(tl, req_tracks, include_jianpu=bool(jianpu), compact_single_staff=bool(compact))
        return Response(content=xml_str.encode("utf-8"), media_type="application/xml")

    @app.get("/api/jobs/{job_id}/audio/{filename}")
    def get_audio(job_id: str, filename: str):
        safe_name = Path(filename).name
        for sub in ("synth", "stems", "audio"):
            p = orch.workspace_dir / job_id / sub / safe_name
            if p.is_file():
                return FileResponse(p, media_type="audio/wav")
        raise HTTPException(status_code=404, detail="找不到音频文件")

    @app.post("/api/jobs/{job_id}/vocal-voice")
    def switch_vocal_voice(job_id: str, voice: VocalVoice = Query("flute")):
        job_dir = orch.workspace_dir / job_id
        if not (job_dir / "scores" / "timeline.json").exists():
            raise HTTPException(status_code=404, detail="请先完成扒谱")
        orch._run_subprocess(job_id, ["-m", "backend.pipeline.stage5_synth", "--job-dir", str(job_dir), "--vocal-voice", voice, "--only-vocal"])
        st = orch.load_state(job_id)
        if st:
            st.config.vocal_voice = voice
            orch.save_state(st)
        return {"ok": True, "vocal_voice": voice, "audio_url": f"/api/jobs/{job_id}/audio/vocals_{voice}.wav"}

    @app.post("/api/jobs/{job_id}/render-video")
    def render_video(job_id: str, req: VideoRenderRequest):
        st = orch.enqueue_video(job_id, req)
        if not st:
            raise HTTPException(status_code=404, detail="找不到该任务")
        return st.model_dump()

    @app.get("/api/jobs/{job_id}/videos/{filename}")
    def get_video(job_id: str, filename: str):
        p = orch.workspace_dir / job_id / "videos" / Path(filename).name
        if not p.is_file():
            raise HTTPException(status_code=404, detail="找不到视频文件")
        return FileResponse(p, media_type="video/mp4", filename=p.name)

    @app.get("/api/jobs/{job_id}/download-scores.zip")
    def download_scores_zip(job_id: str):
        scores_dir = orch.workspace_dir / job_id / "scores"
        if not scores_dir.exists():
            raise HTTPException(status_code=404, detail="乐谱尚未生成")
        st = orch.load_state(job_id)
        title = (st.title if st else job_id).replace("/", "_").replace("\\", "_")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(scores_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in (".pdf", ".mscz", ".musicxml", ".mid"):
                    zf.write(f, arcname=f"{title}_乐谱包/{f.name}")
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="scores_{job_id}.zip"'},
        )

    @app.post("/api/jobs/{job_id}/open-folder")
    def open_folder(job_id: str, subfolder: str = Query("videos")):
        target = orch.workspace_dir / job_id / subfolder
        if not target.exists():
            target = orch.workspace_dir / job_id
        if os.name == "nt" and target.exists():
            subprocess.Popen(["explorer.exe", str(target)])
        return {"ok": True, "path": str(target)}

    # Serve pre-built offline frontend static bundle
    if paths.web_dist_dir.exists():
        assets_dir = paths.web_dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
        font_dir = paths.web_dist_dir / "font"
        if font_dir.exists():
            app.mount("/font", StaticFiles(directory=str(font_dir)), name="font")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str):
            candidate = paths.web_dist_dir / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            index = paths.web_dist_dir / "index.html"
            if index.is_file():
                return FileResponse(index)
            return PlainTextResponse("前端静态文件尚未构建 (web_dist/index.html 缺失)", status_code=503)

    return app


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18765)
    args = ap.parse_args()

    paths = resolve_runtime_paths()
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    (paths.logs_dir / "server.pid").write_text(str(os.getpid()), encoding="utf-8")

    app = create_app(server_port=args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
