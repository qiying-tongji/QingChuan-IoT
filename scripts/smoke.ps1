param([string]$folder='dist/QingChuan',[string]$mode='single',[string]$ip='127.0.0.1')
$ErrorActionPreference='Stop'
$dir=New-Item -ItemType Directory -Path ("qa-"+$mode+"-"+(Get-Date -Format 'HHmmssfff'))
$env:QC_UI_SELFTEST=$dir.FullName
$env:QC_MODE=$mode
$env:QC_HOST=$ip
$env:QC_DB=Join-Path $dir.FullName 'test.sqlite3'
Copy-Item "$folder/weather.sqlite3" $env:QC_DB
$exe=(Resolve-Path "$folder/QingChuan.exe").Path
$env:PATH="$env:WINDIR\system32;$env:WINDIR"
$p=Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru -WindowStyle Hidden
$p.WaitForExit(95000)
Get-Content "$dir/*.txt" -Encoding utf8
Get-ChildItem $dir -Name
