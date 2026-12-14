# One-time setup on a new PC. Needs Python 3.10+, Node.js (any recent version, for npm) and ffmpeg on PATH.
# Run from the folder that holds LyricVideoMaker.exe:   powershell -ExecutionPolicy Bypass -File setup.ps1
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
foreach ($tool in 'python', 'npm', 'ffmpeg') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { Write-Host "Missing: $tool. Install it, then run this again."; exit 1 }
}
# Python packages: transcription, vocal isolation, link download, the window
python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
python -m pip install faster-whisper demucs soundfile yt-dlp customtkinter tkinterdnd2 pillow
# A project-local Node new enough for HyperFrames, and the HyperFrames skills (the renderer)
npm install --prefix .tools node@22
$sysModules = Join-Path (Split-Path -Parent (Get-Command npm).Source) 'node_modules'
$link = Join-Path $root '.tools\node_modules\node\bin\node_modules'
if (-not (Test-Path $link)) { New-Item -ItemType Junction -Path $link -Target $sysModules | Out-Null }
npx -y skills add heygen-com/hyperframes -a claude-code -y
Write-Host "Done. Start LyricVideoMaker.exe (or: python app\LyricVideoMaker.py)."
