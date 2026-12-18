# Local/CI build of the Windows installer.  Usage (repo root, PowerShell):
#   pip install -r windows/requirements-windows.txt
#   ./windows/build.ps1 [-FfmpegZip <path>]      # output: windows/Output/AnyLoader-Setup-<version>.exe
param([string]$FfmpegZip = "")
$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot/.."
Set-Location $root

$version = (Select-String -Path core/routes.py -Pattern '^VERSION\s*=\s*"([\d.]+)"').Matches[0].Groups[1].Value
Write-Host "Building AnyLoader $version"

New-Item -ItemType Directory -Force windows/build | Out-Null
python -c "from PIL import Image; Image.open('web/templates/favicon.ico').convert('RGBA').save('windows/build/AnyLoader.ico', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])"

# 1) launcher + python runtime
pyinstaller windows/anyloader.spec --noconfirm --distpath windows/build/dist --workpath windows/build/work
$dist = "windows/build/dist/AnyLoader"

# 2) app sources as plain files
$app = "$dist/app"
Remove-Item -Recurse -Force $app -ErrorAction SilentlyContinue
New-Item -ItemType Directory $app | Out-Null
Copy-Item app.py, requirements.txt $app
foreach ($d in "core","sites","extractors","web") {
  Copy-Item -Recurse $d "$app/$d"
}
Get-ChildItem $app -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force

# 3) ffmpeg
if (-not $FfmpegZip) {
  $FfmpegZip = "windows/build/ffmpeg.zip"
  if (-not (Test-Path $FfmpegZip)) {
    Invoke-WebRequest "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-lgpl.zip" -OutFile $FfmpegZip
  }
}
Expand-Archive $FfmpegZip windows/build/ffmpeg -Force
Copy-Item (Get-ChildItem windows/build/ffmpeg -Recurse -Filter ffmpeg.exe | Select-Object -First 1).FullName $dist
Copy-Item (Get-ChildItem windows/build/ffmpeg -Recurse -Filter ffprobe.exe | Select-Object -First 1).FullName $dist

# 4) WebView2 bootstrapper (only run by the installer when the runtime is missing)
if (-not (Test-Path windows/build/MicrosoftEdgeWebview2Setup.exe)) {
  Invoke-WebRequest "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile windows/build/MicrosoftEdgeWebview2Setup.exe
}

# 5) installer
$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $iscc "/DAppVersion=$version" windows/installer.iss
$out = "windows/Output/AnyLoader-Setup-$version.exe"
(Get-FileHash $out -Algorithm SHA256).Hash.ToLower() + "  AnyLoader-Setup-$version.exe" | Set-Content "$out.sha256" -Encoding ascii
Write-Host "Done: $out"
