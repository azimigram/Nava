@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "NAVA_MODE=install"
if /i "%~1"=="uninstall" set "NAVA_MODE=uninstall"
echo Nava - %NAVA_MODE% for Windows x64
rem A portable interpreter lets us install without changing Python or PATH.
powershell.exe -NoProfile -Command ^
  "$ErrorActionPreference='Stop'; $env:PSModulePath=(Join-Path $PSHOME 'Modules')+';'+$env:PSModulePath;" ^
  "if(-not [Environment]::Is64BitOperatingSystem){throw 'Requires 64-bit Windows'};" ^
  "$sha='52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964';" ^
  "$url='https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip';" ^
  "$app=Join-Path $env:LOCALAPPDATA 'NavaPython';" ^
  "$temp=[IO.Path]::GetFullPath([IO.Path]::GetTempPath());" ^
  "$stage=Join-Path $temp ('Nava-'+[guid]::NewGuid().ToString('N'));" ^
  "$null=New-Item -ItemType Directory -Path $stage;" ^
  "try {" ^
  "  $zip=Join-Path $app 'python.zip';" ^
  "  if(!(Test-Path -LiteralPath $zip) -or (Get-FileHash -LiteralPath $zip).Hash -ne $sha){" ^
  "    if($env:NAVA_MODE -eq 'uninstall' -and !(Test-Path -LiteralPath $app)){Write-Host 'Nothing installed.'; exit 0};" ^
  "    $zip=Join-Path $stage 'python.zip';" ^
  "    & $env:SystemRoot\System32\curl.exe -fL --retry 2 --connect-timeout 25 --max-time 600 -o $zip $url;" ^
  "    if($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $zip).Hash -ne $sha){throw 'Python download or verification failed.'}" ^
  "  };" ^
  "  Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $stage 'runtime');" ^
  "  & (Join-Path $stage 'runtime\python.exe') -I -B 'host\setup.py' $env:NAVA_MODE $zip;" ^
  "  if($LASTEXITCODE -ne 0){throw 'Nava setup failed.'}" ^
  "} finally {if([IO.Path]::GetFullPath($stage).StartsWith($temp,[StringComparison]::OrdinalIgnoreCase) -and (Split-Path -Leaf $stage) -match '^Nava-[a-f0-9]{32}$'){Remove-Item -LiteralPath $stage -Force -Recurse}}"
if errorlevel 1 (
  echo Check the error above and docs\INSTALL.md.
  pause
  exit /b 1
)
if "%NAVA_MODE%"=="install" start "" "%LOCALAPPDATA%\NavaPython\Guide.html"
pause
