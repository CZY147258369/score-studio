# AI 扒谱工作室（ScoreStudio）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一款面向 Windows 10/11 的单一通用全离线绿色免安装「AI 扒谱工作室（ScoreStudio）」整合包（可直接通过百度网盘外发、解压双击即用），同时将 4 套推荐 GitHub 音乐 Skill 共享安装到本机全 Agent 技能库。

**Architecture:** 采用「超轻量 FastAPI 静态工作台（常驻内存 < 80 MB，绝不导入重型 AI 库）+ 短命独立子进程严格串行 6 阶段 AI/制谱/采样/视频管线」架构。所有运行时（便携 Python 3.12 + PyTorch `cu128` + FFmpeg + FluidSynth + 精简 MuseScore 4）、预编译静态前端（React + `alphaTab` + 2D Canvas 乐器可视化）、离线模型权重与 1~1.5 GB 标准音色库统一封装在单目录 `AI扒谱工作室/` 内，通过 `%~dp0` 相对路径与离线环境变量彻底脱离宿主依赖，并由 Windows 内置 Microsoft Edge 无头 CDP 确定性虚拟时钟逐帧喂给 FFmpeg 输出 16:9 / 9:16 动态演奏 MP4。

**Tech Stack:** Portable Python 3.12 (`python-build-standalone`), PyTorch `cu128` (GPU+CPU fallback), `onnxruntime-gpu`, `audio-separator` (`BS-RoFormer`), `demucs` (`htdemucs_6s`), `transkun`, `basic-pitch` (ONNX), `torchfcpe`, `faster-whisper` (`small`/`medium` int8), `librosa`, `music21`, `pretty_midi`, FastAPI/Uvicorn, Portable `FluidSynth` + CC0 SoundFonts, Portable `MuseScore 4`, Portable `FFmpeg` (NVENC/`libx264`), React + TypeScript + Vite + `@coderline/alphatab`, Edge Headless CDP (`websockets`).

