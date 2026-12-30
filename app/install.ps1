# Installs the local voices in the "runtime" folder, next to this script's folder. Nothing is written elsewhere.
param([ValidateSet('ask', 'all', 'ready')][string]$Models = 'ask', [switch]$Yes, [switch]$Offline)
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
$Root = Split-Path -Parent $PSScriptRoot; $Runtime = Join-Path $Root 'runtime'
$UvVersion = '0.11.14'; $UvHash = '52ba5d19409aaa688a8a1a6ec8dfb6a4817230d20186e75f4006105c3e39a846'; $PythonVersion = '3.12.12'

function Stop-Install([string]$Text) { Write-Host "`nPROBLEM: $Text" -ForegroundColor Red; exit 1 }
function Write-Step([string]$Text) { Write-Host "`n== $Text" -ForegroundColor Yellow }
# The messages of a program go straight to the window: only its exit code matters.
function Invoke-Step([string]$Problem, [string]$Program, [string[]]$Arguments) {
    for ($Try = 1; $Try -le 3; $Try++) {
        $ErrorActionPreference = 'Continue'; & $Program @Arguments | Out-Host; $Code = $LASTEXITCODE; $ErrorActionPreference = 'Stop'
        if ($Code -eq 0) { return }
        if ($Try -lt 3) { Write-Host "That did not work. Trying again in 5 seconds ($Try/3)..."; Start-Sleep 5 }
    }
    Stop-Install "$Problem What is already downloaded is kept: run Install.bat again to continue."
}

Write-Host 'OGS Local Voices - installation'
if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { Stop-Install 'A 64-bit Windows computer with an Intel or AMD processor is needed.' }
if ($Root.Length -gt 90) { Stop-Install "The path of this folder is too long for Windows. Move it to a shorter place, such as C:\LocalVoices." }

$Smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
$Card = if ($Smi) { & $Smi.Source --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1 }
if (-not $Card) { Stop-Install 'No NVIDIA graphics card was found. The voices need one, with 8 GB of memory. If you have one, update its driver.' }
$CardName, $CardMemory = $Card -split ',\s*'
Write-Host "Graphics card: $CardName, $([math]::Round([int]$CardMemory / 1024)) GB"
if ([int]$CardMemory -lt 7500) { Write-Host 'This card has less than 8 GB: the voices may not work, or be very slow.' -ForegroundColor Red }

if ($Models -eq 'ask') {
    Write-Host "`nWhat do you want to install?"
    Write-Host '  1  Everything: invent voices, copy voices, and 9 ready-made voices (16 GB to download, 20 GB on the disk)'
    Write-Host '  2  Only the 9 ready-made voices (8 GB to download, 12 GB on the disk)'
    $Models = if ((Read-Host 'Type 1 or 2, then Enter') -eq '2') { 'ready' } else { 'all' }
}
$Names = if ($Models -eq 'all') { @('CustomVoice', 'VoiceDesign', 'Base') } else { @('CustomVoice') }
$Missing = @($Names | Where-Object { -not (Test-Path -LiteralPath "$Runtime\models\$_\.checked") })
$Needed = 4.3 * $Missing.Count + $(if (Test-Path -LiteralPath "$Runtime\packages\.installed") { 1 } else { 13 })
$Free = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Root))).AvailableFreeSpace / 1GB
if ($Free -lt $Needed) { Stop-Install ("This disk has {0:N0} GB free, and the installation needs {1:N0} GB for a moment." -f $Free, $Needed) }

if (-not $Yes) {
    Write-Host "`nEverything goes in $Runtime"
    Write-Host 'It is downloaded from the official sites: github.com and releases.astral.sh (uv, Python), download.pytorch.org, pypi.org and huggingface.co (Qwen3-TTS).'
    Write-Host 'Their licenses are listed in THIRD_PARTY.md.'
    if ((Read-Host 'Continue? (Y/N)') -notmatch '^\s*[yYoO]') { Write-Host 'Nothing was installed.'; exit 0 }
}

