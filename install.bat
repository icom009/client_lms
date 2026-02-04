@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

echo.
echo  ╔══════════════════════════════════════════════════════════╗
echo  ║                                                          ║
echo  ║     강의장 녹화 자동 업로드 클라이언트 설치 마법사       ║
echo  ║                                                          ║
echo  ╚══════════════════════════════════════════════════════════╝
echo.

set "INSTALL_DIR=%~dp0"

:: 관리자 권한 확인
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [오류] 관리자 권한으로 실행해주세요.
    echo.
    echo        이 파일을 우클릭 후 "관리자 권한으로 실행" 선택
    echo.
    pause
    exit /b 1
)

echo 이 설치 프로그램은 다음을 수행합니다:
echo.
echo   [1] Miniconda (Python 환경) 설치
echo   [2] 필요한 Python 패키지 설치
echo   [3] rclone (파일 전송 도구) 설치
echo   [4] 서버 연결 및 API 키 발급
echo   [5] rclone WebDAV 설정
echo   [6] Windows 작업 스케줄러 등록
echo.
echo ──────────────────────────────────────────────────────────────
set /p "CONTINUE=설치를 시작하시겠습니까? (y/n): "
if /i not "%CONTINUE%"=="y" (
    echo 설치가 취소되었습니다.
    pause
    exit /b 0
)

:: ═══════════════════════════════════════════════════════════════
:: 단계 1-3: 기본 설치 (setup.bat 호출)
:: ═══════════════════════════════════════════════════════════════
echo.
echo ══════════════════════════════════════════════════════════════
echo  [단계 1-3] 기본 환경 설치
echo ══════════════════════════════════════════════════════════════

call "%INSTALL_DIR%setup.bat" /auto
if %errorLevel% neq 0 (
    echo [오류] 기본 설치 실패
    pause
    exit /b 1
)

:: ═══════════════════════════════════════════════════════════════
:: 단계 4: 서버 연결 설정
:: ═══════════════════════════════════════════════════════════════
echo.
echo ══════════════════════════════════════════════════════════════
echo  [단계 4] 서버 연결 설정
echo ══════════════════════════════════════════════════════════════
echo.

if exist "%INSTALL_DIR%config.yaml" (
    echo config.yaml이 이미 존재합니다.
    set /p "REINIT=다시 설정하시겠습니까? (y/n): "
    if /i not "!REINIT!"=="y" (
        echo 기존 설정을 유지합니다.
        goto STEP5
    )
)

call "%INSTALL_DIR%run_init.bat"

if not exist "%INSTALL_DIR%config.yaml" (
    echo.
    echo [경고] 서버 연결 설정이 완료되지 않았습니다.
    echo        나중에 run_init.bat을 실행하여 설정하세요.
)

:: ═══════════════════════════════════════════════════════════════
:: 단계 5: rclone WebDAV 설정
:: ═══════════════════════════════════════════════════════════════
:STEP5
echo.
echo ══════════════════════════════════════════════════════════════
echo  [단계 5] rclone WebDAV 설정
echo ══════════════════════════════════════════════════════════════
echo.

set "RCLONE_EXE=%INSTALL_DIR%rclone\rclone.exe"
"%RCLONE_EXE%" listremotes | findstr /C:"lms-cloud:" >nul 2>&1
if %errorLevel% equ 0 (
    echo rclone 설정이 이미 존재합니다.
    set /p "RERCLONE=다시 설정하시겠습니까? (y/n): "
    if /i not "!RERCLONE!"=="y" (
        echo 기존 설정을 유지합니다.
        goto STEP6
    )
)

call "%INSTALL_DIR%setup_rclone.bat"

:: ═══════════════════════════════════════════════════════════════
:: 단계 6: 작업 스케줄러 등록
:: ═══════════════════════════════════════════════════════════════
:STEP6
echo.
echo ══════════════════════════════════════════════════════════════
echo  [단계 6] Windows 작업 스케줄러 등록
echo ══════════════════════════════════════════════════════════════
echo.

set /p "REGISTER_TASK=작업 스케줄러에 자동 업로드를 등록하시겠습니까? (y/n): "
if /i "%REGISTER_TASK%"=="y" (
    call "%INSTALL_DIR%register_task.bat"
)

:: ═══════════════════════════════════════════════════════════════
:: 설치 완료
:: ═══════════════════════════════════════════════════════════════
echo.
echo  ╔══════════════════════════════════════════════════════════╗
echo  ║                                                          ║
echo  ║                    설치가 완료되었습니다!                ║
echo  ║                                                          ║
echo  ╚══════════════════════════════════════════════════════════╝
echo.
echo  설치 위치: %INSTALL_DIR%
echo.
echo  주요 파일:
echo    - run_upload.bat  : 수동 업로드 실행
echo    - run_init.bat    : 서버 연결 재설정
echo    - config.yaml     : 설정 파일
echo.
echo  녹화 폴더 설정:
echo    config.yaml 파일에서 recording_folder 경로를 확인하세요.
echo    기본값: D:\OBS녹화
echo.
echo  문제 발생 시:
echo    - 로그 확인: %INSTALL_DIR%logs\
echo    - 수동 실행: run_upload.bat
echo.
pause
