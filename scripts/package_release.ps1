$ErrorActionPreference = "Stop"

$repo = "D:\ai\score-studio"
$bundle = "$repo\dist\AI扒谱工作室"
$desktopOut = "D:\Users\czy\Desktop\AI扒谱工作室_百度网盘外发包"

Write-Output "=== 1. Syncing backend, launchers, and user guide into portable bundle ==="
if (Test-Path "$bundle\app\backend") { Remove-Item "$bundle\app\backend" -Recurse -Force }
Copy-Item "$repo\backend" "$bundle\app\backend" -Recurse -Force
Get-ChildItem "$bundle\app\backend" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Copy-Item "$repo\launcher\启动AI扒谱工作室.bat" "$bundle\启动AI扒谱工作室.bat" -Force
Copy-Item "$repo\launcher\停止服务.bat" "$bundle\停止服务.bat" -Force
Copy-Item "$repo\launcher\README_给AI_Agent.md" "$bundle\README_给AI_Agent.md" -Force

# Clean any leftover workspace/logs/tmp in bundle before packaging
if (Test-Path "$bundle\workspace") { Get-ChildItem "$bundle\workspace" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path "$bundle\logs") { Get-ChildItem "$bundle\logs" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path "$bundle\models\separation\_tmp") { Remove-Item "$bundle\models\separation\_tmp" -Recurse -Force -ErrorAction SilentlyContinue }

# Generate 1-page A4 Chinese User Guide PDF
$py = "$bundle\runtime\python\python.exe"
$env:PYTHONNOUSERSITE = "1"
& $py "$repo\scripts\generate_user_guide.py"

# Compute unzipped size
$bytes = (Get-ChildItem $bundle -Recurse -File | Measure-Object Length -Sum).Sum
Write-Output ("Portable bundle unzipped size: {0:N2} GB" -f ($bytes / 1GB))

Write-Output "=== 2. Packaging archive for Baidu Netdisk on Desktop ==="
New-Item -ItemType Directory -Force -Path $desktopOut | Out-Null
Copy-Item "$bundle\使用说明.pdf" "$desktopOut\使用说明.pdf" -Force
Copy-Item "$bundle\README_给AI_Agent.md" "$desktopOut\README_给AI_Agent.md" -Force

$archiveBase = "$desktopOut\AI扒谱工作室_全离线绿色版.zip"
if (Test-Path $archiveBase) { Remove-Item $archiveBase -Force }

# Use tar.exe -a -c -f (built into Win11, supports ZIP64 >4GB cleanly, much faster than Compress-Archive!)
Write-Output "Creating ZIP64 archive via Windows tar.exe..."
Push-Location "$repo\dist"
& tar.exe -a -c -f $archiveBase "AI扒谱工作室"
$tarRc = $LASTEXITCODE
Pop-Location
if ($tarRc -ne 0) { throw "tar.exe failed with code $tarRc" }

$archSize = (Get-Item $archiveBase).Length
Write-Output ("Archive created: {0} ({1:N2} GB)" -f $archiveBase, ($archSize / 1GB))

# Write SHA-256 checksum
$hash = (Get-FileHash -Path $archiveBase -Algorithm SHA256).Hash
"$hash  AI扒谱工作室_全离线绿色版.zip" | Set-Content "$desktopOut\SHA256SUMS.txt" -Encoding UTF8
Write-Output "SHA256: $hash"
Write-Output "=== PACKAGE COMPLETE ==="
