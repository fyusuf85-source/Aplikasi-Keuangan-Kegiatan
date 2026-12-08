@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate
pip install -r requirements.txt --quiet
python manage.py makemigrations core
python manage.py check
python manage.py test core -v 2
echo.
echo Jika di bagian akhir tertulis OK, semua pengujian lulus.
pause
