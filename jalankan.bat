@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate
pip install -r requirements.txt --quiet
python manage.py makemigrations core
python manage.py migrate
python manage.py siapkan_data
python manage.py kirim_pengingat
echo.
echo ============================================
echo  Aplikasi berjalan. Buka browser (Chrome/Edge)
echo  lalu ketik alamat:  http://127.0.0.1:8000
echo  Untuk menghentikan: tekan Ctrl+C atau tutup jendela ini.
echo ============================================
echo.
python manage.py runserver
pause
