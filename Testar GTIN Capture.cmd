@echo off
rem Abre o GTIN Capture Pro v10 a partir do codigo-fonte (versao de teste)
cd /d "%~dp0"
start "" "%USERPROFILE%\.venvs\gtin10\Scripts\pythonw.exe" -m gtin_capture.main
