$ErrorActionPreference = "Stop"
$RepoUrl = if ($env:ULTRON_REPO_URL) { $env:ULTRON_REPO_URL } else { "https://github.com/avikamdeol/ultron.git" }
$InstallDir = Join-Path $env:USERPROFILE ".ultron"
$BinDir = Join-Path $InstallDir "bin"

Write-Host "`n  U.L.T.R.O.N. — Windows Installer`n" -ForegroundColor Red

$PyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PyCmd) { $PyCmd = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $PyCmd) { Write-Host "  [!] Install Python 3.10+ first." -ForegroundColor Red; exit 1 }

if (Test-Path (Join-Path $InstallDir ".git")) {
    git -C $InstallDir pull --ff-only
} elseif (-not (Test-Path (Join-Path $InstallDir "main.py"))) {
    if (Get-Command git -ErrorAction SilentlyContinue) {
        git clone --depth 1 $RepoUrl $InstallDir
    } else {
        $Zip = Join-Path $env:TEMP "ultron.zip"
        Invoke-WebRequest -Uri ($RepoUrl -replace '\.git$', '/archive/refs/heads/main.zip') -OutFile $Zip
        Expand-Archive -Path $Zip -DestinationPath $env:TEMP -Force
        Move-Item (Get-ChildItem $env:TEMP -Directory -Filter "ultron-*" | Select-Object -First 1).FullName $InstallDir -Force
        Remove-Item $Zip -Force -ErrorAction SilentlyContinue
    }
}

$VenvPy = Join-Path $InstallDir "venv\Scripts\python.exe"
$VenvPip = Join-Path $InstallDir "venv\Scripts\pip.exe"
if (-not (Test-Path $VenvPy)) { & $PyCmd.Source -m venv (Join-Path $InstallDir "venv") }
& $VenvPip install --quiet --upgrade pip
& $VenvPip install --quiet -r (Join-Path $InstallDir "requirements.txt")

New-Item -ItemType Directory -Force -Path $BinDir, (Join-Path $InstallDir "voice_cache"), (Join-Path $InstallDir "generated"), (Join-Path $InstallDir "screenshots") | Out-Null
Set-Content -Path (Join-Path $BinDir "ultron.bat") -Value "@echo off`r`n`"$VenvPy`" `"$InstallDir\main.py`" %*`r`n" -Encoding ASCII

$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($UserPath -notlike "*$BinDir*") { [Environment]::SetEnvironmentVariable("Path", "$UserPath;$BinDir", "User") }

$EnvFile = Join-Path $InstallDir ".env"
if (-not (Test-Path $EnvFile)) { "GROQ_API_KEY=`r`nELEVENLABS_API_KEY=" | Set-Content -Path $EnvFile -Encoding UTF8 }

Write-Host "`n  U.L.T.R.O.N. installed! Open a new terminal and run: ultron`n" -ForegroundColor Green
