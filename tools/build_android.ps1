param([switch]$WebReady, [switch]$Vehicle)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$signDir = Join-Path $env:LOCALAPPDATA 'FinalSprint\signing'
$storePath = Join-Path $signDir 'release.jks'
$passPath = Join-Path $signDir 'password.dpapi'
function Confirm-Result($action) {
    if ($LASTEXITCODE -ne 0) { throw "$action 未完成（退出码 $LASTEXITCODE）。" }
}

Push-Location $projectRoot
try {
    if (-not $env:ANDROID_HOME) {
        $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
        if (-not (Test-Path $env:ANDROID_HOME)) {
            $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'FinalSprint\sdk'
        }
    }
    $jdk = Join-Path $env:USERPROFILE '.workbuddy\binaries\jdk\jdk-21.0.13+9'
    if (Test-Path -LiteralPath $jdk) { $env:JAVA_HOME = $jdk }
    if (-not $env:JAVA_HOME) { throw '请设置 JAVA_HOME，指向 JDK 21。' }
    $keytool = Join-Path $env:JAVA_HOME 'bin\keytool.exe'
    $gradle = Join-Path $env:USERPROFILE '.workbuddy\binaries\gradle\gradle-8.11.1\bin\gradle.bat'
    if (-not (Test-Path -LiteralPath $gradle)) { $gradle = Join-Path $projectRoot 'android\gradlew.bat' }
    if (-not (Test-Path -LiteralPath $signDir)) { New-Item -ItemType Directory -Path $signDir | Out-Null }
    if ((Test-Path -LiteralPath $storePath) -ne (Test-Path -LiteralPath $passPath)) {
        throw '现有签名材料不完整。请恢复该应用原有的密钥和受保护的密码。'
    }
    if (Test-Path -LiteralPath $passPath) {
        $secret = Get-Content -LiteralPath $passPath -Raw | ConvertTo-SecureString
    } else {
        $random = [byte[]]::new(36)
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($random) } finally { $rng.Dispose() }
        $secret = ConvertTo-SecureString -String ([Convert]::ToBase64String($random)) -AsPlainText -Force
        [Array]::Clear($random, 0, $random.Length)
    }
    $env:FINALSPRINT_KEY_PASSWORD = [Net.NetworkCredential]::new('', $secret).Password
    $env:FINALSPRINT_KEYSTORE = $storePath
    if (-not (Test-Path -LiteralPath $storePath)) {
        & $keytool -genkeypair -storetype PKCS12 -keystore $storePath -storepass:env FINALSPRINT_KEY_PASSWORD -keypass:env FINALSPRINT_KEY_PASSWORD -alias finalsprint -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=FinalSprint, O=FinalSprint'
        Confirm-Result '创建应用签名'
        $secret | ConvertFrom-SecureString | Set-Content -LiteralPath $passPath -NoNewline -Encoding ascii
    }
    $variant = @()
    if ($Vehicle) {
        $course = 'internal/vehicle/智能车辆与自主导航控制技术.frev'
        & python -X utf8 finalsprint/scripts/validate_and_pack.py --teaching --check $course
        Confirm-Result '校验智能车辆题库'
        $assets = 'internal/vehicle-native'
        $env:VITE_BUNDLED_COURSE = 'dlut-vehicle-nav'
        & npm.cmd run build -- --outDir "$assets/public"
        Confirm-Result '构建智能车辆专版'
        Copy-Item android/app/src/main/assets/capacitor.*.json -Destination $assets
        Copy-Item -LiteralPath $course -Destination "$assets/public/vehicle.frev"
        Remove-Item -LiteralPath "$assets/public/demo.frev"
        $variant = @('-PvehicleEdition')
    } else {
        if (-not $WebReady) {
            & npm.cmd run build
            Confirm-Result '构建网页'
        }
        & npx.cmd --no-install cap sync android
        Confirm-Result '同步安卓资源'
    }
    & $gradle -p android assembleRelease --no-daemon --console=plain @variant
    Confirm-Result '构建安卓应用'
    $apk = Join-Path $projectRoot 'android\app\build\outputs\apk\release\app-release.apk'
    $buildTools = Get-ChildItem (Join-Path $env:ANDROID_HOME 'build-tools') -Directory |
        Where-Object { $_.Name -match '^\d+\.\d+\.\d+$' } | Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
    & (Join-Path $buildTools.FullName 'apksigner.bat') verify --verbose $apk
    Confirm-Result '校验 APK 签名'
    $releaseDir = Join-Path $projectRoot 'release'
    if (-not (Test-Path -LiteralPath $releaseDir)) { New-Item -ItemType Directory -Path $releaseDir | Out-Null }
    $name = if ($Vehicle) { 'FinalSprint-Vehicle-1.6.8.apk' } else { 'FinalSprint-1.6.8.apk' }
    $output = Join-Path $releaseDir $name
    Copy-Item -LiteralPath $apk -Destination $output
    Write-Output $output
} finally {
    if ($Vehicle) { Remove-Item Env:VITE_BUNDLED_COURSE -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath Env:FINALSPRINT_KEY_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath Env:FINALSPRINT_KEYSTORE -ErrorAction SilentlyContinue
    Pop-Location
}
