$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
$py='.venv/Scripts/python.exe'
if (!(Test-Path $py)) { throw 'Create .venv and install requirements.txt first.' }
if (Test-Path 'dist/QingChuan') { throw 'Move the existing dist/QingChuan directory before rebuilding.' }
& $py -m PyInstaller --onedir --noconsole --name QingChuan --icon src/QingChuan.ico --add-data 'src/QingChuan.ico;.' --add-data 'assets;art' --collect-all amqtt --hidden-import sklearn.utils._cython_blas --hidden-import sklearn.ensemble._forest --exclude-module tkinter src/main.py
if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
Copy-Item 'docs/使用与四机验收.txt' 'dist/QingChuan'
Copy-Item data 'dist/QingChuan' -Recurse
Copy-Item data-seed.sqlite3 'dist/QingChuan/weather.sqlite3'
& $py scripts/package.py
if ($LASTEXITCODE -ne 0) {throw 'Packaging failed'}
