# -*- coding: utf-8 -*-
"""
STORM PRINT RADAR - Self-Healing Watchdog Supervisor & Windows Autostart Manager
- Zero-window background supervision (pythonw.exe, BELOW_NORMAL_PRIORITY_CLASS)
- Automatic recovery within seconds after app.py crashes, hangs, or network resets
- Dual-layer reboot persistence (HKCU Run Registry + Windows Task Scheduler 5-min Heartbeat)
"""

import ctypes
from ctypes import wintypes
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent
APP_SCRIPT = PROJECT_DIR / "app.py"
DATA_DIR = PROJECT_DIR / "data"
WATCHDOG_LOG = DATA_DIR / "watchdog.log"
SERVER_LOG = DATA_DIR / "server.log"

HEALTH_URL = "http://127.0.0.1:8765/api/health"
PORT = 8765

MUTEX_NAME = "Local\\StormPrintRadarWatchdogMutex"
STOP_EVENT_NAME = "Local\\StormPrintRadarStopEvent"
REG_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE_NAME = "StormPrintRadar"
TASK_HEARTBEAT = "STORM_PRINT_RADAR_Heartbeat"
TASK_LOGON = "STORM_PRINT_RADAR_Logon"

BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0x00000000

if os.name == "nt":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetPriorityClass.restype = wintypes.BOOL
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.OpenEventW.restype = wintypes.HANDLE
    kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    kernel32.SetEvent.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    try:
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass


def resolve_python_binaries() -> tuple:
    """Return (python_console_exe, pythonw_windowless_exe) preferring bundled portable runtime."""
    portable_py = PROJECT_DIR / "runtime" / "python.exe"
    portable_pyw = PROJECT_DIR / "runtime" / "pythonw.exe"
    if portable_py.exists():
        pyw = portable_pyw if portable_pyw.exists() else portable_py
        return str(portable_py), str(pyw)

    real_exe = Path(sys.executable).resolve()
    cand_py = real_exe.with_name("python.exe")
    cand_pyw = real_exe.with_name("pythonw.exe")
    py_exe = str(cand_py if cand_py.exists() else real_exe)
    pyw_exe = str(cand_pyw if cand_pyw.exists() else Path(py_exe))
    return py_exe, pyw_exe


def rotate_and_log(path: Path, message: str, max_bytes: int = 262144):
    """Append timestamped line and cap log file size at 256 KB."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > max_bytes:
            tail = path.read_bytes()[-max_bytes // 2:]
            path.write_bytes(tail)
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"[{ts}] {message}\n")
    except Exception:
        pass


def check_health(timeout: float = 3.5) -> tuple:
    """Bypass system proxy and verify /api/health returns ok=True across IPv4/IPv6 loopback."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for url in (HEALTH_URL, f"http://[::1]:{PORT}/api/health"):
        try:
            req = urllib.request.Request(url, headers={"Connection": "keep-alive"})
            with opener.open(req, timeout=timeout) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if payload.get("ok"):
                        return True, int(payload.get("pid") or 0), int(payload.get("items") or 0)
        except Exception:
            continue
    return False, 0, 0


def kill_pid_safe(pid: int):
    if pid <= 0 or pid == os.getpid():
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def find_listening_pid_on_port(port: int = PORT) -> int:
    """Return PID listening on TCP port (0 if none)."""
    try:
        res = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True,
            encoding="cp866",
            errors="replace",
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
        target_suffix = f":{port}"
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(target_suffix) and parts[3].upper() == "LISTENING":
                if parts[4].isdigit():
                    return int(parts[4])
    except Exception:
        pass
    return 0


