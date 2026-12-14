# Runs the HyperFrames CLI with the project-local Node 22.24 (system Node is too old).
# Usage (from the lyric-video folder or anywhere):  ..\hf.ps1 <command> [args]
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PATH = "$root\.tools\node_modules\node\bin;" + $env:PATH
$env:DO_NOT_TRACK = '1'
& node "$root\.claude\skills\hyperframes\scripts\plugin-cli.mjs" @args
exit $LASTEXITCODE
