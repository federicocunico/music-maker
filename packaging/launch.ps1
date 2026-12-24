# Starts Music Maker. The first time, it downloads what may not be packed with it:
# Python and the packages (with uv, from the lock file), ffmpeg and the models.
# Everything goes into this folder; nothing is added to PATH.
param(
    [switch]$MainModel,  # ask again about the main model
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

$MinDriver = 527
$MinCapability = 7.5  # of the card: the installed PyTorch has no code for older ones
$NeededGB = 20
$Studio = 'http://127.0.0.1:4310'
$FfmpegUrl = 'https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-essentials_build.zip'
$FfmpegSha256 = 'e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673'

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Yellow
    # Whoever starts it again leaves this window open, waiting for Enter: the new one must not wait for it.
    if ($Open) { try { $Open.ReleaseMutex(); $Open.Dispose() } catch { } }
    if (-not $Yes) { Read-Host 'Press Enter to close this window' | Out-Null }
    exit 1
}

trap { Stop-WithMessage "$_" }  # otherwise the window would close before anyone can read it

function Test-Alone {
    # Two windows would download the same files. The installer looks for the same name (AppMutex).
    $script:Open = New-Object System.Threading.Mutex($false, 'Music-Maker-Open')
    $alone = try { $Open.WaitOne(0) } catch { $true }  # the window that had it was closed
    if ($alone) { return }
    if ($MainModel) { Stop-WithMessage 'Music Maker is open in another window. Close that one first, then choose again.' }
    $page = New-Object System.Net.Sockets.TcpClient
    try { $page.Connect('127.0.0.1', 4310) } catch {
        Stop-WithMessage 'Music Maker is already starting in another window. The studio opens when that one is ready.'
    }
    Start-Process $Studio
    exit 0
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
    # Not "| Select-Object -First 1": that stops the tool early, which then seems to have failed.
    $line = @(& $tool --query-gpu=name,driver_version --format=csv,noheader 2>$null)[0]
    if ($LASTEXITCODE -ne 0 -or -not $line) { return 'The NVIDIA driver does not answer.' }
    $name, $driver = $line -split ',\s*'
    if ([int]($driver -split '\.')[0] -lt $MinDriver) {
        return "The driver $driver of your $name is too old. Install version $MinDriver or newer from https://www.nvidia.com/drivers."
    }
    if (Test-OldCard) { return "Your $name is too old for this program: it needs a GeForce GTX 16, RTX 20 or newer." }
    Write-Host "Graphics card: $name"
}

function Test-OldCard {
    $tool = Join-Path $System 'nvidia-smi.exe'
    if (-not (Test-Path $tool)) { return $false }
    $ErrorActionPreference = 'Continue'
    # One line for each card. A driver that does not know the question answers in words.
    $known = @(& $tool --query-gpu=compute_cap --format=csv,noheader 2>$null) -match '^\d+\.\d+$'
    return $known.Count -gt 0 -and -not ($known | Where-Object { [double]$_ -ge $MinCapability })
}

function Get-MissingGB {
    if (Test-Path "$Data\packages.txt") { return 5 }  # an update: at most a new PyTorch
    # What an earlier start downloaded counts. "packages" does not: its files are those of "cache".
    $there = Get-ChildItem $Data -Directory | Where-Object { $_.Name -ne 'packages' } |
        Get-ChildItem -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum
    return [Math]::Max(5, $NeededGB - $there.Sum / 1GB)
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
    $needed = Get-MissingGB
    if ($free -lt $needed) {
        Stop-WithMessage ('{0:N0} GB are free on this drive, and about {1:N0} GB are needed. Free some space and start again.' -f [Math]::Floor($free), [Math]::Ceiling($needed))
    }
}

function Install-Packages {
    $lock = (Get-FileHash "$App\uv.lock" -Algorithm SHA256).Hash
    $done = "$Data\packages.txt"
    if ((Test-Path $done) -and (Get-Content $done) -eq $lock) { return }
    Test-Computer
    Write-Host ''
    Write-Host 'Downloading Python and the packages, about 4 GB. A question about the main model follows.'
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

Test-Alone
New-Item -ItemType Directory -Force $Data | Out-Null
Set-Surroundings
# Without a card that works here, the processor: PyTorch may still find an old one, or a part of a driver,
# and then every song would fail.
if (-not (Test-Path "$System\nvidia-smi.exe") -or (Test-OldCard)) { $env:CUDA_VISIBLE_DEVICES = '-1' }
# What a closed window left half downloaded and cannot be continued.
Remove-Item "$Data\cache\.tmp*", "$Data\models\*.partial" -Recurse -Force -ErrorAction SilentlyContinue
Install-Packages
Install-Ffmpeg
$welcome = @('welcome')
if ($MainModel) { $welcome += '--again' }
if ($Yes) { $welcome += '--skip' }
Invoke-MusicMaker @welcome
$ready = "$Data\models.txt"
if ($MainModel) { Remove-Item $ready -ErrorAction SilentlyContinue }
if (-not (Test-Path $ready)) {
    Write-Host 'Downloading the other models, about 2 GB.'
    Invoke-MusicMaker models
    Set-Content $ready 'downloaded'
}
if ($SetupOnly) { exit 0 }
Write-Host ''
Write-Host 'Keep this window open while you use Music Maker.'
Invoke-MusicMaker studio
