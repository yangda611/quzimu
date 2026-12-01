"""Generate user-friendly Windows launcher, firewall, and autostart scripts."""

import argparse
from pathlib import Path


def _write_crlf(path, content, encoding="utf-8"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.replace("\r\n", "\n").replace("\n", "\r\n")
    path.write_bytes(normalized.encode(encoding))


def write_windows_scripts(target_dir, *, port=8765, host="0.0.0.0", admin_password="", github_proxy=""):
    root = Path(target_dir).resolve()

    env_example = f"""# Quzimu LAN Server Configuration
# Copy or edit server.env to customize listening port, LAN admin password, or mirrors.
QUZIMU_HOST={host}
QUZIMU_PORT={port}
QUZIMU_ADMIN_PASSWORD={admin_password}
QUZIMU_GITHUB_PROXY={github_proxy}
QUZIMU_REPAIR_WORKERS=auto
QUZIMU_PIPELINE_OVERLAP=1
QUZIMU_DEDUP_WORKERS=2
"""
    _write_crlf(root / "server.env.example", env_example)
    env_file = root / "server.env"
    if not env_file.exists():
        _write_crlf(env_file, env_example)

    start_bat = r"""@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

set "QUZIMU_HOME=%~dp0"
if "%QUZIMU_HOME:~-1%"=="\" set "QUZIMU_HOME=%QUZIMU_HOME:~0,-1%"
set "QUZIMU_HOST=0.0.0.0"
set "QUZIMU_PORT=8765"

if exist "%QUZIMU_HOME%\server.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%QUZIMU_HOME%\server.env") do (
        if not "%%~A"=="" set "%%~A=%%~B"
    )
)

set "PYEXE="
if exist "%QUZIMU_HOME%\python\python.exe" set "PYEXE=%QUZIMU_HOME%\python\python.exe"
if not defined PYEXE if exist "%QUZIMU_HOME%\.venv\Scripts\python.exe" set "PYEXE=%QUZIMU_HOME%\.venv\Scripts\python.exe"
if not defined PYEXE (
    echo [ERROR] 未找到内置 Python 环境。请先运行 tools\deploy_windows.ps1 完成安装。
    pause
    exit /b 1
)

echo ============================================================
echo   Quzimu Studio 局域网服务端（守护托管模式）
echo ============================================================
echo   本机管理地址（免密）: http://127.0.0.1:%QUZIMU_PORT%
for /f "usebackq delims=" %%I in (`"%PYEXE%" -c "import socket; ips=sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET) if not x[4][0].startswith(('127.','169.254.'))}); print('\n'.join(ips))" 2^>nul`) do (
    echo   局域网访问地址:       http://%%I:%QUZIMU_PORT%
)
echo   日志文件:             %QUZIMU_HOME%\data\logs\server.log
echo   提示: 首次供局域网同事访问前，请先双击「放行局域网防火墙.bat」
echo ============================================================
echo.

start "" cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:%QUZIMU_PORT%"
"%PYEXE%" "%QUZIMU_HOME%\launcher\supervisor.py" --home "%QUZIMU_HOME%" --host "%QUZIMU_HOST%" --port "%QUZIMU_PORT%" --python "%PYEXE%"
if errorlevel 1 (
    echo.
    echo [WARN] 服务端已退出，日志见 data\logs\supervisor.log
    pause
)
"""
    _write_crlf(root / "启动去字幕服务端.bat", start_bat)

    silent_vbs = r'''Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
homeDir = fso.GetParentFolderName(WScript.ScriptFullName)

envHost = "0.0.0.0"
envPort = "8765"
envFile = homeDir & "\server.env"
If fso.FileExists(envFile) Then
    Set ts = fso.OpenTextFile(envFile, 1, False)
    Do Until ts.AtEndOfStream
        line = Trim(ts.ReadLine)
        If Len(line) > 0 And Left(line, 1) <> "#" Then
            pos = InStr(line, "=")
            If pos > 1 Then
                k = Trim(Left(line, pos - 1))
                v = Trim(Mid(line, pos + 1))
                shell.Environment("Process")(k) = v
                If k = "QUZIMU_HOST" And v <> "" Then envHost = v
                If k = "QUZIMU_PORT" And v <> "" Then envPort = v
            End If
        End If
    Loop
    ts.Close
End If

pyExe = homeDir & "\python\pythonw.exe"
If Not fso.FileExists(pyExe) Then pyExe = homeDir & "\python\python.exe"
If Not fso.FileExists(pyExe) Then pyExe = homeDir & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(pyExe) Then pyExe = homeDir & "\.venv\Scripts\python.exe"

cmd = """" & pyExe & """ """ & homeDir & "\launcher\supervisor.py"" --home """ & homeDir & """ --host """ & envHost & """ --port """ & envPort & """"
shell.CurrentDirectory = homeDir
shell.Run cmd, 0, False
'''
    _write_crlf(root / "后台静默启动.vbs", silent_vbs, encoding="utf-8")

    stop_bat = r"""@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "DATA_DIR=%~dp0data"
if not exist "%DATA_DIR%" mkdir "%DATA_DIR%"
echo stop > "%DATA_DIR%\stop.signal"
echo 已发送停止信号，等待 Quzimu 服务端安全退出...

set /a WAIT=0
:wait_loop
if not exist "%DATA_DIR%\supervisor.pid" goto done
if %WAIT% GEQ 20 goto force_note
timeout /t 1 /nobreak >nul
set /a WAIT+=1
goto wait_loop

:done
echo Quzimu 服务端已安全停止。
timeout /t 2 /nobreak >nul
exit /b 0

:force_note
echo [提示] 等待超时，如进程仍在运行可在任务管理器中结束 supervisor.py 对应的 python 进程。
pause
"""
    _write_crlf(root / "停止服务.bat", stop_bat)

    firewall_bat = r"""@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "QUZIMU_PORT=8765"
if exist "%~dp0server.env" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0server.env") do (
        if /i "%%~A"=="QUZIMU_PORT" if not "%%~B"=="" set "QUZIMU_PORT=%%~B"
    )
)

net session >nul 2>&1
if errorlevel 1 (
    echo 正在请求管理员权限以配置 Windows 防火墙放行端口 %QUZIMU_PORT% ...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

netsh advfirewall firewall delete rule name="Quzimu LAN Server" >nul 2>&1
netsh advfirewall firewall add rule name="Quzimu LAN Server" dir=in action=allow protocol=TCP localport=%QUZIMU_PORT% profile=private,domain >nul
if errorlevel 1 (
    echo [ERROR] 添加防火墙规则失败，请手动放行 TCP %QUZIMU_PORT% 端口。
    pause
    exit /b 1
)
echo [OK] 已放行 Windows 防火墙入站端口 TCP %QUZIMU_PORT%（专用/域网络），局域网同事现在可以正常访问。
pause
"""
    _write_crlf(root / "放行局域网防火墙.bat", firewall_bat)

    autostart_on = r"""@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "VBS_PATH=%~dp0后台静默启动.vbs"
schtasks /Create /TN "QuzimuLANServer" /TR "wscript.exe \"%VBS_PATH%\"" /SC ONLOGON /RL LIMITED /F
if errorlevel 1 (
    echo [ERROR] 注册开机自启失败。
    pause
    exit /b 1
)
echo [OK] 已注册登录开机自启任务「QuzimuLANServer」（后台无黑框自动运行）。
echo      如需立即后台启动，请双击「后台静默启动.vbs」。
pause
"""
    _write_crlf(root / "安装开机自启.bat", autostart_on)

    autostart_off = r"""@echo off
setlocal EnableExtensions
chcp 65001 >nul
schtasks /Delete /TN "QuzimuLANServer" /F
if errorlevel 1 (
    echo [提示] 未找到开机自启任务或已卸载。
) else (
    echo [OK] 已取消开机自启任务「QuzimuLANServer」。
)
pause
"""
    _write_crlf(root / "卸载开机自启.bat", autostart_off)


def main():
    parser = argparse.ArgumentParser(description="Generate Windows server helper scripts.")
    parser.add_argument("--target", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--admin-password", default="")
    parser.add_argument("--github-proxy", default="")
    args = parser.parse_args()
    write_windows_scripts(
        args.target,
        port=args.port,
        host=args.host,
        admin_password=args.admin_password,
        github_proxy=args.github_proxy,
    )


if __name__ == "__main__":
    main()
