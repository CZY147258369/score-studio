"""Shared Pydantic data contracts across ScoreStudio backend, pipeline stages, and web API."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

QualityPreset = Literal["fast", "high"]
TrackName = Literal["piano", "guitar", "bass", "drums", "vocals", "other"]
VocalVoice = Literal["flute", "violin", "synth_lead", "choir"]
AspectRatio = Literal["16:9", "9:16"]
VideoResolution = Literal["720p", "480p"]
JobStatus = Literal["queued", "running", "ready", "rendering_video", "failed", "cancelled"]

ALL_TRACKS: tuple[TrackName, ...] = ("vocals", "piano", "guitar", "bass", "drums", "other")

TRACK_LABELS_ZH: dict[TrackName, str] = {
    "vocals": "人声",
    "piano": "钢琴/键盘",
    "guitar": "吉他",
    "bass": "贝斯",
    "drums": "鼓组",
    "other": "其他乐器",
}


class HardwareProfile(BaseModel):
    device: Literal["cuda", "cpu"] = "cpu"
    cuda_available: bool = False
    gpu_name: str = ""
    driver_note: str = ""
    nvenc_available: bool = False
    video_encoder: Literal["h264_nvenc", "libx264"] = "libx264"
    browser_exe: str | None = None
    ram_total_gb: float = 0.0
    ram_free_gb: float = 0.0


class JobConfig(BaseModel):
    source_filename: str
    quality: QualityPreset = "high"
    auto_render_video: bool = False
    vocal_voice: VocalVoice = "flute"


class StageProgress(BaseModel):
    stage: int = 0
    stage_name: str = "等待中"
    percent: float = 0.0
    message: str = ""


class JobState(BaseModel):
    job_id: str
    title: str
    config: JobConfig
    status: JobStatus = "queued"
    completed_stage: int = 0
    progress: StageProgress = Field(default_factory=StageProgress)
    error: str | None = None
    duration_sec: float = 0.0
    bpm: float = 120.0
    key_name: str = "C major"
    time_sig: str = "4/4"
    active_tracks: list[TrackName] = Field(default_factory=list)
    videos: list[dict] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class RawNote(BaseModel):
    start_sec: float
    end_sec: float
    pitch: int
    velocity: int = 80
    bend_semitones: float = 0.0
    drum_piece: str | None = None


class LyricToken(BaseModel):
    text: str
    start_sec: float
    end_sec: float


class TimelineNote(BaseModel):
    id: int
    track: TrackName
    start_sec: float
    end_sec: float
    start_beat: float
    duration_beats: float
    pitch: int
    velocity: int = 80
    hand: Literal["right", "left"] | None = None
    string: int | None = None
    fret: int | None = None
    drum_piece: str | None = None
    lyric: str | None = None
    lyric_extend: bool = False
    jianpu: str | None = None


class LyricLine(BaseModel):
    start_sec: float
    end_sec: float
    text: str


class TimelineData(BaseModel):
    title: str
    duration_sec: float
    bpm: float
    key_name: str
    time_sig: str = "4/4"
    tracks: list[TrackName]
    notes: list[TimelineNote]
    lyric_lines: list[LyricLine] = Field(default_factory=list)
    measures: list[dict] = Field(default_factory=list)


class VideoRenderRequest(BaseModel):
    mode: Literal["ensemble", "solo"] = "ensemble"
    tracks: list[TrackName] = Field(default_factory=lambda: ["vocals", "piano"])
    solo_track: TrackName = "piano"
    aspect: AspectRatio = "16:9"
    resolution: VideoResolution = "720p"
    fps: int = 30
    vocal_voice: VocalVoice = "flute"
    show_jianpu: bool = False
    backing_volume: float = 0.25
