"""Lightweight process supervisor for Quzimu LAN Server.

Runs outside ``app/current`` so it can safely:
1. Launch and supervise ``python -m quzimu`` with crash auto-recovery.
2. Apply staged updates atomically (exit code 42), incrementally update pip
   requirements when ``requirements.txt`` changes, verify health on
   ``/api/health``, and automatically roll back to ``app/backup`` on failure.
3. Handle graceful restarts (exit code 43) and clean stop signals.
"""

import argparse
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path


EXIT_APPLY_UPDATE = 42
EXIT_RESTART = 43


def _setup_logging(log_dir):
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("quzimu.supervisor")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = RotatingFileHandler(log_dir / "supervisor.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    if sys.stdout and hasattr(sys.stdout, "write"):
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    return logger


def _write_json_atomic(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _health_check(port, proc, timeout=40.0):
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False, f"服务进程提前退出（exit={proc.returncode}）"
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("ok"):
                        return True, data.get("version", "")
        except (urllib.error.URLError, OSError, json.JSONDecodeError):
            pass
        time.sleep(0.5)
    return False, "健康检查超时（40 秒内未响应 /api/health）"


def _sync_initial_app(home_dir, logger):
    """Ensure ``<home>/app/current`` exists when launched from a dev repo."""
    app_current = home_dir / "app" / "current"
    if (app_current / "quzimu" / "__init__.py").is_file():
        return app_current
    repo_pkg = home_dir / "quzimu" / "__init__.py"
    if repo_pkg.is_file():
        logger.info("Initializing managed app slot at %s from repo checkout", app_current)
        app_current.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            home_dir / "quzimu",
            app_current / "quzimu",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            dirs_exist_ok=True,
        )
        req = home_dir / "requirements.txt"
        if req.is_file():
            shutil.copy2(req, app_current / "requirements.txt")
        return app_current
    raise RuntimeError(f"Could not find quzimu package under {home_dir}")


def _install_requirements(python_exe, req_file, pypi_index, logger):
    if not req_file.is_file():
        return True, ""
    cmd = [str(python_exe), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req_file)]
    if pypi_index:
        cmd.extend(["-i", pypi_index])
    logger.info("Updating Python dependencies from %s ...", req_file)
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return True, ""
    if pypi_index:
        logger.warning("PyPI mirror failed, retrying default PyPI index...")
        fallback_cmd = [str(python_exe), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req_file)]
        result = subprocess.run(fallback_cmd, capture_output=True, text=True)
        if result.returncode == 0:
            return True, ""
    tail = (result.stderr or result.stdout or "").strip()[-400:]
    return False, f"依赖安装失败：{tail}"


def _swap_in_update(home_dir, staged_dir, logger):
    app_dir = home_dir / "app"
    current_dir = app_dir / "current"
    backup_dir = app_dir / "backup"

    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)
    if current_dir.exists():
        shutil.move(str(current_dir), str(backup_dir))
    shutil.move(str(staged_dir), str(current_dir))
    logger.info("Swapped %s -> %s (previous backed up to %s)", staged_dir, current_dir, backup_dir)


def _rollback_update(home_dir, logger):
    app_dir = home_dir / "app"
    current_dir = app_dir / "current"
    backup_dir = app_dir / "backup"
    if not backup_dir.is_dir():
        logger.error("Rollback requested but backup directory %s is missing!", backup_dir)
        return False
    failed_dir = app_dir / f"failed-{int(time.time())}"
    if current_dir.exists():
        try:
            shutil.move(str(current_dir), str(failed_dir))
        except OSError:
            shutil.rmtree(current_dir, ignore_errors=True)
    shutil.move(str(backup_dir), str(current_dir))
    shutil.rmtree(failed_dir, ignore_errors=True)
    logger.warning("Rolled back %s from backup.", current_dir)
    return True


def _terminate_child(proc, logger):
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            logger.exception("Could not kill child process cleanly")


