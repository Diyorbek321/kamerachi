@echo off
rem Kamerachi boshqaruv menyusi. Ikki marta bosing.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  echo Administrator ruxsati so'ralmoqda - "Ha" ni bosing...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "ROOT=%~dp0"
set "PY=%ROOT%.venv\Scripts\python.exe"
set "PYTHONUTF8=1"
title Kamerachi

:menu
cls
echo.
echo   ===================================================
echo     KAMERACHI - sinf kameralari tahlili
echo   ===================================================
echo.
echo     1  O'rnatish / yangilash / ishga tushirish
echo     2  Sozlamalarni ochish  (config.yaml, .env, jadval)
echo     3  Kameralarni topish
echo     4  Kamerani tekshirish va zona chizish
echo     5  O'qituvchi qo'shish (yuzini ro'yxatdan o'tkazish)
echo     6  O'qituvchilar ro'yxati / o'chirish
echo     7  Qayta ishga tushirish (sozlama o'zgargandan keyin)
echo     8  Holat va oxirgi xabarlar (log)
echo     9  Dashboard'ni ochish
echo    10  Jonli monitor (video)
echo    11  Bugungi hisobot va haftalik reyting
echo    12  BOSHQARUV PANELI (kamera, zona, o'qituvchi, jadval - brauzerda)
echo    13  DEMO - mijozga ko'rsatish (kamerasiz, tayyor ma'lumot)
echo     0  Chiqish
echo.
set "CH="
set /p CH=  Raqamni tanlang: 
if "%CH%"=="1" goto install
if "%CH%"=="2" goto settings
if "%CH%"=="3" goto scan
if "%CH%"=="4" goto check
if "%CH%"=="5" goto enroll
if "%CH%"=="6" goto teachers
if "%CH%"=="7" goto restart
if "%CH%"=="8" goto status
if "%CH%"=="9" goto dashboard
if "%CH%"=="10" goto live
if "%CH%"=="11" goto report
if "%CH%"=="12" goto panel
if "%CH%"=="13" goto demo
if "%CH%"=="0" exit /b
goto menu

:install
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%windows\install.ps1"
pause
goto menu

:settings
if not exist "%ROOT%config.yaml" goto need_install
start "" notepad "%ROOT%config.yaml"
start "" notepad "%ROOT%.env"
start "" notepad "%ROOT%schedule.csv"
echo.
echo   Uchta fayl Notepad'da ochildi. O'zgartirib, saqlang (Ctrl+S).
echo   Keyin 7 - qayta ishga tushirish.
echo.
pause
goto menu

:scan
if not exist "%PY%" goto need_install
echo.
echo   Monoblok kameralar tarmog'iga qanday ulangan?
echo     1 - Kabel (Ethernet)
echo     2 - Wi-Fi
set "NET="
set /p NET=  Tanlang: 
set "SNAP="
if "%NET%"=="2" set "SNAP=--snapshot"
echo.
echo   Kameralar qayerdan olinadi?
echo     1 - Kameralarning o'zidan (IP oralig'i bo'yicha qidirish)
echo     2 - NVR orqali (kanallar bo'yicha)
set "SRC="
set /p SRC=  Tanlang: 
set "CAMUSER="
set /p CAMUSER=  Kamera login (masalan admin yoki kamerachi): 
if "%CAMUSER%"=="" set "CAMUSER=admin"
if "%SRC%"=="2" goto scan_nvr
echo.
echo   Shu kompyuterning IP manzili:
ipconfig | findstr /i "IPv4"
echo   Kameralar odatda shu oraliqda bo'ladi (birinchi uch raqam bir xil).
set "FROM="
set "TO="
set /p FROM=  Boshlang'ich IP (masalan 192.168.1.2): 
set /p TO=  Oxirgi IP (masalan 192.168.1.254): 
call :k scan-cameras --from %FROM% --to %TO% --user %CAMUSER% %SNAP%
goto scan_done
:scan_nvr
set "HOST="
set /p HOST=  NVR IP manzili (masalan 192.168.1.64): 
call :k scan-nvr --host %HOST% --user %CAMUSER% %SNAP%
:scan_done
if not exist "%ROOT%data\scan\rooms.yaml" goto scan_end
start "" "%ROOT%data\scan"
start "" notepad "%ROOT%data\scan\rooms.yaml"
echo.
echo   Suratlar papkasi va rooms.yaml ochildi.
echo   1) Har suratga qarab rooms.yaml da xona id va nomini yozing.
echo   2) Butun matnni config.yaml dagi "rooms:" bo'limi o'rniga qo'ying (2-band).
:scan_end
pause
goto menu

:check
if not exist "%PY%" goto need_install
set "ROOM="
set /p ROOM=  Xona id (config.yaml dagi, masalan f2-201): 
call :k check-camera --room %ROOM%
if exist "%ROOT%data\snapshots\%ROOM%.jpg" start "" "%ROOT%data\snapshots\%ROOM%.jpg"
echo.
echo   Suratdagi sariq chiziq - hozirgi zona. To'r 0.1 qadamli.
echo   Doska oldidagi joyni to'r bo'yicha o'qib, config.yaml dagi teacher_zone ga yozing.
pause
goto menu

