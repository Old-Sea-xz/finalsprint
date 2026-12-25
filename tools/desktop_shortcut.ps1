param([string]$Desktop = [Environment]::GetFolderPath('DesktopDirectory'))
$ErrorActionPreference = 'Stop'
$exe = Join-Path (Split-Path -Parent $PSScriptRoot) 'release\FinalSprint.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw '请先在项目根目录依次运行 npm ci、npm run build、pwsh -File tools/build_desktop.ps1 生成 release\FinalSprint.exe。'
}
$folder = Split-Path -Parent $exe
$link = Join-Path $Desktop '期末速通.lnk'
$shell = New-Object -ComObject WScript.Shell
$icon = Join-Path $PSScriptRoot 'FinalSprint.ico'
$location = if (Test-Path -LiteralPath $icon) { "$icon,0" } else { "$exe,0" }
$old = Join-Path $Desktop '期末冲刺 FinalSprint.lnk'
if ((Test-Path -LiteralPath $old) -and !(Test-Path -LiteralPath $link)) {
    $existing = $shell.CreateShortcut($old)
    if ($existing.TargetPath -eq $exe -and !$existing.Arguments -and $existing.WorkingDirectory -eq $folder) {
        Rename-Item -LiteralPath $old -NewName '期末速通.lnk'
    }
}
$shortcut = $shell.CreateShortcut($link)
if (Test-Path -LiteralPath $link) {
    if ($shortcut.TargetPath -ne $exe -or $shortcut.Arguments -or $shortcut.WorkingDirectory -ne $folder) {
        throw "已有同名快捷方式，未覆盖。请先重命名旧快捷方式：$link"
    }
    $shortcut.IconLocation = $location
    $shortcut.Description = '期末速通 · 局域网同步与扫码传课'
    $shortcut.Save()
    Write-Output "快捷方式已存在：$link"
    return
}
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $folder
$shortcut.IconLocation = $location
$shortcut.Description = '期末速通 · 局域网同步与扫码传课'
$shortcut.Save()
Write-Output "已创建：$link"
