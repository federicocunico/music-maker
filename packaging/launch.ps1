# Starts Music Maker. The first time, it downloads what may not be packed with it:
# Python and the packages (with uv, from the lock file), ffmpeg and the models.
# Everything goes into this folder; nothing is added to PATH.
param(
    [switch]$SignIn,     # offer the sign-in for the main model again
    [switch]$SetupOnly,  # stop before the studio opens
    [switch]$Yes         # answer every question with its default, for tests
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Host.UI.RawUI.WindowTitle = 'Music Maker'
$Here = $PSScriptRoot
$App = Join-Path $Here 'app'
$Data = Join-Path $Here 'data'
$System = Join-Path $env:SystemRoot 'System32'

$MinDriver = 525
$NeededGB = 20
$FfmpegUrl = 'https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-essentials_build.zip'
$FfmpegSha256 = 'e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673'

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Yellow
    if (-not $Yes) { Read-Host 'Press Enter to close this window' | Out-Null }
    exit 1
}

function Set-Surroundings {
    # Settings of other Python programs on this computer must not reach this one.
    Get-ChildItem Env: | Where-Object { $_.Name -match '^(PYTHON|UV_|CONDA|VIRTUAL_ENV|HF_|HUGGING)' } |
        ForEach-Object { Remove-Item "Env:$($_.Name)" }
    $env:PATH = "$Here\tools;$Data\ffmpeg;$System;$env:SystemRoot;$System\WindowsPowerShell\v1.0"
    $env:PYTHONPATH = "$App\src"
    $env:PYTHONUTF8 = '1'
    $env:UV_PROJECT_ENVIRONMENT = "$Data\packages"
    $env:UV_PYTHON_INSTALL_DIR = "$Data\python"
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = "$Data\cache"
    $env:UV_NO_CONFIG = '1'
    $env:HF_HOME = "$Data\huggingface"
    $env:NUMBA_CACHE_DIR = "$Data\numba"
    $env:MUSIC_MAKER_MODELS = "$Data\models"
    $env:MUSIC_MAKER_WORKSPACE = Join-Path $env:USERPROFILE 'Music Maker'
    $env:MUSIC_MAKER_CLIENT = '1'
}

function Get-GpuProblem {
    $tool = Join-Path $System 'nvidia-smi.exe'
    if (-not (Test-Path $tool)) { return 'No NVIDIA graphics card was found, or its driver is not installed.' }
    $ErrorActionPreference = 'Continue'  # otherwise a message of the tool would end the script
    $line = & $tool --query-gpu=name,driver_version --format=csv,noheader 2>$null | Select-Object -First 1
    if ($LASTEXITCODE -ne 0 -or -not $line) { return 'The NVIDIA driver does not answer.' }
    $name, $driver = $line -split ',\s*'
    if ([int]($driver -split '\.')[0] -lt $MinDriver) {
        return "The driver $driver of your $name is too old. Install version $MinDriver or newer from https://www.nvidia.com/drivers."
    }
    Write-Host "Graphics card: $name"
}

function Test-Computer {
    $problem = Get-GpuProblem
    if ($problem) {
        Write-Host $problem -ForegroundColor Yellow
        Write-Host 'Without a usable card a song takes hours instead of minutes.'
        $answer = if ($Yes) { 'c' } else { Read-Host 'Type C to continue anyway, or press Enter to stop' }
        if ($answer -ne 'c') { exit 0 }
    }
    $free = (New-Object System.IO.DriveInfo ([IO.Path]::GetPathRoot($Here))).AvailableFreeSpace / 1GB
    if ($free -lt $NeededGB) {
        Stop-WithMessage ('{0:N0} GB are free on this drive, and about {1} GB are needed. Free some space and start again.' -f $free, $NeededGB)
    }
}

function Install-Packages {
    $lock = (Get-FileHash "$App\uv.lock" -Algorithm SHA256).Hash
    $done = "$Data\packages.txt"
    if ((Test-Path $done) -and (Get-Content $done) -eq $lock) { return }
    Test-Computer
    Write-Host ''
    Write-Host 'Downloading Python and the packages, about 4 GB. You can close this window: the next start continues.'
    # uv checks every file against the lock file, and keeps the finished ones.
    & "$Here\tools\uv.exe" sync --frozen --no-dev --no-install-project --directory $App
    if ($LASTEXITCODE -ne 0) {
        Stop-WithMessage 'The download did not finish. Check the internet connection and start Music Maker again; what is there is kept.'
    }
    Set-Content $done $lock
}

function Install-Ffmpeg {
    $folder = "$Data\ffmpeg"
    if ((Test-Path "$folder\ffmpeg.exe") -and (Test-Path "$folder\ffprobe.exe")) { return }
    Write-Host 'Downloading ffmpeg, about 100 MB.'
    $file = "$Data\ffmpeg.zip"
    & "$System\curl.exe" --fail --location --silent --show-error --continue-at - --output $file $FfmpegUrl
    $right = (Test-Path $file) -and (Get-FileHash $file -Algorithm SHA256).Hash -eq $FfmpegSha256
    if (-not $right) {
        # A part of the file is kept only when the connection broke: anything else is not the expected file.
        if ($LASTEXITCODE -eq 0 -or $LASTEXITCODE -eq 33) { Remove-Item $file -ErrorAction SilentlyContinue }
        Stop-WithMessage 'ffmpeg could not be downloaded, or the file is not the expected one. It was not used. Start Music Maker again to retry.'
    }
    $unpacked = "$Data\ffmpeg.tmp"
    if (Test-Path $unpacked) { Remove-Item $unpacked -Recurse -Force }
    Expand-Archive $file $unpacked
    New-Item -ItemType Directory -Force $folder | Out-Null
    # ffmpeg.exe last: together with ffprobe.exe it means that this step is finished.
    foreach ($name in 'LICENSE', 'ffprobe.exe', 'ffmpeg.exe') {
        Get-ChildItem $unpacked -Recurse -Filter $name | Select-Object -First 1 | Move-Item -Destination $folder -Force
    }
    Remove-Item $unpacked -Recurse -Force
    Remove-Item $file
}

function Invoke-MusicMaker {
    & "$Data\packages\Scripts\python.exe" -m music_maker.cli @args
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Music Maker stopped because of the problem above.' }
}

New-Item -ItemType Directory -Force $Data | Out-Null
Set-Surroundings
Install-Packages
Install-Ffmpeg
$welcome = @('welcome')
if ($SignIn) { $welcome += '--again' }
if ($Yes) { $welcome += '--skip' }
Invoke-MusicMaker @welcome
$ready = "$Data\models.txt"
if ($SignIn -or -not (Test-Path $ready)) {
    Write-Host 'Downloading the models, up to 7 GB.'
    Invoke-MusicMaker models
    Set-Content $ready 'downloaded'
}
if ($SetupOnly) { exit 0 }
Write-Host ''
Write-Host 'Keep this window open while you use Music Maker.'
Invoke-MusicMaker studio