def install_autostart() -> dict:
    """Register HKCU Run key + Windows Task Scheduler 5-minute self-healing heartbeat."""
    _, pyw_exe = resolve_python_binaries()
    watchdog_path = str(Path(__file__).resolve())
    cmd_str = f'"{pyw_exe}" "{watchdog_path}"'
    result = {"registry_run": False, "task_heartbeat": False, "task_logon": False, "command": cmd_str}

    if os.name != "nt":
        return result

    # 1. HKCU\Software\Microsoft\Windows\CurrentVersion\Run (works on all Windows editions without admin)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, cmd_str)
        result["registry_run"] = True
    except Exception as e:
        result["registry_error"] = str(e)

    # 2. Windows Task Scheduler 5-minute Heartbeat (resurrects watchdog even if killed manually)
    try:
        r_hb = subprocess.run(
            [
                "schtasks", "/Create",
                "/TN", TASK_HEARTBEAT,
                "/TR", cmd_str,
                "/SC", "MINUTE", "/MO", "5",
                "/F",
            ],
            capture_output=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        result["task_heartbeat"] = (r_hb.returncode == 0)
    except Exception as e:
        result["task_heartbeat_error"] = str(e)

    # 3. Optional ONLOGON Task (succeeds if local policy permits non-elevated ONLOGON tasks)
    try:
        r_lg = subprocess.run(
            [
                "schtasks", "/Create",
                "/TN", TASK_LOGON,
                "/TR", cmd_str,
                "/SC", "ONLOGON",
                "/F",
            ],
            capture_output=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        result["task_logon"] = (r_lg.returncode == 0)
    except Exception:
        pass

    rotate_and_log(WATCHDOG_LOG, f"Autostart configured: {json.dumps(result, ensure_ascii=False)}")
    return result


def uninstall_autostart() -> dict:
    """Remove HKCU Run key and Scheduled Tasks."""
    result = {"registry_removed": False, "tasks_removed": []}
    if os.name != "nt":
        return result
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, REG_VALUE_NAME)
        result["registry_removed"] = True
    except FileNotFoundError:
        result["registry_removed"] = True
    except Exception:
        pass

    for tname in (TASK_HEARTBEAT, TASK_LOGON):
        try:
            r = subprocess.run(
                ["schtasks", "/Delete", "/TN", tname, "/F"],
                capture_output=True,
                timeout=8,
                creationflags=CREATE_NO_WINDOW,
            )
            if r.returncode == 0:
                result["tasks_removed"].append(tname)
        except Exception:
            pass
    rotate_and_log(WATCHDOG_LOG, f"Autostart removed: {json.dumps(result, ensure_ascii=False)}")
    return result


def stop_running_instances() -> dict:
    """Signal running Watchdog via Win32 Event and stop backend server on port 8765."""
    signaled = False
    if os.name == "nt":
        EVENT_MODIFY_STATE = 0x0002
        ev = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, STOP_EVENT_NAME)
        if ev:
            kernel32.SetEvent(ev)
            kernel32.CloseHandle(ev)
            signaled = True
            time.sleep(1.2)

    ok, pid, _ = check_health(timeout=1.5)
    if ok and pid > 0:
        kill_pid_safe(pid)
    else:
        port_pid = find_listening_pid_on_port(PORT)
        if port_pid > 0:
            kill_pid_safe(port_pid)

    rotate_and_log(WATCHDOG_LOG, f"Manual stop requested (watchdog_signaled={signaled})")
    return {"stopped": True, "watchdog_signaled": signaled}


def get_status() -> dict:
    """Return full diagnostic status of Watchdog, Backend Server, Registry Run, and Scheduled Tasks."""
    ok, pid, items = check_health(timeout=2.5)
    watchdog_running = False
    reg_configured = False
    hb_task_ready = False

    if os.name == "nt":
        m = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        last_err = ctypes.get_last_error()
        if m:
            kernel32.CloseHandle(m)
        watchdog_running = (last_err == ERROR_ALREADY_EXISTS)

        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
                reg_configured = bool(val)
        except Exception:
            pass

        try:
            r = subprocess.run(
                ["schtasks", "/Query", "/TN", TASK_HEARTBEAT],
                capture_output=True,
                timeout=5,
                creationflags=CREATE_NO_WINDOW,
            )
            hb_task_ready = (r.returncode == 0)
        except Exception:
            pass

    return {
        "server_online": ok,
        "server_pid": pid,
        "catalog_items": items,
        "watchdog_active": watchdog_running,
        "autostart_registry_hkcu": reg_configured,
        "autostart_task_heartbeat_5m": hb_task_ready,
    }


