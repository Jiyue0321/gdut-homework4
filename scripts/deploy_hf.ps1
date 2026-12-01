# 把当前提交推送到 Hugging Face Space（Docker SDK）。
#
# 用法：
#   $env:HF_SPACE = "你的用户名/mockstar-interview"
#   $env:HF_TOKEN = "hf_xxxxxxxx"
#   .\scripts\deploy_hf.ps1
#
# 只推送 git 已跟踪的内容，不会上传 .env、.venv、node_modules 等本地文件。
# 每次执行会用当前 HEAD 覆盖 Space 的 main 分支，Space 随后自动重新构建。

param(
    [string]$Space = $env:HF_SPACE,
    [string]$Token = $env:HF_TOKEN
)

$ErrorActionPreference = "Stop"

if (-not $Space -or $Space -notmatch "^[^/]+/[^/]+$") {
    throw "请设置 HF_SPACE，格式为 用户名/Space名，例如 alice/mockstar-interview"
}
if (-not $Token) {
    throw "请设置 HF_TOKEN（Hugging Face → Settings → Access Tokens，权限选 Write）"
}

$root = Split-Path -Parent $PSScriptRoot
$spaceReadme = Join-Path $root "deploy\huggingface\README.md"
if (-not (Test-Path $spaceReadme)) {
    throw "找不到 Space README 模板：$spaceReadme"
}

$work = Join-Path $env:TEMP ("mockstar-hf-" + [guid]::NewGuid().ToString("N"))
$archive = Join-Path $work "src.zip"
New-Item -ItemType Directory -Path $work -Force | Out-Null

try {
    Write-Host "导出当前提交：$(git -C $root rev-parse --short HEAD)"
    git -C $root archive --format=zip --output=$archive HEAD
    Expand-Archive -Path $archive -DestinationPath $work -Force
    Copy-Item $spaceReadme (Join-Path $work "README.md") -Force

    git -C $work init -b main | Out-Null
    git -C $work add -A
    git -C $work -c user.name="mockstar-deploy" -c user.email="deploy@localhost" `
        commit -m "deploy: $(git -C $root log -1 --pretty=%s)" | Out-Null

    $user = $Space.Split("/")[0]
    $remote = "https://${user}:${Token}@huggingface.co/spaces/$Space"
    git -C $work remote add origin $remote
    Write-Host "推送到 Hugging Face：$Space"
    git -C $work push --force origin main

    Write-Host ""
    Write-Host "完成。Space 会自动构建，地址可在 Space 页面复制（通常为 https://<user>-<space>.hf.space）。"
}
finally {
    if (Test-Path $work) {
        Remove-Item -Recurse -Force $work
    }
}
