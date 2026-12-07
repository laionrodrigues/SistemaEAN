# Build do GTIN Capture Pro v10: testes -> PyInstaller (onedir) -> instalador (se Inno Setup existir) -> assinatura (se houver certificado)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $env:USERPROFILE ".venvs\gtin10-build"   # caminho curto: evita o limite de 260 caracteres
Set-Location $root

if (-not (Test-Path $venv)) { py -3.12 -m venv $venv }
$py = Join-Path $venv "Scripts\python.exe"
& $py -m pip install -q --upgrade pip
& $py -m pip install -q -r requirements.txt -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip falhou" }

& $py -m pytest -q -m "not slow"
if ($LASTEXITCODE -ne 0) { throw "testes falharam" }

& $py -m PyInstaller build\gtin_capture.spec --distpath dist --workpath build\out --noconfirm
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

$exe = "dist\GTINCapturePro\GTINCapturePro.exe"
if ($env:SIGN_CERT) {
    signtool sign /f $env:SIGN_CERT /p $env:SIGN_PASS /tr http://timestamp.digicert.com /td sha256 /fd sha256 $exe
}

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc build\installer.iss
    if ($env:SIGN_CERT) {
        signtool sign /f $env:SIGN_CERT /p $env:SIGN_PASS /tr http://timestamp.digicert.com /td sha256 /fd sha256 "dist\GTINCapturePro-10.0-setup.exe"
    }
} else {
    Write-Warning "Inno Setup 6 não encontrado: instalador não gerado. A pasta dist\GTINCapturePro já funciona sozinha."
}
$size = (Get-ChildItem dist\GTINCapturePro -Recurse | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Tamanho da pasta: {0:N0} MB" -f $size)
