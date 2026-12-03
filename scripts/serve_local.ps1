param([ValidateRange(1024,65535)][int]$Port=8020)
$ErrorActionPreference='Stop'
$scRepo=Split-Path -Parent $PSScriptRoot
$scPython=Join-Path $env:LOCALAPPDATA 'Programs/Python/Python311/python.exe'
if(-not(Test-Path -LiteralPath $scPython)){$scPython=(Get-Command python -ErrorAction Stop).Source}
if(-not(Test-Path -LiteralPath (Join-Path $scRepo 'runtime/kotra.sqlite'))){throw 'Existing runtime/kotra.sqlite is required. This launcher does not initialize or replace data.'}
$scPreviousPath=$env:PYTHONPATH
try{
 $scLibraries=Join-Path $scRepo 'runtime/export_packages'
 $scPaths=@($scRepo)
 if(Test-Path -LiteralPath $scLibraries){$scPaths+=$scLibraries}
 if($scPreviousPath){$scPaths+=$scPreviousPath}
 $env:PYTHONPATH=$scPaths -join [IO.Path]::PathSeparator
 Push-Location -LiteralPath $scRepo
 try{& $scPython -u -B -c 'import sys;from api.server import serve;serve(int(sys.argv[1]))' $Port; $scExit=$LASTEXITCODE}finally{Pop-Location}
 if($scExit -ne 0){throw "Local server exited with code $scExit"}
}finally{$env:PYTHONPATH=$scPreviousPath}
