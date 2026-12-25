# AI 扒谱工作室（ScoreStudio）

导入一首完整混音歌曲，自动完成**多轨分离 → 分乐器专职扒谱 → 人声歌词识别与音符对齐 → 乐理清洗与习惯谱型排版 → 内置免费真采样音色演奏与原曲 A/B 对比 → 带谱面高亮与乐器联动的横/竖屏动态演奏视频渲染**。

## 核心特性

- **6 轨分离与习惯谱型**：
  - **钢琴 / 键盘**：高低音双行五线谱（大谱表，动态规划自动拆分左右手）
  - **吉他**：六线谱 TAB（Viterbi 最小手指跨度把位优化）+ 五线谱对照
  - **贝斯**：四线谱 TAB + 低音五线谱
  - **鼓组**：标准五线打击乐鼓谱（底鼓、军鼓、闭/开踩镲、通鼓、吊镲、叮叮镲）
  - **人声**：单行五线谱 + 自动识别对齐歌词（音符下方）+ 可选首调简谱数字对照（音符上方）
  - **其他乐器**：统一归为一轨五线谱
- **两档模式**：高精精扒档（`BS-RoFormer` + `htdemucs_6s` + `Transkun` + `Basic Pitch ONNX` + `torchfcpe` + `faster-whisper medium`）与极速预览档自由切换。
- **16 GB 内存防爆架构**：`backend/server.py` 严禁导入重型 AI 库（常驻内存 < 80 MB），全部 6 个计算阶段均以独立短命子进程严格串行执行，落盘即退出释放全部内存与显存。
- **内置高质感采样音色与 A/B 对比**：便携 `FluidSynth` + 免费开源采样库，支持单轨独奏/静音、0.5x–1.5x 不变调变速、人声代奏音色切换（长笛/小提琴/合成领奏/合唱）以及原曲/AI 零延迟 A/B 对比。
- **横/竖屏动态演奏视频**：前端 React + 离线 `alphaTab` + 2D Canvas（钢琴 88 键瀑布流 / 吉他 6 弦 & 贝斯 4 弦指板 / 鼓垫），由 Windows 内置 Microsoft Edge 无头 CDP 确定性虚拟时钟逐帧管道直喂 `FFmpeg` 输出 16:9 / 9:16（720p / 480p @ 30fps）MP4。
- **专业软件可精修导出**：一键下载 `.zip` 乐谱包（含出版级 PDF、MuseScore `.mscz`、MusicXML `.musicxml`、MIDI `.mid`）。

## 目录结构

```text
backend/                 FastAPI 轻量主控 + 6 阶段独立子进程 AI/乐理/采样/视频管线
frontend/                React + TypeScript + Vite + 离线 alphaTab 工作台与 /render-stage
launcher/                Windows 全离线绿色启动器（启动AI扒谱工作室.bat / 停止服务.bat）
scripts/                 离线模型下载、一页 A4《使用说明.pdf》生成、端到端验收与发包脚本
tests/                   26 项 pytest 单元测试与集成测试
docs/superpowers/        设计规范与分步实施计划
```

## 从源码运行（开发者）

1. **Python 后端（推荐 Python 3.12）**：
   - 安装依赖：`torch`（有 NVIDIA 显卡建议 `cu128`）、`torchaudio`、`onnxruntime-gpu`、`audio-separator`、`demucs`、`transkun`、`basic-pitch`（ONNX）、`torchfcpe`、`faster-whisper`、`librosa`、`pretty_midi`、`music21`、`fastapi`、`uvicorn`、`websockets`、`soundfile`。
   - 准备 `ffmpeg`、`ffprobe`、`fluidsynth`、可选 `MuseScore 4` CLI 及免费 SoundFont（`.sf2`）。
2. **前端构建（Node 20+）**：
   ```bash
   cd frontend
   npm install
   npm run build
   ```
3. **启动服务**：
   ```bash
   python -m backend.server --host 127.0.0.1 --port 18765
   ```
4. **运行测试**：
   ```bash
   pytest tests/ -v
   ```

## 绿色整合包常见无法启动排查（发给同学时看这里）

如果别人拿到百度网盘绿色整合包后双击 `启动AI扒谱工作室.bat` 打不开，按下面 4 条排查（90% 是第 1 或第 2 条）：
1. **必须先完整解压**：不能在压缩软件预览窗口里直接双击 `.bat`，必须完整解压到磁盘目录（建议放在英文或较短路径如 `D:\ScoreStudio\`）后再双击。
2. **查看实际报错日志**：打开软件目录下的 `logs\server.log`（发给开发者或贴给 AI 一眼就能定位具体原因）。
3. **杀软/Windows Defender 误拦截**：首次运行若弹出蓝屏 SmartScreen 提示，点「更多信息 → 仍要运行」；如杀软隔离了 `runtime\bin\ffmpeg.exe` 或 `fluidsynth.exe`，需放行恢复。
4. **端口冲突或系统自带解压截断**：6.4 GB ZIP64 压缩包建议用 **7-Zip / Bandizip / WinRAR** 解压（旧版 Windows 资源管理器内置解压偶尔会对 >4 GB ZIP 漏文件）。