# Only this folder is used, whatever is already installed on this computer.
foreach ($Name in 'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV', 'CONDA_PREFIX') { Remove-Item "Env:$Name" -ErrorAction SilentlyContinue }
$env:UV_CACHE_DIR = "$Runtime\cache\uv"; $env:UV_PYTHON_INSTALL_DIR = "$Runtime\python"; $env:UV_NO_CONFIG = '1'; $env:UV_PYTHON_PREFERENCE = 'only-managed'
$env:HF_HOME = "$Runtime\cache\hf"; $env:HF_HUB_DISABLE_TELEMETRY = '1'; $env:HF_HUB_DISABLE_XET = '1'; $env:PYTHONUTF8 = '1'; $env:PYTHONNOUSERSITE = '1'
$Extra = if ($Offline) { @('--offline') } else { @() }
New-Item -ItemType Directory -Force "$Runtime\cache", "$Runtime\models" | Out-Null

Write-Step '1/4 Python'
$Uv = "$Runtime\uv\uv.exe"
if (-not (Test-Path -LiteralPath $Uv)) {
    $Zip = "$Runtime\cache\uv.zip"
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    try { Invoke-WebRequest -UseBasicParsing "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip" -OutFile $Zip }
    catch { Stop-Install "github.com could not be reached: $($_.Exception.Message)" }
    if ((Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash -ne $UvHash) { Remove-Item -LiteralPath $Zip; Stop-Install 'The downloaded file (uv) is damaged. Run Install.bat again.' }
    Expand-Archive -LiteralPath $Zip -DestinationPath "$Runtime\uv" -Force
}
Invoke-Step 'Python could not be installed.' $Uv (@('python', 'install', $PythonVersion, '--no-bin', '--no-registry') + $Extra)
$Python = Get-ChildItem -LiteralPath "$Runtime\python" -Directory | Where-Object { $_.Name -like "cpython-$PythonVersion-*" } | ForEach-Object { "$($_.FullName)\python.exe" } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $Python) { Stop-Install 'Python was not found after its installation. Delete the "runtime" folder, then run Install.bat again.' }

Write-Step '2/4 PyTorch and the other components (3.6 GB)'
$Packages = "$Runtime\packages"; $Done = "$Packages\.installed"; $Wanted = ('requirements-torch.txt', 'requirements.txt' | ForEach-Object { (Get-FileHash -LiteralPath "$PSScriptRoot\$_").Hash }) -join '-'
if ((Test-Path -LiteralPath $Done) -and (Get-Content -LiteralPath $Done) -eq $Wanted) { Write-Host 'Already installed' }
else {
    $Common = @('pip', 'install', '--python', $Python, '--target', $Packages, '--no-deps', '--require-hashes', '--only-binary', ':all:') + $Extra
    Invoke-Step 'PyTorch could not be installed.' $Uv ($Common + @('-r', "$PSScriptRoot\requirements-torch.txt", '--index-url', 'https://download.pytorch.org/whl/cu128'))
    Invoke-Step 'The components could not be installed.' $Uv ($Common + @('--no-binary', 'sox', '--build-constraints', "$PSScriptRoot\requirements-build.txt", '-r', "$PSScriptRoot\requirements.txt"))
    Set-Content -LiteralPath $Done $Wanted -Encoding ASCII
}

Write-Step "3/4 Voices ($($Names -join ', '))"
$env:PYTHONPATH = $Packages; $env:NUMBA_CACHE_DIR = "$Runtime\cache\numba"
Invoke-Step 'The voices could not be downloaded.' $Python (@('-u', "$PSScriptRoot\download.py", "$Runtime\models") + $Names)

Write-Step '4/4 First words'
$ErrorActionPreference = 'Continue'; & $Python -u "$PSScriptRoot\server.py" --check | Out-Host; $Code = $LASTEXITCODE; $ErrorActionPreference = 'Stop'
if ($Code) { Stop-Install 'The installation is complete, but the voices do not work yet. See the message above.' }
# The downloaded archives are not needed any more.
foreach ($Name in 'uv', 'uv.zip') { if (Test-Path -LiteralPath "$Runtime\cache\$Name") { Remove-Item -LiteralPath "$Runtime\cache\$Name" -Recurse -Force -ErrorAction SilentlyContinue } }
Write-Host "`nEverything is ready. Double-click Start.bat to use the voices." -ForegroundColor Green
