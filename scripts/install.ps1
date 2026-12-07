# 一键装依赖（Windows PowerShell）
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
# 国内网络会先试清华镜像，失败再回退官方源。

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot   # 包根目录
Set-Location $root

Write-Host "=== 1/3 检查 Python ===" -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[x] 没找到 python。装 Python 3.10+ 并勾选 Add to PATH。" -ForegroundColor Red
    exit 1
}
$ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
Write-Host "Python $ver"
if ([version]$ver -lt [version]"3.10") {
    Write-Host "[x] 版本过低，需要 >= 3.10" -ForegroundColor Red
    exit 1
}

Write-Host "`n=== 2/3 安装依赖 ===" -ForegroundColor Cyan
$req = Join-Path $root "requirements.txt"
$mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"
& python -m pip install --upgrade pip --quiet
$ok = $false
try {
    & python -m pip install -r $req -i $mirror
    $ok = ($LASTEXITCODE -eq 0)
} catch { $ok = $false }
if (-not $ok) {
    Write-Host "镜像失败，回退官方源…" -ForegroundColor Yellow
    & python -m pip install -r $req
}

Write-Host "`n=== 3/3 自检 ===" -ForegroundColor Cyan
& python (Join-Path $root "scripts\check_env.py")

Write-Host @"

下一步：
  1) 启动微信并扫码登录（保持登录）
  2) 用【管理员】PowerShell 运行：
     python scripts\extract_keys.py --account-dir "你的账号目录"
  3) 然后：
     python scripts\wx.py sessions
     python scripts\wx.py messages --chat "某人" --limit 20 --voice
"@ -ForegroundColor Green