def spawn_detached_supervisor() -> dict:
    """Ensure autostart is registered and launch Watchdog outside any parent job tree."""
    auto_res = install_autostart()

    # Prefer launching via Windows Task Scheduler service (svchost.exe) so process lives completely outside IDE/terminal jobs
    launched_via_task = False
    if auto_res.get("task_heartbeat"):
        try:
            r = subprocess.run(
                ["schtasks", "/Run", "/TN", TASK_HEARTBEAT],
                capture_output=True,
                timeout=8,
                creationflags=CREATE_NO_WINDOW,
            )
            launched_via_task = (r.returncode == 0)
        except Exception:
            pass

    if not launched_via_task:
        _, pyw_exe = resolve_python_binaries()
        flags = CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS | DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(
                [pyw_exe, str(Path(__file__).resolve())],
                cwd=str(PROJECT_DIR),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags | CREATE_BREAKAWAY_FROM_JOB,
                close_fds=True,
            )
        except Exception:
            subprocess.Popen(
                [pyw_exe, str(Path(__file__).resolve())],
                cwd=str(PROJECT_DIR),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )

    # Wait up to 18 seconds for server healthcheck to come online
    for _ in range(36):
        time.sleep(0.5)
        st = get_status()
        if st["server_online"] and st["watchdog_active"]:
            st["launched_via_task_scheduler"] = launched_via_task
            return st

    st = get_status()
    st["launched_via_task_scheduler"] = launched_via_task
    return st


