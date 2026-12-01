# 无卡公网演示：本机启动 FastAPI，再用 Cloudflare Quick Tunnel 暴露一个临时 HTTPS 地址。
#
# 用法：
#   .\scripts\serve_public.ps1
#
# 需要：
#   - 已安装 cloudflared：winget install --id Cloudflare.cloudflared
#   - 项目依赖已安装；缺 frontend/dist 时脚本会先 npm ci + build
#
# 地址每次启动都会变化；电脑休眠、关机或关闭窗口后地址失效。
# 适合答辩现场演示，不适合长期在线服务。

param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

$cloudflared = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $cloudflared) {
    throw "未找到 cloudflared。先执行：winget install --id Cloudflare.cloudflared，然后重开终端。"
}

if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    Write-Host "未找到前端构建产物，开始 npm ci + build ..."
    Push-Location $root
    try {
        npm.cmd --prefix frontend ci --no-audit --no-fund
        npm.cmd --prefix frontend run build
    }
    finally {
        Pop-Location
    }
}

$logDir = Join-Path $env:TEMP ("mockstar-tunnel-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$apiOut = Join-Path $logDir "api.out.log"
$apiErr = Join-Path $logDir "api.err.log"
$tunnelOut = Join-Path $logDir "tunnel.out.log"
$tunnelErr = Join-Path $logDir "tunnel.err.log"

Write-Host "启动 FastAPI：http://127.0.0.1:$Port"
$api = Start-Process -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "interview_api:app", "--host", "127.0.0.1", "--port", "$Port") `
    -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $apiOut -RedirectStandardError $apiErr

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $response = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/api/config" -TimeoutSec 2
        if ($response.StatusCode -eq 200) {
            $ready = $true
            break
        }
    }
    catch {
        # 还没起来，继续等
    }
}
if (-not $ready) {
    Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
    throw "FastAPI 没有在 40 秒内启动，查看日志：$apiErr"
}

Write-Host "启动 Cloudflare 临时隧道 ..."
$tunnel = Start-Process -FilePath $cloudflared.Source `
    -ArgumentList @("tunnel", "--url", "http://127.0.0.1:$Port", "--no-autoupdate") `
    -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $tunnelOut -RedirectStandardError $tunnelErr

$url = $null
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    $text = ""
    foreach ($file in @($tunnelOut, $tunnelErr)) {
        if (Test-Path $file) {
            $text += (Get-Content $file -Raw -ErrorAction SilentlyContinue)
        }
    }
    if ($text -match "https://[a-z0-9-]+\.trycloudflare\.com") {
        $url = $Matches[0]
        break
    }
}

if (-not $url) {
    Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
    throw "没有拿到隧道地址，查看日志：$tunnelErr"
}

Write-Host ""
Write-Host "公网地址：$url" -ForegroundColor Green
Write-Host "健康检查：$url/api/config"
Write-Host ""
Write-Host "把下面这行写进 Streamlit Secrets，然后重启 Streamlit：" -ForegroundColor Yellow
Write-Host "VUE_APP_URL = `"$url`""
Write-Host ""
Write-Host "保持本窗口打开；按 Ctrl+C 结束。"
Write-Host "注意：地址是公开的，演示结束后及时关闭，避免别人消耗你的模型额度。"

try {
    Wait-Process -Id $api.Id
}
finally {
    Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
    Write-Host "已停止 FastAPI 与隧道。"
}