**Spec:** [design-spec.md](file:///C:/Users/czy/.gemini/antigravity/brain/e86e0ba0-2329-4002-a2ca-709fc48ddbe8/design-spec.md)（Task 0 建仓后同步归档至 `D:\ai\score-studio\docs\superpowers\specs\2026-12-19-score-studio-design.md`）

---

## Global Constraints

- **开发与存放路径**：全部开发源码、工具链与构建目录放 `D:\ai\score-studio\`，零 C 盘占用；严禁关闭任何 MSI 系统服务或自启项。
- **内存红线（16 GB 单通道 RAM）**：`server.py` 严禁 `import torch / onnxruntime / faster_whisper / librosa`（常驻 RSS < 120 MB）；Stage 1~6（含 Stage 2 内各乐器模型）必须按独立短命子进程严格串行执行，禁止双大模型同驻内存/显存；禁止将海量视频 PNG 帧落地磁盘。
- **100% 绿色免安装与离线**：禁止使用标准 `python -m venv`；运行期 `PYTHONNOUSERSITE=1`、`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1` 且所有缓存目录指向包内 `%~dp0`；接收者无需安装 Python、Node.js、FFmpeg、MuseScore 或任何浏览器/代理。
- **硬件自动兼容**：单一通用包（解压约 10~12 GB / 压缩约 6~8 GB）；NVIDIA RTX 20/30/40/50（驱动 ≥ 572）自动启用 CUDA + `h264_nvenc`，否则自动静默平滑降级为 CPU + `libx264`，界面清晰标注模式，绝不崩溃。
- **已确认的产品口径**：
  - 6 轨习惯谱型：钢琴双行大谱表、吉他六线谱+五线谱、贝斯四线谱+低音谱、鼓组五线鼓谱、人声五线谱+下方歌词+可选上方首调简谱数字（网页/视频/PDF 统一）、其他乐器统一一轨。
  - 双档模式：极速预览档 + 高精精扒档（默认）。
  - 导入歌曲默认跑完 Stage 1~5 即进工作台试听/A/B 对比，Stage 6 视频按需在导出面板生成（导入页提供默认关闭的自动出片勾选项）。
  - 动态演奏视频严格使用 Stage 5 AI 采样音频；16:9 横屏（默认 1280×720@30fps，可选 480p）合奏默认上屏 2~3 轨（可自选 1~3 轨），9:16 竖屏（720×1280@30fps，可选 480p）与 480p 默认上屏 1~2 轨横向大字滚动。
- **UI 审美规范**：前端开发前必读本机 `impeccable` 与 `design-taste-frontend` 技能规范，全中文自然文案，禁止通用 AI 紫渐变模板风，禁止任何外网 CDN 资源。

---

## Review Focus

以下 5 类最易在真实用户电脑上触发的故障模式，每项均已绑定到对应任务的自动化测试中：

1. **含中文与空格的解压路径及歌曲文件名**（如 `D:\我的下载\AI 音乐\AI扒谱工作室\` + `周杰伦 - 晴天 (Live).mp3`）→ 全链路零编码报错。*(Pinned in Task 2 & Task 11)*
2. **缺少部分乐器或纯伴奏无人的歌曲**（如纯钢琴曲无鼓/无人声）→ 静音分轨自动标记跳过、不造假音符，无歌词时返回空列表不崩溃。*(Pinned in Task 3, Task 4 & Task 5)*
3. **无 NVIDIA 显卡或驱动 < 572 的接收者电脑** → 自动降级 CPU 推理与 `libx264` 编码，绝不因 CUDA/NVENC 异常闪退。*(Pinned in Task 2 & Task 11)*
4. **重复提交、刷新网页或中途取消任务** → 后端严格单队列串行，取消时清理整棵子进程树（含 `msedge.exe` / `ffmpeg.exe`），支持从已完结阶段断点续跑。*(Pinned in Task 8 & Task 9)*
5. **完全断网下打开 Web 工作台或渲染视频** → `web_dist/` 零外部 `http(s)://` CDN 链接，乐谱字体（Bravura）、中文歌词与简谱点全部离线清晰渲染。*(Pinned in Task 10)*

---

## File Structure Map (`D:\ai\score-studio\`)

```text
D:\ai\score-studio\
├─ docs\superpowers\
│  ├─ specs\2026-12-19-score-studio-design.md
│  └─ plans\2026-12-19-score-studio.md
├─ backend\
│  ├─ __init__.py
│  ├─ models.py                 # 共享 Pydantic/dataclass 契约（JobConfig/JobState/TimelineData等）
│  ├─ paths.py                  # %~dp0 便携路径解析、离线环境变量构造、中文短路径安全包装
│  ├─ hardware.py               # CUDA/驱动/NVENC真机探测、Edge/Chrome探测、内存读取与自动降级
│  ├─ server.py                 # 轻量 FastAPI 服务与静态前端托管（严格禁导重型 AI 库）
│  └─ pipeline\
│     ├─ orchestrator.py        # 单队列严格串行编排器、断点续跑、子进程树终止与 SSE 推送
│     ├─ stage1_separate.py     # 子进程 1：ffmpeg标准化 + BS-RoFormer/htdemucs_6s 分离 + 静音检测
│     ├─ stage2_transcribe.py   # 子进程 2 调度器：按乐器逐个拉起单模型子进程
│     ├─ worker_piano.py        # 钢琴子进程（Transkun / Basic Pitch ONNX）
│     ├─ worker_harmonic.py     # 吉他/贝斯/其他子进程（Basic Pitch ONNX + 贝斯单音F0校准）
│     ├─ worker_vocals.py       # 人声子进程（torchfcpe + 颤音平滑切分）
│     ├─ worker_drums.py        # 鼓组子进程（多频带瞬态+打击乐分类 -> GM Ch10）
│     ├─ stage3_lyrics.py       # 子进程 3：faster-whisper (small/medium int8) + DP 歌词音符对齐
│     ├─ stage4_theory.py       # 子进程 4 入口：乐理清洗 + 全格式导出 + MuseScore 批处理
│     ├─ theory\
│     │  ├─ rhythm_key.py       # 全局 BPM/强拍、调号估算、量化与毛刺过滤
│     │  ├─ piano_split.py      # 钢琴左右手 DP 柔性分谱
│     │  ├─ tab_solver.py       # 吉他 6 弦 / 贝斯 4 弦 Viterbi 最小跨度把位求解器
│     │  ├─ jianpu.py           # 首调简谱数字与高低音点转换
│     │  ├─ score_builder.py    # MusicXML 4.0 / MIDI / timeline.json 生成与合奏轨过滤
│     │  └─ musescore_export.py # 便携 MuseScore 4 静默导出 .mscz 与 PDF
│     ├─ stage5_synth.py        # 子进程 5：FluidSynth 6 轨+合奏 WAV 渲染与 EBU R128 响度匹配
│     └─ stage6_video.py        # 子进程 6：Edge 无头 CDP 虚拟时钟逐帧 -> FFmpeg 管道压制 MP4
├─ frontend\                    # React + TS + Vite + alphaTab 源码（构建期用本机 Node 24，产出零 Node 依赖静态包）
│  ├─ package.json
│  ├─ vite.config.ts            # 构建输出到 ../dist/AI扒谱工作室/app/web_dist/（全本地字体资源）
│  └─ src\
│     ├─ App.tsx                # 路由分流：主工作台 `/` 与无铬视频舞台 `/render-stage`
│     ├─ types\score.ts         # 与 backend/models.py 一一对应的前端类型
│     ├─ audio\mixerEngine.ts   # 6 轨同步播放 + 0.5x~1.5x 变速 + 原曲/AI 零延迟 A/B 切换
│     ├─ components\
│     │  ├─ UploadSidebar.tsx   # 拖拽上传、双档切换、进度步进条、硬件/内存状态、历史记录
│     │  ├─ TransportBar.tsx    # 走带播放、进度、变速、原曲/AI A/B 一键切换
│     │  ├─ TrackMixer.tsx      # 6 轨独奏/静音/音量、乐谱聚焦切换、人声音色、简谱开关
│     │  ├─ ScoreViewport.tsx   # alphaTab 离线乐谱渲染（光标、音符高亮、歌词、上方简谱）
│     │  ├─ VisualizerCanvas.tsx# 2D Canvas 钢琴88键瀑布流 / 吉他贝斯指板 / 鼓垫 / 合奏综合条
│     │  └─ ExportDrawer.tsx    # 谱包下载 + 动态演奏视频参数配置（横竖屏/上屏轨/清晰度）与导出
│     └─ pages\RenderStage.tsx  # 确定性虚拟时钟舞台（window.__SCORE_STUDIO_RENDER__.seekTo(t)）
├─ scripts\
│  ├─ setup_portable_runtime.ps1# 下载并组装 portable Python 3.12 + PyTorch cu128 + FFmpeg/FluidSynth/MuseScore
│  ├─ download_models_and_sf.py # 通过国内镜像下载离线权重与 SoundFont 并写 manifest.json
│  ├─ generate_user_guide.py    # 生成一页 A4 中文《使用说明.pdf》
│  └─ package_release.ps1       # 同步代码与静态包到 dist\AI扒谱工作室\、跑移植测试并打包百度网盘归档
├─ launcher\
│  ├─ 启动AI扒谱工作室.bat      # %~dp0 离线启动入口
│  └─ 停止服务.bat              # 按 PID 文件安全停服
└─ tests\                       # 全量 pytest 单元与端到端测试套件
```

---

## Tasks

### Task 0: 共享安装 4 套 GitHub 音乐 Skill 并初始化项目仓库

**Files:**
- Create: `D:\ai\hermes\skills\creative\to-sheet-music\SKILL.md`（及原仓附属脚本/文档）
- Create: `D:\ai\hermes\skills\creative\dsh-musescore-skills\SKILL.md`
- Create: `D:\ai\hermes\skills\creative\wish-motion-real-music\SKILL.md` 与 `wish-motion-music-mv\SKILL.md`
- Create: `D:\ai\hermes\skills\creative\vocaloid-style-mv-pipeline\SKILL.md`
- Modify: `D:\ai\hermes\shared\skills-index.md`
- Create: `D:\ai\score-studio\docs\superpowers\specs\2026-12-19-score-studio-design.md`
- Create: `D:\ai\score-studio\docs\superpowers\plans\2026-12-19-score-studio.md`

**Interfaces:**
- Produces: 4 套共享 Skill 在 `D:\ai\hermes\skills\creative\` 落地并在 `C:\Users\czy\.gemini\config\skills\` 建立可用 junction；`D:\ai\score-studio\` 初始化为干净 Git 仓库并收录 Spec 与 Plan。

- [ ] **Step 1: 通过 `gh-proxy.com` 拉取 4 套推荐 GitHub 音乐 Skill 仓库并检查其 `SKILL.md` 结构**
  拉取 `kiri603/To-Sheet-Music-Skill`、`HugoOu/dsh-musescore-skills`、`wish-motion/skills`（取 `real-music` 与 `music-mv` 子目录）、`EGSECDA/vocaloid-style-mv-pipeline` 至临时检查目录后规范整理到 `D:\ai\hermes\skills\creative\`（如某个仓库根目录无标准 frontmatter `SKILL.md`，保留原文件并补齐符合规范的 `SKILL.md` 索引头）。
- [ ] **Step 2: 创建 `C:\Users\czy\.gemini\config\skills\` 目录联接（junction）并更新 `D:\ai\hermes\shared\skills-index.md`**
  使用 `cmd /c mklink /J` 为每个新 Skill 建 junction，在 `skills-index.md` 的 `## creative` 表格中追加条目并更新总数。
- [ ] **Step 3: 核验 4 套 Skill 可读性与可用性**
  Run: PowerShell 验证每个新 junction 指向的 `SKILL.md` 均存在且非空，并快速通读其中与 MuseScore CLI、SoundFont、动态 MV 管道直接相关的最佳实践要点以供后续任务参考。
  Expected: 全部 5 个 Skill 目录（`wish-motion` 含 2 个子技能）junction 有效且 `SKILL.md` 可读。
- [ ] **Step 4: 初始化 `D:\ai\score-studio\` Git 仓库并归档 Spec 与 Plan**
  创建 `D:\ai\score-studio\`，执行 `git init`，复制已批准的设计文档与本实施计划到 `docs/superpowers/specs/` 和 `docs/superpowers/plans/`，写入 `.gitignore`（忽略 `dist/`、`models/`、`runtime/`、`workspace/`、`frontend/node_modules/`）。
- [ ] **Step 5: Commit**
  Run: `git add . && git commit -m "chore: initialize ScoreStudio repo with approved spec and plan"`
  Expected: clean initial commit on `main`.

---

### Task 1: 组装全离线可重定位便携运行时、AI 模型与标准 SoundFont

**Files:**
- Create: `D:\ai\score-studio\scripts\setup_portable_runtime.ps1`
- Create: `D:\ai\score-studio\scripts\download_models_and_sf.py`
- Create: `D:\ai\score-studio\tests\test_runtime_bundle.py`
- Create (binary artifacts under `dist\AI扒谱工作室\`): `runtime\python\`, `runtime\bin\ffmpeg.exe`, `runtime\bin\ffprobe.exe`, `runtime\bin\fluidsynth.exe`, `runtime\musescore\`, `models\manifest.json`, `assets\soundfonts\`

**Interfaces:**
- Produces: 完整独立运行的 `dist\AI扒谱工作室\runtime\python\python.exe`（零绝对路径依赖），`runtime\bin\{ffmpeg,ffprobe,fluidsynth}.exe`，精简版 `runtime\musescore\bin\MuseScore4.exe`，全部离线模型权重及校验清单 `models\manifest.json`，总计 ~1.0~1.5 GB 精选开源 SoundFont（`assets\soundfonts\soundfont_config.json`）。

- [ ] **Step 1: 编写运行时与离线资产验收测试 `tests\test_runtime_bundle.py`**
  测试断言：在清空宿主 `PATH`、设置 `PYTHONNOUSERSITE=1` 和 `HF_HUB_OFFLINE=1` 的子进程中执行便携 `python.exe`：
  - `sys.prefix` 位于 `dist\AI扒谱工作室\runtime\python` 且不含 `C:\Users\czy`
  - `torch.cuda.is_available() is True` 且能完成张量 CUDA 计算
  - `onnxruntime`, `audio_separator`, `demucs`, `transkun`, `basic_pitch`, `torchfcpe`, `faster_whisper`, `librosa`, `music21`, `pretty_midi`, `fastapi`, `uvicorn`, `websockets` 全部可导入
  - `ffmpeg -version`、`fluidsynth --version`、`MuseScore4.exe --version` 返回码为 0
  - `models\manifest.json` 列出所有 6 类离线模型文件存在且非空，`assets\soundfonts\soundfont_config.json` 指向的 `.sf2` 文件存在且总大小在 0.8~1.8 GB 范围内。
- [ ] **Step 2: 编写并运行 `scripts\setup_portable_runtime.ps1`**
  1. 通过 `gh-proxy.com` 下载 `python-build-standalone`（CPython 3.12 Windows x64 `install_only_stripped`）解压到 `dist\AI扒谱工作室\runtime\python\`。
  2. 使用便携 `python.exe -m pip install --no-cache-dir` 安装 PyTorch `cu128`（`torch`, `torchaudio`）、`onnxruntime-gpu`、音频/AI/乐理/Web 核心依赖（严格固定可用兼容版本组合，如 `basic-pitch` 仅走 ONNX 后端避免装入 TensorFlow）。
  3. 下载便携静态 `ffmpeg` / `ffprobe`、Windows x64 便携 `FluidSynth`（含依赖 DLL）至 `runtime\bin\`；下载便携 `MuseScore 4` 至 `runtime\musescore\` 并安全裁剪多余多语言包/帮助文档以控体积。
- [ ] **Step 3: 编写并运行 `scripts\download_models_and_sf.py`**
  1. 走 `hf-mirror.com`（直连 `--noproxy`）/ ModelScope / `gh-proxy.com` 下载全部离线模型到 `dist\AI扒谱工作室\models\`：
     - `separation/`: `model_bs_roformer_ep_317_sdr_12.9755.ckpt`（及 yaml）+ `htdemucs_6s.th`
     - `transcription/`: `transkun` 预训练权重、`basic-pitch` ONNX 权重、`torchfcpe` 权重
     - `lyrics/`: `faster-whisper-small`（CTranslate2）与 `faster-whisper-medium`（CTranslate2）
  2. 下载精选开源/CC0 高质感 SoundFont 组合到 `assets\soundfonts\`（如 `MuseScore_General.sf2` / `FluidR3_GM.sf2` + `SalamanderGrandPiano` SF2 + 高质感木/电吉他与声学鼓 SF2，总计 ~1.0~1.5 GB），写出 `soundfont_config.json`（声明主库与乐器叠加顺序）。
  3. 写出 `models\manifest.json`（记录相对路径、字节大小与 SHA-256），检查总解压体积确认落在 10~12 GB 预期区间。
- [ ] **Step 4: 运行验收测试确认全部通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_runtime_bundle.py -v`
  Expected: ALL PASS，且便携目录零 C 盘路径硬编码。
- [ ] **Step 5: Commit**
  Run: `git add scripts/setup_portable_runtime.ps1 scripts/download_models_and_sf.py tests/test_runtime_bundle.py && git commit -m "feat: add portable Python 3.12 cu128 runtime and offline model/soundfont setup"`

---

### Task 2: 核心数据契约、硬件自动探测与离线/中文路径安全层

**Files:**
- Create: `D:\ai\score-studio\backend\__init__.py`
- Create: `D:\ai\score-studio\backend\models.py`
- Create: `D:\ai\score-studio\backend\paths.py`
- Create: `D:\ai\score-studio\backend\hardware.py`
- Test: `D:\ai\score-studio\tests\test_hardware_and_paths.py`

**Interfaces:**
- Produces:
  - `backend.models`: `QualityPreset = Literal["fast", "high"]`, `TrackName = Literal["piano", "guitar", "bass", "drums", "vocals", "other"]`, `VocalVoice = Literal["flute", "violin", "synth_lead", "choir"]`, `AspectRatio = Literal["16:9", "9:16"]`, `VideoResolution = Literal["720p", "480p"]`, `HardwareProfile`, `JobConfig`, `StageProgress`, `JobState`, `RawNote`, `LyricToken`, `TimelineNote`, `TimelineData`, `VideoRenderRequest`.
  - `backend.paths`: `RuntimePaths`, `resolve_runtime_paths(bundle_root: Path | None = None) -> RuntimePaths`, `build_offline_env(paths: RuntimePaths) -> dict[str, str]`, `get_safe_cli_path(path: Path) -> str`.
  - `backend.hardware`: `detect_hardware(ffmpeg_exe: Path, force_cpu: bool = False) -> HardwareProfile`, `get_available_ram_gb() -> float`, `find_browser_executable() -> Path | None`.

- [ ] **Step 1: 编写失败测试 `tests\test_hardware_and_paths.py`**
  断言覆盖：
  - `test_chinese_space_path_safe_resolution`（Review Focus #1）：在临时含中文和空格路径 `测试 音乐/周杰伦 - 晴天.wav` 上，`get_safe_cli_path` 返回可被命令行正常打开且指向同一文件的路径。
  - `test_offline_env_isolated`：`build_offline_env` 中 `HF_HUB_OFFLINE == "1"`、`TRANSFORMERS_OFFLINE == "1"`、`PYTHONNOUSERSITE == "1"`，且 `TORCH_HOME` / `HF_HOME` / `AUDIO_SEPARATOR_MODEL_DIR` 全部位于 `bundle_root/models`。
  - `test_hardware_cpu_and_x264_fallback`（Review Focus #3）：传入 `force_cpu=True` 或模拟 NVENC 失败时，`HardwareProfile.device == "cpu"`、`video_encoder == "libx264"` 且不抛异常。
  - `test_detect_hardware_live_gpu`：开发机默认探测返回 `device == "cuda"`、`browser_exe` 指向已安装的 `msedge.exe`、`ram_free_gb > 0`。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_hardware_and_paths.py -v`
  Expected: FAIL (`ModuleNotFoundError: No module named 'backend'`).
- [ ] **Step 3: 实现 `backend\models.py`、`backend\paths.py` 与 `backend\hardware.py`**
  - `hardware.py` 检测 CUDA 时仅在子进程或按需延迟探测（确保 `server.py` 进程本身绝不 `import torch`！主进程通过短命 `python -c` 子进程探测一次并缓存 `HardwareProfile` JSON）；NVENC 通过 `ffmpeg -f lavfi -i color=c=black:s=128x128:d=0.05 -c:v h264_nvenc -f null -` 实测 1 帧确认驱动真可用再开启。
  - `paths.py` 在 Windows 下用 `ctypes.windll.kernel32.GetShortPathNameW` 辅以相对路径保障中文/空格路径 100% 安全。
- [ ] **Step 4: 运行测试确认全部通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_hardware_and_paths.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/__init__.py backend/models.py backend/paths.py backend/hardware.py tests/test_hardware_and_paths.py && git commit -m "feat: add typed contracts, hardware auto-fallback, and portable offline paths"`

---

### Task 3: Stage 1 精细多轨音频分离独立子进程 (`stage1_separate.py`)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\__init__.py`
- Create: `D:\ai\score-studio\backend\pipeline\stage1_separate.py`
- Test: `D:\ai\score-studio\tests\test_stage1_separate.py`

**Interfaces:**
- Consumes: `backend.paths.RuntimePaths`, `backend.models.QualityPreset`
- Produces:
  - CLI：`python -m backend.pipeline.stage1_separate --input <audio> --out-dir <job_dir> --quality fast|high --device cuda|cpu`
  - 产出文件：`<job_dir>/audio/original.wav`（44.1kHz 16-bit stereo）、`<job_dir>/stems/{vocals,drums,bass,guitar,piano,other}.wav`、`<job_dir>/stems/stems_manifest.json`（含 `duration_sec`、每轨 `rms_db`、`peak`、`is_silent: bool`，静音阈值 `< -45.0 dBFS`）。

- [ ] **Step 1: 编写失败测试 `tests\test_stage1_separate.py`**
  断言覆盖：
  - `test_normalize_mono_and_unicode_input`：将含中文与空格文件名的 22kHz 单声道测试音频标准化为 44.1kHz 双声道 `original.wav`。
  - `test_silent_stem_flagged`（Review Focus #2）：传入纯静音 WAV 给 `analyze_stem_energy(wav_path)` 返回 `is_silent == True`；传入 -12 dBFS 正弦波返回 `is_silent == False`。
  - `test_stage1_fast_and_high_real_cli`：构造 6 秒合成多声部测试音频，分别用 `--quality fast` 与 `--quality high` 通过独立子进程运行 `stage1_separate`，验证 6 路 WAV 全部产出、采样率 44100、时长误差 < 0.1s、`stems_manifest.json` 结构有效。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage1_separate.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `backend\pipeline\stage1_separate.py`**
  - 统一先调便携 `ffmpeg.exe` 转码标准化为 `original.wav`。
  - `fast`：直接用本地 `htdemucs_6s` 一步分 6 轨。
  - `high`：两级严格串行——先加载本地 `BS-RoFormer` 输出纯净 `vocals.wav` 与 `instrumental.wav`，立刻 `del model; gc.collect(); torch.cuda.empty_cache()`，再加载本地 `htdemucs_6s` 处理 `instrumental.wav` 输出其余 5 轨乐器（丢弃 Demucs 人声轨）。CPU 模式下自动缩小分块长度保护 16 GB 内存。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage1_separate.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/__init__.py backend/pipeline/stage1_separate.py tests/test_stage1_separate.py && git commit -m "feat: add Stage 1 serial BS-RoFormer + HTDemucs 6-stem separation subprocess"`

---

### Task 4: Stage 2 分乐器单模型子进程专职扒谱 (`stage2_transcribe.py` + 4 个专职 Worker)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\stage2_transcribe.py`
- Create: `D:\ai\score-studio\backend\pipeline\worker_piano.py`
- Create: `D:\ai\score-studio\backend\pipeline\worker_harmonic.py`
- Create: `D:\ai\score-studio\backend\pipeline\worker_vocals.py`
- Create: `D:\ai\score-studio\backend\pipeline\worker_drums.py`
- Test: `D:\ai\score-studio\tests\test_stage2_transcribe.py`

**Interfaces:**
- Consumes: `<job_dir>/stems/stems_manifest.json` 及 6 路 WAV。
- Produces:
  - CLI：`python -m backend.pipeline.stage2_transcribe --job-dir <job_dir> --quality fast|high --device cuda|cpu`（内部对每个非静音轨依次 `subprocess.run` 对应 `worker_*.py`，绝不并发或共驻双模型）。
  - 产出文件：`<job_dir>/raw_notes/{piano,guitar,bass,drums,vocals,other}.json`（`list[RawNote]`：含 `start_sec, end_sec, pitch, velocity, bend_semitones, drum_piece`）与对应 `.mid`。

- [ ] **Step 1: 编写失败测试 `tests\test_stage2_transcribe.py`**
  断言覆盖：
  - `test_skip_silent_stem`（Review Focus #2）：`stems_manifest.json` 标记 `drums.is_silent == True` 时，`stage2_transcribe` 直接写出空数组 `drums.json`（0 音符）且不启动模型。
  - `test_worker_vocals_vibrato_stability`：合成 1.5 秒带 ±35 音分 5.5Hz 颤音的 A4 (440Hz) 人声波形，`worker_vocals` 切分后只产出 1~2 个稳定 `pitch=69` 主音符，绝不碎成 >5 个短音符。
  - `test_worker_piano_high_and_fast`：合成 C4-E4-G4 钢琴和弦 WAV，验证 `Transkun`（`high`）与 `Basic Pitch ONNX`（`fast`）均检出正确音高集合 `{60, 64, 67}`。
  - `test_worker_bass_monophonic_clamp`：合成 E2 (82.4Hz) 贝斯旋律验证基频校正无八度漂移、输出单音序列。
  - `test_worker_drums_gm_mapping`：合成低频底鼓(60Hz 瞬态)、中频军鼓(白噪+200Hz)、高频踩镲(>7kHz 短脉冲)序列，验证准确映射到 GM MIDI 36 / 38 / 42。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage2_transcribe.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 4 个专职 Worker 与 `stage2_transcribe.py` 顺序调度器**
  - `worker_piano.py`：`high` 调用离线 `Transkun` 模型输出带力度/延音音符；`fast` 调用 `Basic Pitch ONNX`。
  - `worker_harmonic.py`：调用 `Basic Pitch ONNX`，按 `guitar` (E2–E6 + pitch bend)、`bass` (E1–G4 + `librosa.yin` 低频单音八度校正)、`other` (C2–C7) 分乐器配置阈值与滤波。
  - `worker_vocals.py`：离线 `torchfcpe` 提取 F0 帧曲线 → 中值滤波平滑颤音 → 基于 RMS 能量谷值与半音跳变阈值切分为干净人声音符。
  - `worker_drums.py`：基于鼓轨多频带分离（Sub 20–150Hz / Mid 150–2500Hz / High 2500–16000Hz）瞬态 onset + 频谱质心/衰减时长特征（`high` 区分 7 类：Kick 36 / Snare 38 / CHH 42 / OHH 46 / Tom 45 / Crash 49 / Ride 51；`fast` 5 类）。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage2_transcribe.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/stage2_transcribe.py backend/pipeline/worker_*.py tests/test_stage2_transcribe.py && git commit -m "feat: add Stage 2 isolated per-instrument transcription workers"`

---

### Task 5: Stage 3 人声歌词识别与音符动态对齐 (`stage3_lyrics.py`)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\stage3_lyrics.py`
- Test: `D:\ai\score-studio\tests\test_stage3_lyrics.py`

**Interfaces:**
- Consumes: `<job_dir>/stems/vocals.wav`, `<job_dir>/stems/stems_manifest.json`, `<job_dir>/raw_notes/vocals.json`.
- Produces:
  - CLI：`python -m backend.pipeline.stage3_lyrics --job-dir <job_dir> --quality fast|high --device cuda|cpu`
  - 函数：`tokenize_lyric_words(words: list[dict], language: str) -> list[LyricToken]`、`align_lyrics_to_notes(tokens: list[LyricToken], vocal_notes: list[RawNote]) -> list[dict]`
  - 产出文件：`<job_dir>/lyrics/lyrics.json`（含 `language`, `full_text`, `aligned_notes: list[{note_index, text, extend}]`, `lines: list[{start_sec, end_sec, text}]` 供竖屏卡拉 OK 歌词条使用）。

- [ ] **Step 1: 编写失败测试 `tests\test_stage3_lyrics.py`**
  断言覆盖：
  - `test_empty_vocals_returns_empty_lyrics`（Review Focus #2）：人声轨静音或 `vocal_notes=[]` 时返回空 `aligned_notes` 且零异常。
  - `test_chinese_char_tokenization_and_traditional_to_simplified`：繁体词 `"晴天聽見"` 规范转为简体单字序列 `["晴","天","听","见"]` 且按字均分词级起止时间。
  - `test_dp_alignment_and_melisma_extender`：3 个汉字对齐到 4 个相邻音符（其中第 2 字跨 2 音符）时，DP 输出正确字-音匹配并对延音音符标 `extend=True`。
  - `test_english_word_alignment`：英文词组 `"hello world today"` 正确按词贴齐到 3 个对应音符。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage3_lyrics.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `backend\pipeline\stage3_lyrics.py`**
  - 离线加载本地 `faster-whisper`（`fast`: `small` int8；`high`: `medium` int8，`word_timestamps=True`, `vad_filter=True`）；中文结果使用轻量内置简繁映射（或 `zhconv`/`opencc`）统一为规范简体。
  - 实现单调动态规划 `align_lyrics_to_notes`：以时间中心距离为代价将每个 `LyricToken` 匹配到最接近的人声 `RawNote`，连续同音或连音延长区标注 `extend=True`（MusicXML `<extend/>`）。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage3_lyrics.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/stage3_lyrics.py tests/test_stage3_lyrics.py && git commit -m "feat: add Stage 3 offline faster-whisper lyric transcription and DP note alignment"`

---

### Task 6: Stage 4 乐理清洗、习惯把位/大谱表/简谱引擎与全格式导出

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\theory\__init__.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\rhythm_key.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\piano_split.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\tab_solver.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\jianpu.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\score_builder.py`
- Create: `D:\ai\score-studio\backend\pipeline\theory\musescore_export.py`
- Create: `D:\ai\score-studio\backend\pipeline\stage4_theory.py`
- Test: `D:\ai\score-studio\tests\test_stage4_theory.py`

**Interfaces:**
- Consumes: `<job_dir>/audio/original.wav`, `<job_dir>/raw_notes/*.json`, `<job_dir>/lyrics/lyrics.json`.
- Produces:
  - CLI：`python -m backend.pipeline.stage4_theory --job-dir <job_dir>`
  - 核心纯函数：
    - `estimate_bpm_and_key(original_wav: Path, raw_notes: dict[TrackName, list[RawNote]]) -> tuple[float, str, str]`（BPM, key_name 如 `"C major"`, time_sig `"4/4"`）
    - `split_piano_hands(notes: list[QuantizedNote]) -> list[QuantizedNote]`（写入 `hand: Literal["right", "left"]`）
    - `solve_frets(notes: list[QuantizedNote], tuning_midi: tuple[int, ...], max_fret: int = 20) -> list[QuantizedNote]`（写入 `string: int, fret: int`）
    - `pitch_to_jianpu(midi_pitch: int, key_name: str) -> str`（返回如 `"1"`, `"#4"`, `"5̇"`, `"6̣"`）
    - `build_musicxml(timeline: TimelineData, tracks: list[TrackName], include_jianpu: bool = False, compact_single_staff: bool = False) -> str`（同时供静态文件生成与后端实时过滤合奏视频上屏轨复用！）
  - 产出文件：`<job_dir>/scores/{full_score,piano,guitar,bass,drums,vocals,other}.{musicxml,mid,pdf}`、`full_score.mscz`、`<job_dir>/scores/timeline.json`。

- [ ] **Step 1: 编写失败测试 `tests\test_stage4_theory.py`**
  断言覆盖：
  - `test_guitar_viterbi_open_chords_playable`：输入开放 C 大调分解和弦 `[48, 52, 55, 60, 64]` 与同步三和弦，验证任意同时发声音符不在同一弦上、每把位跨度 ≤ 4 品、平均把位合理（≤ 5 品）。
  - `test_bass_4string_fret_bounds`：输入 E1–G3 贝斯行进音阶，验证弦号全部在 `1..4` 且品位在 `0..15`。
  - `test_piano_dp_hand_continuity`：围绕 C4 的右手旋律线 `[62, 60, 59, 60, 62]` 不因 59<60 强行切成左手；同时伴随低音 `[48, 55]` 时准确拆为左右手。
  - `test_jianpu_movable_do`：`C major` 下 C4→`"1"`, F#4→`"#4"`, C5→`"1̇"`, G3→`"5̣"`；`G major` 下 G4→`"1"`, F#4→`"7̣"`。
  - `test_musicxml_and_musescore_export`：用合成 6 轨音符 + 歌词生成完整 `MusicXML`，断言 XML 合法、吉他含 `<technical><string>` 与 `<fret>`、鼓组含 `<unpitched>`、人声含下方 `<lyric>` 且 `include_jianpu=True` 时含上方简谱标注；调用便携 `MuseScore4.exe` 成功生成非空 `full_score.mscz` 与 `full_score.pdf`（验证 PDF `%PDF-` 文件头）。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage4_theory.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `theory/` 各模块与 `stage4_theory.py`**
  - `tab_solver.py`：采用 Viterbi 动态规划，状态为可行弦品组合（同时发声和弦按子集枚举防同弦碰撞），转移代价 = `1.2 * |center_fret_t - center_fret_{t-1}| + 2.5 * max(0, span - 4) + 0.15 * mean_fret`。
  - `piano_split.py`：逐时间窗动态规划拆分左右手，惩罚同手音域跨度 > 12 半音与相邻音符无故换手。
  - `score_builder.py`：直接写出标准洁净 `MusicXML 4.0`（支持 `compact_single_staff=True` 供 16:9/9:16 合奏视频精简防重叠使用），同时导出 `full_score.mid`、分轨 `.mid` 与 `timeline.json`。
  - `musescore_export.py`：使用 `MuseScore4.exe -j batch_jobs.json` 一次性批量导出 `.mscz` 与 PDF（比逐个重启进程快 5 倍，内部走 `get_safe_cli_path` 防中文路径问题）。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage4_theory.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/theory/ backend/pipeline/stage4_theory.py tests/test_stage4_theory.py && git commit -m "feat: add Stage 4 music theory cleanup, Viterbi TAB, Jianpu, and MuseScore export"`

---

### Task 7: Stage 5 真实采样音色渲染与 A/B 响度匹配 (`stage5_synth.py`)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\stage5_synth.py`
- Test: `D:\ai\score-studio\tests\test_stage5_synth.py`

**Interfaces:**
- Consumes: `<job_dir>/scores/*.mid`, `<job_dir>/audio/original.wav`, `assets/soundfonts/soundfont_config.json`.
- Produces:
  - CLI 1（全轨渲染）：`python -m backend.pipeline.stage5_synth --job-dir <job_dir> --vocal-voice flute|violin|synth_lead|choir`
  - CLI 2（极速切换人声音色）：`python -m backend.pipeline.stage5_synth --job-dir <job_dir> --vocal-voice <voice> --only-vocal`
  - 产出文件：`<job_dir>/synth/{piano,guitar,bass,drums,vocals_<voice>,other}.wav`、`<job_dir>/synth/synth_mix.wav`、`<job_dir>/synth/original_norm.wav`（均对齐到 44.1kHz 立体声且目标响度 -14 LUFS）。

- [ ] **Step 1: 编写失败测试 `tests\test_stage5_synth.py`**
  断言覆盖：
  - `test_synth_full_render_audible_and_no_clipping`：对测试 MIDI 跑全轨渲染，验证非空轨 WAV RMS > -40 dBFS、峰值 ≤ 0.99、所有轨时长一致（误差 < 0.15s）。
  - `test_vocal_voice_switch_fast_rerender`：切换 `--vocal-voice violin --only-vocal`，验证耗时 < 5 秒、产出 `vocals_violin.wav` 且同步更新 `synth_mix.wav`。
  - `test_ab_loudness_balance`：验证 `synth_mix.wav` 与 `original_norm.wav` 的积分响度差 < 2.0 LUFS。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage5_synth.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `backend\pipeline\stage5_synth.py`**
  - 为每轨注入规范 GM Program Change（Piano=0, Guitar=25/27, Bass=33, Drums=Ch10, Other=48, Vocal=`flute:73 / violin:40 / synth_lead:81 / choir:52`），按 `soundfont_config.json` 顺序传给便携 `fluidsynth.exe -ni -F <out.wav> -r 44100`。
  - 用便携 `ffmpeg.exe` 执行专业混音平衡与 `loudnorm=I=-14:TP=-1.5:LRA=11` 对齐 `synth_mix.wav` 与 `original_norm.wav`。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage5_synth.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/stage5_synth.py tests/test_stage5_synth.py && git commit -m "feat: add Stage 5 FluidSynth realistic sampling renderer and loudness-matched A/B mix"`

---

### Task 8: Stage 6 Edge 无头 CDP 确定性逐帧 → FFmpeg 动态演奏视频引擎 (`stage6_video.py`)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\stage6_video.py`
- Test: `D:\ai\score-studio\tests\test_stage6_video.py`

**Interfaces:**
- Consumes: `VideoRenderRequest`（`mode: "ensemble"|"solo"`, `tracks: list[TrackName]`, `aspect: "16:9"|"9:16"`, `resolution: "720p"|"480p"`, `vocal_voice`, `show_jianpu`, `backing_volume: float`）、本地 HTTP 渲染页 `/render-stage`、`<job_dir>/synth/*.wav`、`HardwareProfile`。
- Produces:
  - CLI：`python -m backend.pipeline.stage6_video --job-dir <job_dir> --server-url http://127.0.0.1:<port> --request-json <req.json> --out-mp4 <out.mp4>`
  - 标准兼容 MP4（H.264 `yuv420p` @ 30fps + AAC 192k，分辨率 1280×720 / 854×480 / 720×1280 / 480×854）。

- [ ] **Step 1: 编写失败测试 `tests\test_stage6_video.py`**
  断言覆盖：
  - `test_video_audio_mix_only_stage5`：验证 `solo` 模式下混流输入严格来自 `synth/` 目录（独奏轨 + 压低音量的其余 AI 合成轨），绝不读取 `original.wav`。
  - `test_cdp_render_landscape_and_portrait_mp4`：起本地静态 mock `/render-stage` 测试页（实现 `window.__SCORE_STUDIO_RENDER__.seekTo(t)` 绘制带时间戳帧），分别渲染 3 秒 `16:9 720p` 与 `9:16 720p` MP4，用 `ffprobe` 验证精确分辨率（1280×720 / 720×1280）、`r_frame_rate == 30/1`、H.264 + AAC 流有效、时长 2.8~3.2s、磁盘零残留 `.png`/`.jpg` 帧文件。
  - `test_video_cleanup_kills_edge_on_error`（Review Focus #4）：模拟页面 `seekTo` 抛异常中断，验证退出后无遗留由本进程拉起的 `msedge.exe` 子进程。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage6_video.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `backend\pipeline\stage6_video.py`**
  - 使用 `msedge.exe --headless=new --disable-gpu-sandbox --hide-scrollbars --window-size=W,H --remote-debugging-port=0 --user-data-dir=<temp_ascii_dir>` 启动独立隔离实例，通过 `websockets` 直连 CDP：
    1. `Emulation.setDeviceMetricsOverride(width=W, height=H, deviceScaleFactor=1, mobile=False)` 锁定精确像素尺寸。
    2. 轮询等待 `window.__SCORE_STUDIO_RENDER__ && window.__SCORE_STUDIO_RENDER__.ready === true`。
    3. 逐帧循环 `i in range(total_frames)`：调用 `seekTo(i / 30.0)` 并 `awaitPromise=True` → `Page.captureScreenshot(format="jpeg", quality=92)` → 直接写入 `ffmpeg.exe` stdin 管道（`-f image2pipe -vcodec mjpeg -framerate 30 -i pipe:0`）；如 `h264_nvenc` 启动失败自动回退 `libx264 -preset veryfast -crf 22`。
    4. 进度每 15 帧写入 `video_progress.json` 供前端实时显示百分比；`finally` 强制 `taskkill /F /T` 清理 Edge 进程树并删除临时 profile 目录。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_stage6_video.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/stage6_video.py tests/test_stage6_video.py && git commit -m "feat: add Stage 6 deterministic Edge CDP to FFmpeg pipe video renderer"`

---

### Task 9: 超轻量 FastAPI 后端与严格串行任务编排器 (`server.py` + `orchestrator.py`)

**Files:**
- Create: `D:\ai\score-studio\backend\pipeline\orchestrator.py`
- Create: `D:\ai\score-studio\backend\server.py`
- Test: `D:\ai\score-studio\tests\test_server_api.py`

**Interfaces:**
- Consumes: `backend.models`, `backend.paths`, `backend.hardware`, Stage 1~6 CLI 子进程，以及 `score_builder.build_musicxml`（动态过滤合奏上屏轨与简谱开关）。
- Produces:
  - HTTP API：
    - `GET /api/health`、`GET /api/system`
    - `POST /api/jobs`（上传音频 + `quality` + `auto_render_video`）、`GET /api/jobs`、`GET /api/jobs/{job_id}`、`GET /api/jobs/{job_id}/events`（SSE）
    - `POST /api/jobs/{job_id}/cancel`、`POST /api/jobs/{job_id}/retry`、`DELETE /api/jobs/{job_id}`
    - `GET /api/jobs/{job_id}/timeline`、`GET /api/jobs/{job_id}/score.musicxml?tracks=...&jianpu=0|1&compact=0|1`
    - `GET /api/jobs/{job_id}/audio/{filename}`（支持 Range 拖拽播放）
    - `POST /api/jobs/{job_id}/vocal-voice`（快渲切换人声音色）
    - `POST /api/jobs/{job_id}/render-video`（提交 Stage 6 渲染）
    - `GET /api/jobs/{job_id}/download-scores.zip`、`GET /api/jobs/{job_id}/videos/{filename}`、`POST /api/jobs/{job_id}/open-folder`
  - 静态前端挂载：`app/web_dist/`（含 SPA 路由回退到 `index.html`）。

- [ ] **Step 1: 编写失败测试 `tests\test_server_api.py`**
  断言覆盖：
  - `test_server_no_heavy_ml_imports`（内存红线）：导入 `backend.server` 后断言 `"torch" not in sys.modules`、`"onnxruntime" not in sys.modules`、`"faster_whisper" not in sys.modules`。
  - `test_invalid_audio_rejected_in_chinese`：上传 `.txt` 假音频返回 HTTP 400 及清晰中文错误提示。
  - `test_serial_queue_and_cancel_process_tree`（Review Focus #4）：同时提交 2 个任务，验证编排器严格单任务串行（并发运行数恒 ≤ 1）；调用 `/cancel` 立刻终止当前子进程树并将状态标为 `cancelled`；调用 `/retry` 跳过已完成阶段断点续跑。
  - `test_default_stops_at_stage5_unless_auto_video`：验证 `auto_render_video=False`（默认）时跑完 Stage 5 即标 `ready`；`True` 时继续触发默认 16:9 720p 合奏 Stage 6。
- [ ] **Step 2: 运行测试确认失败**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_server_api.py -v`
  Expected: FAIL.
- [ ] **Step 3: 实现 `orchestrator.py` 与 `server.py`**
  - `orchestrator.py` 维护全局单工线程/队列，每步执行前将 `state.json` 原子写入磁盘；子进程创建时加 `CREATE_NEW_PROCESS_GROUP`（Windows），取消时 `taskkill /F /T /PID` 确保孙进程全部清理；支持通过 `SSE` 实时推送阶段、百分比、当前空闲 RAM 与日志行。
  - `server.py` 启动时将自身 PID 写入 `logs/server.pid`，只暴露 `127.0.0.1` 本地监听，确保安全。
- [ ] **Step 4: 运行测试确认通过**
  Run: `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_server_api.py -v`
  Expected: ALL PASS.
- [ ] **Step 5: Commit**
  Run: `git add backend/pipeline/orchestrator.py backend/server.py tests/test_server_api.py && git commit -m "feat: add lightweight FastAPI server and strict serial subprocess orchestrator"`

---

### Task 10: 前端专业 Web 工作台与同源动态视频舞台 (`frontend/` → 离线 `web_dist/`)

**Files:**
- Create: `D:\ai\score-studio\frontend\package.json`, `vite.config.ts`, `tsconfig.json`, `index.html`
- Create: `D:\ai\score-studio\frontend\src\App.tsx`, `main.tsx`, `index.css`
- Create: `D:\ai\score-studio\frontend\src\types\score.ts`
- Create: `D:\ai\score-studio\frontend\src\audio\mixerEngine.ts`
- Create: `D:\ai\score-studio\frontend\src\components\{UploadSidebar,TransportBar,TrackMixer,ScoreViewport,VisualizerCanvas,ExportDrawer}.tsx`
- Create: `D:\ai\score-studio\frontend\src\pages\RenderStage.tsx`
- Test: `D:\ai\score-studio\tests\test_frontend_offline_bundle.py`

**Interfaces:**
- Consumes: Task 9 全部 HTTP/SSE API、`timeline.json`、`/api/jobs/{id}/score.musicxml`、`/api/jobs/{id}/audio/*.wav`。
- Produces:
  - 预编译 100% 离线静态站点 `dist\AI扒谱工作室\app\web_dist\`（含打包进本地的 `@coderline/alphatab` Bravura 音乐字体、CSS、JS，**零外部 CDN 请求**）。
  - `/render-stage` 全局控制接口：`window.__SCORE_STUDIO_RENDER__ = { ready: boolean, durationSec: number, seekTo(timeSec: number): Promise<void> }`。

- [ ] **Step 1: 读取本机设计规范 Skill（`impeccable` 与 `design-taste-frontend`）**
  阅读 `D:\ai\hermes\skills\creative\impeccable\SKILL.md` 与 `C:\Users\czy\.gemini\config\skills\design-taste-frontend\SKILL.md`，锁定专业声学工作台配色（深暖炭灰控制台 `#141416`/`#1C1D21` + 温润纸白乐谱画布 `#FAF8F4` + 琥珀金/青绿演奏高亮，清晰中文排版层级，无模板渐变紫）。
- [ ] **Step 2: 编写离线前端验收测试 `tests\test_frontend_offline_bundle.py`**
  断言覆盖：
  - `test_web_dist_zero_external_urls`（Review Focus #5）：扫描 `dist\AI扒谱工作室\app\web_dist\` 下所有 `.html`、`.js`、`.css`，断言不存在 `fonts.googleapis.com`、`cdn.jsdelivr.net`、`unpkg.com`、`cdnjs.cloudflare.com` 等外部资产加载 URL，且本地 `Bravura` 音乐字体文件已打入 `web_dist/font/`。
  - `test_render_stage_virtual_clock_contract`：启动测试 FastAPI 服务 + 本机 Edge 无头打开 `/render-stage` 测试页，验证 `window.__SCORE_STUDIO_RENDER__.ready` 在 10 秒内变为 `true` 且 `seekTo(1.5)` 返回并绘制出非空白 Canvas。
- [ ] **Step 3: 搭建前端工程并实现主工作台与 `/render-stage`**
  1. `mixerEngine.ts`：用 Web Audio API 同步加载 6 路 AI 采样 WAV + `original_norm.wav`，实现 0 延迟 **原曲 / AI演奏 A/B 瞬切**、单轨 Solo/Mute/Gain、以及 0.5x–1.5x 播放速度调节（采用原生 HTMLAudioElement `preservesPitch = true` 同步音频组或 SoundTouch/PhaseVocoder 保证不变调）。
  2. `ScoreViewport.tsx`：离线初始化 `alphaTab`（`fontDirectory: '/font/'`, `enablePlayer: false` —— 音频由我们自己的 `mixerEngine.ts` 精准驱动，彻底规避 alphaTab 自带弱电子音色，通过 `timeline.json` 映射时间到 `alphaTab` 实时光标与高亮音符！）。
  3. `VisualizerCanvas.tsx`：统一 2D Canvas 引擎支持 4 种视图——**钢琴 88 键下落瀑布流**（左手青蓝/右手琥珀金）、**吉他 6 弦/贝斯 4 弦指板**（按弦发光圆点+品位数字+拨弦振幅波纹）、**鼓组打击垫**（7 类鼓件脉冲发光）、**全乐队综合条**（紧凑钢琴+指板+鼓垫+歌词实时条）。
  4. `ExportDrawer.tsx`：一键下载全套谱包 ZIP（PDF / `.mscz` / MusicXML / MIDI）；动态演奏视频配置（内容模式：全乐队合奏 / 单乐器跟练；合奏上屏轨勾选 1~3 轨，横屏默认 2~3 轨、竖屏/480p 默认 1~2 轨；画幅 16:9 横屏 / 9:16 竖屏；清晰度 720p 标清 / 480p 轻量；单乐器轻伴奏滑块；人声音色；简谱开关）+ 渲染进度与「打开输出文件夹」按钮。
  5. `RenderStage.tsx`：精确按画幅尺寸无边框排版，挂载 `window.__SCORE_STUDIO_RENDER__`，确保每次 `seekTo(t)` 同步更新 `alphaTab` 光标滚动、Canvas 乐器联动与竖屏卡拉 OK 歌词条，等待双 `requestAnimationFrame` 后 resolve。
- [ ] **Step 4: 编译离线静态包并运行测试验证**
  Run: `cd frontend && npm install && npm run build` 随后运行 `dist\AI扒谱工作室\runtime\python\python.exe -m pytest tests\test_frontend_offline_bundle.py -v`
  Expected: 构建产出到 `dist\AI扒谱工作室\app\web_dist\`，零外链，虚拟时钟测试 PASS。
- [ ] **Step 5: Commit**
  Run: `git add frontend/ tests/test_frontend_offline_bundle.py && git commit -m "feat: add offline React + alphaTab studio UI and deterministic video render stage"`

---

### Task 11: 绿色免安装启动器、一页 A4《使用说明.pdf》、换路径全链路验收与百度网盘交付打包

**Files:**
- Create: `D:\ai\score-studio\launcher\启动AI扒谱工作室.bat`
- Create: `D:\ai\score-studio\launcher\停止服务.bat`
- Create: `D:\ai\score-studio\scripts\generate_user_guide.py`
- Create: `D:\ai\score-studio\scripts\package_release.ps1`
- Create: `D:\Users\czy\Desktop\AI扒谱工作室_百度网盘外发包\`（最终可转发交付目录）

**Interfaces:**
- Consumes: Task 1~10 全部产物。
- Produces:
  - 完整可移植绿色包 `dist\AI扒谱工作室\`（及桌面外发目录内副本/压缩归档 + `SHA256SUMS.txt` + 独立一页 A4 中文 `使用说明.pdf`）。

- [ ] **Step 1: 编写绿色启动器 `启动AI扒谱工作室.bat` 与 `停止服务.bat`**
  - `启动AI扒谱工作室.bat`：`@echo off` + `chcp 65001 >nul`，解析 `set "ROOT=%~dp0"`，设置全套离线环境变量，自动探测可用端口（默认 `18765`，被占顺延），拉起便携 Python 运行 `backend.server`，轮询 `/api/health` 就绪后自动打开默认浏览器，窗口展示清晰中文运行状态与提示（关闭本窗口或运行 `停止服务.bat` 即可安全停止）。
  - `停止服务.bat`：读取 `%~dp0logs\server.pid`，精准结束后端及子进程树并清理 PID 文件。
- [ ] **Step 2: 编写并运行 `scripts\generate_user_guide.py` 生成一页 A4 中文《使用说明.pdf》**
  排版精致清晰的 1 页 A4 PDF（使用本地中文字体如微软雅黑/思源黑体，无乱码）：包含 ① 电脑要求与显卡说明（含 NVIDIA 驱动 ≥ 572 自动 GPU 加速 / 无独显自动切 CPU 提示）、② 解压与双击启动 3 步指南、③ 高精/极速两档与导出视频说明、④ 专业修谱（MuseScore / Guitar Pro 导入 `.mscz`/`.musicxml`）与常见问答。将成品渲染成图片并用 `read_file` 目检确认严守 1 页 A4、排版清爽无截断。
- [ ] **Step 3: 编写并运行 `scripts\package_release.ps1` 组装完整 `dist\AI扒谱工作室\`**
  同步 `backend\`、`launcher\`、`使用说明.pdf`、静态 `web_dist\` 至 `dist\AI扒谱工作室\`，清理 `__pycache__` 与临时测试日志，输出最终目录体积统计报告。
- [ ] **Step 4: 执行终极换路径 + 干净离线环境端到端实测（验收铁门）**
  1. **换路径复制**：把 `dist\AI扒谱工作室\` 完整拷贝到含中文和空格的新路径 `D:\ai\score-studio-verify\测试 交付目录\AI扒谱工作室\`。
  2. **屏蔽宿主环境**：在清空系统 Python/Node/Git 的受控 `PATH`（仅保留 `C:\Windows\System32;C:\Windows`）下启动服务。
  3. **真歌双档全流程实测**：准备一首真实多乐器含人声歌曲（如中文/英文流行片段），先后用 **高精档** 与 **极速档** 跑通 Stage 1~5；验证 16 GB 内存全程平稳、6 轨 `.musicxml`/`.mid`/`.mscz`/`.pdf` 均正常生成、FluidSynth 音色有效且原曲/AI 响度平衡。
  4. **横竖屏动态视频实测 + 视觉目检**：渲染 `16:9 720p` 全乐队合奏 MP4、`16:9 720p` 吉他/钢琴单乐器跟练 MP4、以及 `9:16 720p` 竖屏 MP4；用 `ffprobe` 核验所有流与时长，并用 `ffmpeg` 抽取视频代表帧与导出 PDF 首页面转 PNG，**亲自调用 `read_file` 逐张目检**：确认乐谱无重叠、六线谱把位清晰、歌词与上方简谱准确不乱码、下方钢琴瀑布流/吉他指板/鼓垫高亮同步。
  5. **CPU 兼容模式冒烟实测**：设置 `SCORE_STUDIO_FORCE_CPU=1` 跑通极速档全链路（含 `libx264` 短视频渲染），确认无独显接收者零报错。
  6. 实测完成后彻底清理 `D:\ai\score-studio-verify\` 临时目录与打包内测试垃圾。
- [ ] **Step 5: 生成百度网盘最终外发包并 Commit**
  1. 在 `D:\Users\czy\Desktop\AI扒谱工作室_百度网盘外发包\` 放置：
     - 压缩归档包（`.zip` 或 4 GB 分卷 `.7z`，附 `SHA256SUMS.txt` 与简明解压说明）
     - 独立的一页 A4《使用说明.pdf》（方便随网盘链接直接转发）
     - 可直接打开体验的绿色快捷入口（指向 `D:\ai\score-studio\dist\AI扒谱工作室\启动AI扒谱工作室.bat`）
  2. Run: `git add launcher/ scripts/generate_user_guide.py scripts/package_release.ps1 && git commit -m "feat: add portable launchers, A4 user guide PDF, and Baidu Netdisk release packager"`
  Expected: 所有单元测试与真机验收全绿，百度网盘外发包就绪。