:enroll
if not exist "%PY%" goto need_install
set "NAME="
set /p NAME=  O'qituvchi ismi - jadvaldagi bilan AYNAN bir xil: 
echo   Qaysi kamera bilan?
echo     1 - Shu monoblokning o'z kamerasi (o'qituvchi monoblok oldiga keladi)
echo     2 - Xona kamerasi (o'qituvchi doska oldida turadi)
set "SRCCAM="
set /p SRCCAM=  Tanlang: 
if "%SRCCAM%"=="2" goto enroll_room
echo   Kameraga qarang, boshingizni sekin chapga-o'ngga buring (~15 soniya)...
call :k enroll --name "%NAME%" --camera 0
goto enroll_done
:enroll_room
set "ROOM="
set /p ROOM=  Xona id: 
echo   O'qituvchi doska oldida kameraga qarab tursin (~20 soniya)...
call :k enroll --name "%NAME%" --room %ROOM%
:enroll_done
pause
goto menu

:teachers
if not exist "%PY%" goto need_install
call :k teachers
echo.
set "DEL="
set /p DEL=  O'chirish uchun ism yozing (yoki Enter - orqaga): 
if not "%DEL%"=="" call :k teachers --delete "%DEL%"
pause
goto menu

:restart
if not exist "%PY%" goto need_install
call :k check-schedule
if errorlevel 1 (
  echo.
  echo   Sozlamalarda xato bor - yuqoridagi xabarni o'qing va tuzating. Qayta ishga tushirilmadi.
  pause
  goto menu
)
schtasks /Query /TN Kamerachi >nul 2>&1
if errorlevel 1 (
  echo   Avtomatik ishga tushish hali sozlanmagan - 1-bandni bajaring.
  pause
  goto menu
)
schtasks /End /TN Kamerachi >nul 2>&1
timeout /t 3 /nobreak >nul
schtasks /Run /TN Kamerachi
echo   Qayta ishga tushirildi. 8 - holatni tekshirish.
pause
goto menu

:status
powershell -NoProfile -Command "$t = Get-ScheduledTask -TaskName Kamerachi -ErrorAction SilentlyContinue; if ($t) { 'Holat: ' + $t.State } else { 'Vazifa yo''q - 1-bandni bajaring' }; $log = Join-Path '%ROOT%' 'data\kamerachi.log'; if (Test-Path $log) { ''; 'Oxirgi xabarlar:'; Get-Content $log -Tail 40 -Encoding UTF8 }"
pause
goto menu

:panel
if not exist "%PY%" goto need_install
schtasks /Query /TN KamerachiPanel >nul 2>&1
if errorlevel 1 (
  start "Kamerachi panel" "%PY%" -m kamerachi.cli --config "%ROOT%config.yaml" panel
  timeout /t 4 >nul
) else (
  schtasks /Run /TN KamerachiPanel >nul 2>&1
  timeout /t 2 >nul
)
start "" "http://localhost:8070/"
echo   Brauzerda boshqaruv paneli ochildi: http://localhost:8070
pause
goto menu

:demo
if not exist "%PY%" goto need_install
echo.
echo   Qaysi soha ko'rsatiladi?
echo     1 - Restoran / kafe     2 - Do'kon / market     3 - Apteka
echo     4 - Avtoservis          5 - Klinika             6 - Sklad
set "SEC="
set /p SEC=  Tanlang (Enter - restoran): 
set "SECTOR=restaurant"
if "%SEC%"=="2" set "SECTOR=shop"
if "%SEC%"=="3" set "SECTOR=pharmacy"
if "%SEC%"=="4" set "SECTOR=autoservice"
if "%SEC%"=="5" set "SECTOR=clinic"
if "%SEC%"=="6" set "SECTOR=warehouse"
start "Kamerachi demo" "%PY%" -m kamerachi.cli --config "%ROOT%config.yaml" demo --sector %SECTOR% --reset
echo.
echo   Brauzerda demo ochiladi: http://localhost:8071  (parol: demo1234)
echo   Haqiqiy sozlamalar va ma'lumotlarga tegmaydi. Yopish - "Kamerachi demo" oynasini yoping.
pause
goto menu

:dashboard
call :port
start "" "http://localhost:%PORT%/dashboard"
echo   Brauzer ochildi. Parol - .env dagi DASHBOARD_TOKEN (2-band).
pause
goto menu

:live
start "" "http://localhost:8090/"
goto menu

:report
if not exist "%PY%" goto need_install
call :k report
echo.
call :k rating --days 7
pause
goto menu

:need_install
echo.
echo   Avval 1 - o'rnatishni bajaring.
pause
goto menu

rem ---- yordamchi: kamerachi buyrug'ini ishga tushirish ----
:k
"%PY%" -m kamerachi.cli --config "%ROOT%config.yaml" %*
exit /b %errorlevel%

:port
set "PORT=8080"
rem Tashqi qo'shtirnoq - cmd ichki qo'shtirnoqlarni olib tashlamasligi uchun.
for /f "usebackq delims=" %%p in (`""%PY%" -m kamerachi.cli --config "%ROOT%config.yaml" print-port 2^>nul"`) do set "PORT=%%p"
exit /b 0
