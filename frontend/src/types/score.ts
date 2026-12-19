export type QualityPreset = 'fast' | 'high'
export type TrackName = 'vocals' | 'piano' | 'guitar' | 'bass' | 'drums' | 'other'
export type VocalVoice = 'flute' | 'violin' | 'synth_lead' | 'choir'
export type AspectRatio = '16:9' | '9:16'
export type VideoResolution = '720p' | '480p'

export const TRACK_LABELS: Record<TrackName, string> = {
  vocals: '人声',
  piano: '钢琴/键盘',
  guitar: '吉他',
  bass: '贝斯',
  drums: '鼓组',
  other: '其他乐器',
}

export const TRACK_COLORS: Record<TrackName, string> = {
  vocals: '#f59e0b',
  piano: '#38bdf8',
  guitar: '#34d399',
  bass: '#a78bfa',
  drums: '#fb7185',
  other: '#94a3b8',
}

export interface HardwareProfile {
  device: 'cuda' | 'cpu'
  cuda_available: boolean
  gpu_name: string
  driver_note: string
  nvenc_available: boolean
  video_encoder: 'h264_nvenc' | 'libx264'
  browser_exe: string | null
  ram_total_gb: number
  ram_free_gb: number
}

export interface JobState {
  job_id: string
  title: string
  config: {
    source_filename: string
    quality: QualityPreset
    auto_render_video: boolean
    vocal_voice: VocalVoice
  }
  status: 'queued' | 'running' | 'ready' | 'rendering_video' | 'failed' | 'cancelled'
  completed_stage: number
  progress: {
    stage: number
    stage_name: string
    percent: number
    message: string
  }
  error: string | null
  duration_sec: number
  bpm: number
  key_name: string
  time_sig: string
  active_tracks: TrackName[]
  videos: Array<{
    filename: string
    mode: string
    aspect: string
    resolution: string
    created_at: string
  }>
  created_at: string
  updated_at: string
}

export interface TimelineNote {
  id: number
  track: TrackName
  start_sec: number
  end_sec: number
  start_beat: number
  duration_beats: number
  pitch: number
  velocity: number
  hand: 'right' | 'left' | null
  string: number | null
  fret: number | null
  drum_piece: string | null
  lyric: string | null
  lyric_extend: boolean
  jianpu: string | null
}

export interface LyricLine {
  start_sec: number
  end_sec: number
  text: string
}

export interface TimelineData {
  title: string
  duration_sec: number
  bpm: number
  key_name: string
  time_sig: string
  tracks: TrackName[]
  notes: TimelineNote[]
  lyric_lines: LyricLine[]
  measures: Array<{ number: number; start_sec: number; end_sec: number }>
}

export interface VideoRenderRequest {
  mode: 'ensemble' | 'solo'
  tracks: TrackName[]
  solo_track: TrackName
  aspect: AspectRatio
  resolution: VideoResolution
  fps: number
  vocal_voice: VocalVoice
  show_jianpu: boolean
  backing_volume: number
}
