@echo off
echo Instalando dependencias...
py -m pip install -r requirements.txt
echo Compilando CoverVault.exe...
py -m PyInstaller --onefile --noconsole --icon=icon.ico --name "CoverVault" covervault.py
echo Listo! El ejecutable quedo en dist\CoverVault.exe
pause