def run_supervisor(home_dir, host="0.0.0.0", port=8765, python_exe=None):
    home_dir = Path(home_dir).resolve()
    data_dir = Path(os.getenv("QUZIMU_DATA", home_dir / "data")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_dir = data_dir / "logs"
    logger = _setup_logging(log_dir)

    python_exe = Path(python_exe).resolve() if python_exe else Path(sys.executable).resolve()
    pid_file = data_dir / "supervisor.pid"
    stop_file = data_dir / "stop.signal"
    signal_file = data_dir / "update.signal.json"
    state_file = data_dir / "update_state.json"

    stop_file.unlink(missing_ok=True)
    pid_file.write_text(str(os.getpid()), encoding="utf-8")

    stop_requested = False
    active_child = None

    def _handle_signal(signum, frame):
        nonlocal stop_requested
        stop_requested = True
        logger.info("Supervisor received signal %s, shutting down...", signum)
        _terminate_child(active_child, logger)

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    def spawn_server(code_root):
        env = os.environ.copy()
        env["QUZIMU_HOME"] = str(home_dir)
        env["QUZIMU_DATA"] = str(data_dir)
        env["QUZIMU_HOST"] = host
        env["QUZIMU_PORT"] = str(port)
        env["QUZIMU_SUPERVISED"] = "1"
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{code_root}{os.pathsep}{existing_pp}" if existing_pp else str(code_root)
        env["PYTHONUNBUFFERED"] = "1"

        server_log_path = log_dir / "server.log"
        log_handle = server_log_path.open("a", encoding="utf-8", errors="replace")
        cmd = [str(python_exe), "-m", "quzimu", "--host", host, "--port", str(port)]
        logger.info("Starting Quzimu server: %s (code_root=%s)", " ".join(cmd), code_root)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if not sys.stdout else 0
        proc = subprocess.Popen(
            cmd,
            cwd=str(home_dir),
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )
        return proc, log_handle

    backoff = 2.0
    try:
        code_root = _sync_initial_app(home_dir, logger)
        pending_verify = None

        while not stop_requested:
            if stop_file.is_file():
                logger.info("Stop signal file detected, exiting supervisor.")
                stop_file.unlink(missing_ok=True)
                break

            active_child, log_handle = spawn_server(code_root)
            try:
                if pending_verify is not None:
                    ok, detail = _health_check(port, active_child, timeout=45.0)
                    if ok:
                        logger.info("Update to v%s verified healthy!", pending_verify["target_version"])
                        _write_json_atomic(state_file, {
                            "status": "updated",
                            "version": pending_verify["target_version"],
                            "from_version": pending_verify["from_version"],
                            "timestamp": time.time(),
                            "message": f"已成功更新至 v{pending_verify['target_version']}。",
                        })
                        pending_verify = None
                        backoff = 2.0
                    else:
                        logger.error("New version v%s failed health check (%s). Rolling back!", pending_verify["target_version"], detail)
                        _terminate_child(active_child, logger)
                        _rollback_update(home_dir, logger)
                        _write_json_atomic(state_file, {
                            "status": "rolled_back",
                            "failed_version": pending_verify["target_version"],
                            "version": pending_verify["from_version"],
                            "timestamp": time.time(),
                            "message": f"升级至 v{pending_verify['target_version']} 启动异常（{detail}），已自动回滚至 v{pending_verify['from_version']}。",
                        })
                        pending_verify = None
                        continue

                # Poll child so stop_file can shut us down cleanly on Windows
                while active_child.poll() is None:
                    if stop_requested or stop_file.is_file():
                        stop_requested = True
                        stop_file.unlink(missing_ok=True)
                        _terminate_child(active_child, logger)
                        break
                    time.sleep(0.5)

                exit_code = active_child.returncode
            finally:
                log_handle.close()

            if stop_requested:
                break

            if exit_code == EXIT_APPLY_UPDATE and signal_file.is_file():
                try:
                    sig = json.loads(signal_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    logger.error("Corrupted update signal file: %s", exc)
                    signal_file.unlink(missing_ok=True)
                    continue
                signal_file.unlink(missing_ok=True)

                staged_dir = Path(sig.get("staged_dir", ""))
                if not staged_dir.is_dir():
                    logger.error("Staged directory missing: %s", staged_dir)
                    _write_json_atomic(state_file, {
                        "status": "failed",
                        "timestamp": time.time(),
                        "message": "更新暂存目录丢失，已取消本次升级。",
                    })
                    continue

                if sig.get("requirements_changed"):
                    ok, err = _install_requirements(
                        python_exe,
                        staged_dir / "requirements.txt",
                        sig.get("pypi_index", ""),
                        logger,
                    )
                    if not ok:
                        logger.error("Dependency update failed: %s", err)
                        _write_json_atomic(state_file, {
                            "status": "failed",
                            "timestamp": time.time(),
                            "message": err,
                        })
                        continue

                try:
                    _swap_in_update(home_dir, staged_dir, logger)
                    code_root = home_dir / "app" / "current"
                    pending_verify = {
                        "target_version": sig.get("target_version", "unknown"),
                        "from_version": sig.get("from_version", "unknown"),
                    }
                    # Also sync launcher/supervisor.py if included in update for next cold boot
                    new_sup = code_root / "launcher" / "supervisor.py"
                    cur_sup = home_dir / "launcher" / "supervisor.py"
                    if new_sup.is_file() and cur_sup.parent.is_dir():
                        try:
                            shutil.copy2(new_sup, cur_sup)
                        except OSError:
                            pass
                except Exception as exc:
                    logger.exception("Swap failed: %s", exc)
                    _write_json_atomic(state_file, {
                        "status": "failed",
                        "timestamp": time.time(),
                        "message": f"切换版本目录失败：{exc}",
                    })
                continue

            if exit_code == EXIT_RESTART:
                logger.info("Graceful restart requested, restarting immediately...")
                backoff = 2.0
                continue

            if exit_code == 0:
                logger.info("Server exited cleanly with code 0.")
                break

            logger.warning("Server exited unexpectedly (code=%s). Restarting in %.1fs...", exit_code, backoff)
            time.sleep(backoff)
            backoff = min(15.0, backoff * 1.5)
    finally:
        pid_file.unlink(missing_ok=True)
        logger.info("Supervisor exited.")


def main():
    parser = argparse.ArgumentParser(description="Quzimu LAN Server Supervisor")
    parser.add_argument("--home", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--host", default=os.getenv("QUZIMU_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("QUZIMU_PORT", "8765")))
    parser.add_argument("--python", default=None)
    args = parser.parse_args()
    run_supervisor(args.home, host=args.host, port=args.port, python_exe=args.python)


if __name__ == "__main__":
    main()
