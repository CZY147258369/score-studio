# AI 扒谱工作室（ScoreStudio）—— 桌面 AI Agent 接管与可选 API 配置指南

如果你希望把自己电脑上的桌面 AI Agent（如 Antigravity / Claude Code / Codex / OpenCode / Hermes 等）直接指向本目录代为操作、批量扒谱、调参或接入你自己的云端 API，把本文件交给你的 AI Agent 即可。

## 1. 零依赖本地运行说明（核心功能无需任何 API）
- 本整合包**核心 6 阶段全部本地离线免费运行**（多轨分离、分乐器扒谱、歌词识别对齐、乐理制谱 PDF/`.mscz`/MusicXML/MIDI、真采样音色演奏、横竖屏动态演奏 MP4），**不需要填写任何 API Key，也不需要联网**。
- 便携运行环境位于本目录相对路径：
  - Python 3.12（含 PyTorch CUDA 12.8 + CPU 自动回退）：`runtime\python\python.exe`
  - FFmpeg / FFprobe / FluidSynth：`runtime\bin\`
  - 便携 MuseScore 4：`runtime\musescore\bin\MuseScore4.exe`
  - 全部离线 AI 模型：`models\`
  - 精选免费音色库：`assets\soundfonts\`

## 2. 如需自行扩展接入外部 API（由使用者自行填写）
如需让你的 AI Agent 或自定义脚本接入大模型 API（例如歌词润色、翻译、和弦分析解说等扩展功能）：
1. 在本目录新建 `config_api.json`（包内**不含任何他人密钥**）：
   ```json
   {
     "api_base_url": "https://你的API地址/v1",
     "api_key": "请填写你自己的API_KEY",
     "model": "你的模型名称"
   }
   ```
2. 也可直接把本目录交给你的桌面 AI Agent，告诉它：「帮我启动 `AI扒谱工作室`，或者直接调用它的本地 HTTP API 批量处理我的歌曲」。

## 3. 本地 HTTP API 速查（供 AI Agent 自动化调用）
启动服务（默认监听 `http://127.0.0.1:18765`）：
- 双击 `启动AI扒谱工作室.bat`，或命令行运行：
  `runtime\python\python.exe -m backend.server --host 127.0.0.1 --port 18765`（需设置 `PYTHONPATH=.\app` 与 `PYTHONNOUSERSITE=1`）。
- 常用接口：
  - `GET /api/health` / `GET /api/system`：健康检查与 GPU/CPU/内存状态
  - `POST /api/jobs`（`multipart/form-data`: `file`, `quality=high|fast`, `auto_render_video=false`）：提交一首歌进入串行扒谱队列
  - `GET /api/jobs/{job_id}`：查询实时阶段进度（阶段 1~5 自动跑完即 `status=ready`）
  - `GET /api/jobs/{job_id}/download-scores.zip`：一键下载 PDF / `.mscz` / MusicXML / MIDI 乐谱包
  - `POST /api/jobs/{job_id}/render-video`：按 JSON 参数生成 `16:9` 或 `9:16`、`720p`/`480p` 动态演奏 MP4
  - `POST /api/jobs/{job_id}/vocal-voice?voice=flute|violin|synth_lead|choir`：1~2 秒切换人声代奏音色
