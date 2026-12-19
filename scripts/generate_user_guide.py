"""Generate a crisp, 1-page A4 Chinese User Guide PDF (使用说明.pdf) using ReportLab + Microsoft YaHei."""
from __future__ import annotations

from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


def generate_pdf(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Register Windows Microsoft YaHei (regular + bold)
    font_reg = Path(r"C:\Windows\Fonts\msyh.ttc")
    font_bold = Path(r"C:\Windows\Fonts\msyhbd.ttc")
    if font_reg.exists():
        pdfmetrics.registerFont(TTFont("MSYH", str(font_reg), subfontIndex=0))
    if font_bold.exists():
        pdfmetrics.registerFont(TTFont("MSYH-B", str(font_bold), subfontIndex=0))
    f_reg = "MSYH" if font_reg.exists() else "Helvetica"
    f_bold = "MSYH-B" if font_bold.exists() else f_reg

    w, h = A4  # 595.27 x 841.89 pt
    c = canvas.Canvas(str(out_path), pagesize=A4)

    # Top header banner
    c.setFillColor(colors.HexColor("#14161B"))
    c.rect(0, h - 34 * mm, w, 34 * mm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#E5A93C"))
    c.rect(0, h - 35.2 * mm, w, 1.2 * mm, stroke=0, fill=1)

    c.setFillColor(colors.HexColor("#FAF8F4"))
    c.setFont(f_bold, 19)
    c.drawString(18 * mm, h - 16 * mm, "AI 扒谱工作室（ScoreStudio）使用说明")
    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.setFont(f_reg, 9.5)
    c.drawString(18 * mm, h - 25 * mm, "Windows 10/11 全离线绿色免安装版 · 自动分轨扒谱 · 内置真采样演奏 · 横竖屏动态演奏视频")

    y = h - 44 * mm

    def section(title: str, items: list[str]):
        nonlocal y
        c.setFillColor(colors.HexColor("#14161B"))
        c.setFont(f_bold, 11.5)
        c.drawString(18 * mm, y, title)
        c.setStrokeColor(colors.HexColor("#E5A93C"))
        c.setLineWidth(1.2)
        c.line(18 * mm, y - 2 * mm, 64 * mm, y - 2 * mm)
        y -= 7.2 * mm
        c.setFillColor(colors.HexColor("#262626"))
        c.setFont(f_reg, 9.2)
        for line in items:
            c.drawString(20 * mm, y, line)
            y -= 5.4 * mm
        y -= 3.2 * mm

    section("一、三步快速上手（零安装、零联网）", [
        "1. 完整解压压缩包到任意磁盘目录（支持中文路径，建议放 D 盘，无需安装 Python / Node / 插件）。",
        "2. 双击文件夹里的「启动AI扒谱工作室.bat」，等待数秒后浏览器将自动打开本地工作台。",
        "3. 拖入任意歌曲（MP3 / WAV / FLAC / M4A / OGG）→ 选「高精精扒（默认）」或「极速预览」→ 一键开始。",
        "   使用完毕直接关闭黑框窗口，或双击「停止服务.bat」即可安全退出，不留后台残留。",
    ])

    section("二、电脑配置与自动硬件兼容说明", [
        "• 系统要求：Windows 10 / 11（64 位），内存建议 16 GB 及以上，内置 Microsoft Edge 浏览器（系统自带）。",
        "• 有 NVIDIA 显卡（RTX 20/30/40/50）：驱动 ≥ 572 自动开启 CUDA 加速与 NVENC 视频硬编（几分钟出全套）。",
        "• 无独显 / AMD 核显 / 旧驱动：软件自动平滑切换为「CPU 兼容模式 + x264 软编」，绝不报错闪退，",
        "  工作台左上角会清晰标注当前模式；CPU 模式下建议优先选用「极速预览档」与「480p 轻量」视频。",
        "• 16 GB 内存防卡死保护：全部 AI 阶段按独立子进程严格串行，跑完一步立即彻底释放内存与显存。",
    ])

    section("三、核心功能与导出文件说明", [
        "• 6 轨习惯谱型：钢琴（双行大谱表）、吉他（六线谱 TAB + 五线谱）、贝斯（四线谱 + 低音谱）、",
        "  鼓组（标准五线鼓谱）、人声（五线谱 + 自动识别对齐歌词 + 可选上方首调简谱数字）、其他乐器（统一一轨）。",
        "• 真采样试听与对比：内置 1.1 GB 免费高质感音色库，支持单轨独奏/静音、0.5x–1.5x 不变调变速、",
        "  人声代奏音色切换（长笛/小提琴/领奏合成/合唱），以及「AI 采样演奏 / 原曲」零延迟一键 A/B 对比。",
        "• 导出专业乐谱精修：点击「导出谱子与视频」可下载 .zip 乐谱包（含 PDF / .mscz / MusicXML / MIDI），",
        "  可直接用 MuseScore 4 打开 .mscz 或用 Guitar Pro 导入 .musicxml 继续精修。",
        "• 动态演奏视频：支持「全乐队合奏（可自选 1~3 轨上屏防重叠）」与「单乐器跟练」，",
        "  默认 16:9 横屏（720p），支持一键切 9:16 竖屏与 480p 轻量档，联动钢琴瀑布流 / 吉他指板 / 鼓垫。",
    ])

    section("四、关于 API 与交由桌面 AI Agent 代管", [
        "• 核心功能全程本地离线免费运行，不需要填写任何 API Key，也没有任何联网费用或隐私外传。",
        "• 如需自行扩展云端 AI 能力，请在软件根目录参考「README_给AI_Agent.md」自行填写你自己的 API Key。",
        "• 如果你平时使用桌面 AI Agent（如 Antigravity / Claude Code / Codex / OpenCode / Hermes），",
        "  可以直接把整个「AI扒谱工作室」文件夹和「README_给AI_Agent.md」交给你的 AI Agent 代为启动、",
        "  批量扒谱、调参或二次定制。",
    ])

    # Footer
    c.setStrokeColor(colors.HexColor("#E5E7EB"))
    c.setLineWidth(0.6)
    c.line(18 * mm, 16 * mm, w - 18 * mm, 16 * mm)
    c.setFillColor(colors.HexColor("#6B7280"))
    c.setFont(f_reg, 8.2)
    c.drawString(18 * mm, 10.5 * mm, "AI 扒谱工作室 ScoreStudio v1.0 · 故障排查日志位于软件目录 logs\\server.log 与 workspace\\<任务>\\pipeline.log")

    c.showPage()
    c.save()
    print(f"[PDF OK] {out_path} ({out_path.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    generate_pdf(Path(r"D:\ai\score-studio\dist\AI扒谱工作室\使用说明.pdf"))
