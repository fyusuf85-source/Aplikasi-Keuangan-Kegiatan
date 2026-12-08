@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo  PEMASANGAN APLIKASI KEUANGAN KEGIATAN
echo ============================================
echo.
echo [1/5] Membuat lingkungan Python...
python -m venv venv
if errorlevel 1 goto gagal
call venv\Scripts\activate
echo.
echo [2/5] Memasang Django (butuh internet)...
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto gagal
echo.
echo [3/5] Menyiapkan database...
python manage.py makemigrations core
if errorlevel 1 goto gagal
python manage.py migrate
if errorlevel 1 goto gagal
echo.
echo [4/5] Mengisi data awal...
python manage.py siapkan_data
if errorlevel 1 goto gagal
echo.
echo [5/5] Membuat akun Administrator.
echo Ketik nama pengguna, email (boleh kosong, tekan Enter), lalu kata sandi.
echo Saat mengetik kata sandi, layar tidak menampilkan apa-apa. Itu normal.
python manage.py createsuperuser
echo.
echo SELESAI. Sekarang jalankan "jalankan.bat" dengan klik dua kali.
pause
exit /b 0
:gagal
echo.
echo ADA KESALAHAN. Foto atau salin tulisan di atas dan kirim ke saya.
pause
exit /b 1