def spawn_backend_child(py_exe: str):
    """Launch app.py --no-browser in windowless Low-CPU mode."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SERVER_LOG.exists() and SERVER_LOG.stat().st_size > 524288:
        try:
            SERVER_LOG.write_bytes(SERVER_LOG.read_bytes()[-262144:])
        except Exception:
            pass

    log_fp = open(SERVER_LOG, "a", encoding="utf-8", errors="replace")
    flags = (CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS) if os.name == "nt" else 0
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    proc = subprocess.Popen(
        [py_exe, "-B", "-u", str(APP_SCRIPT), "--no-browser"],
        cwd=str(PROJECT_DIR),
        stdin=subprocess.DEVNULL,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        env=env,
        creationflags=flags,
    )
    return proc, log_fp


def run_watchdog_daemon():
    """Main single-instance self-healing loop."""
    if os.name == "nt":
        mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            # Another Watchdog supervisor is already active - exit silently
            if mutex:
                kernel32.CloseHandle(mutex)
            return
        stop_event = kernel32.CreateEventW(None, True, False, STOP_EVENT_NAME)
    else:
        mutex = None
        stop_event = None

    py_exe, _ = resolve_python_binaries()
    rotate_and_log(WATCHDOG_LOG, f"Watchdog supervisor started (PID {os.getpid()}, Python={py_exe})")

    child_proc = None
    child_log_fp = None
    consecutive_failures = 0
    restart_count = 0
    rapid_restarts = 0
    healthy_since = 0.0
    next_restart_allowed = 0.0

    try:
        while True:
            # 1. Check if child process exited unexpectedly
            if child_proc is not None and child_proc.poll() is not None:
                exit_code = child_proc.returncode
                rotate_and_log(WATCHDOG_LOG, f"Backend child PID {child_proc.pid} exited (code={exit_code}) - restarting")
                if child_log_fp:
                    try:
                        child_log_fp.close()
                    except Exception:
                        pass
                child_proc = None
                child_log_fp = None
                consecutive_failures = 5  # Trigger immediate respawn below

            # 2. Verify HTTP /api/health responsiveness (6s timeout tolerates brief GC/sync bursts)
            healthy, active_pid, _ = check_health(timeout=6.0)
            if healthy:
                consecutive_failures = 0
                if healthy_since <= 0.0:
                    healthy_since = time.monotonic()
                elif (time.monotonic() - healthy_since) >= 120.0:
                    rapid_restarts = 0
            else:
                healthy_since = 0.0
                consecutive_failures += 1
                # On initial boot when no server is running yet, spawn immediately without waiting 5 cycles
                if child_proc is None and active_pid == 0 and find_listening_pid_on_port(PORT) == 0:
                    consecutive_failures = 5

            # 3. Self-heal if crashed, absent, or failed 5 consecutive health probes (>=30s)
            if consecutive_failures >= 5 and time.monotonic() >= next_restart_allowed:
                if child_proc is not None:
                    rotate_and_log(WATCHDOG_LOG, f"Backend child PID {child_proc.pid} unresponsive - terminating")
                    try:
                        child_proc.terminate()
                        child_proc.wait(timeout=4)
                    except Exception:
                        kill_pid_safe(child_proc.pid)
                    if child_log_fp:
                        try:
                            child_log_fp.close()
                        except Exception:
                            pass
                    child_proc = None
                    child_log_fp = None
                else:
                    hung_pid = find_listening_pid_on_port(PORT)
                    if hung_pid > 0:
                        rotate_and_log(WATCHDOG_LOG, f"Clearing unresponsive PID {hung_pid} on port {PORT}")
                        kill_pid_safe(hung_pid)
                        time.sleep(1.0)

                child_proc, child_log_fp = spawn_backend_child(py_exe)
                restart_count += 1
                rapid_restarts += 1
                cooldown = min(60, 5 * (2 ** min(rapid_restarts - 1, 4)))
                next_restart_allowed = time.monotonic() + cooldown
                consecutive_failures = 0
                healthy_since = 0.0
                rotate_and_log(WATCHDOG_LOG, f"Spawned backend app.py (PID {child_proc.pid}, recovery #{restart_count}, cooldown={cooldown}s)")

                # Give app.py up to 30s to load catalog into RAM before resuming health probes
                for _ in range(60):
                    if stop_event and kernel32.WaitForSingleObject(stop_event, 500) == WAIT_OBJECT_0:
                        return
                    if not stop_event:
                        time.sleep(0.5)
                    ok_boot, boot_pid, boot_items = check_health(timeout=2.0)
                    if ok_boot:
                        healthy_since = time.monotonic()
                        rotate_and_log(WATCHDOG_LOG, f"Backend online OK (PID {boot_pid}, items={boot_items})")
                        break

            # 4. Sleep 8s in zero-CPU kernel wait (wakes immediately if --stop is invoked)
            if stop_event:
                wait_res = kernel32.WaitForSingleObject(stop_event, 8000)
                if wait_res == WAIT_OBJECT_0:
                    rotate_and_log(WATCHDOG_LOG, "Stop signal received - shutting down cleanly")
                    break
            else:
                time.sleep(8.0)
    finally:
        if child_proc is not None and child_proc.poll() is None:
            try:
                child_proc.terminate()
                child_proc.wait(timeout=4)
            except Exception:
                kill_pid_safe(child_proc.pid)
        if child_log_fp:
            try:
                child_log_fp.close()
            except Exception:
                pass
        if os.name == "nt":
            if stop_event:
                kernel32.CloseHandle(stop_event)
            if mutex:
                kernel32.CloseHandle(mutex)


def main():
    args = set(sys.argv[1:])
    if "--install-autostart" in args:
        print(json.dumps(install_autostart(), ensure_ascii=False))
        return
    if "--uninstall-autostart" in args:
        print(json.dumps(uninstall_autostart(), ensure_ascii=False))
        return
    if "--stop" in args:
        if "--disable-autostart" in args:
            uninstall_autostart()
        print(json.dumps(stop_running_instances(), ensure_ascii=False))
        return
    if "--status" in args:
        print(json.dumps(get_status(), ensure_ascii=False))
        return
    if "--spawn-detached" in args:
        print(json.dumps(spawn_detached_supervisor(), ensure_ascii=False))
        return

    run_watchdog_daemon()


if __name__ == "__main__":
    main()
