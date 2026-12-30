import ctypes
from ctypes import wintypes
import os
import platform
import shutil
import socket
import subprocess
import threading
import time

try:
    import psutil
except Exception:
    psutil = None

POLL_INTERVAL_SEC = 2.0
GPU_POLL_EVERY = 2        # Every 4s
DISK_POLL_EVERY = 5       # Every 10s
HISTORY_LEN = 24


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _get_idle_seconds():
    if os.name != "nt":
        return 0
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick_now = ctypes.windll.kernel32.GetTickCount64()
            elapsed_ms = (tick_now & 0xFFFFFFFF) - lii.dwTime
            if elapsed_ms < 0:
                elapsed_ms += 0x100000000
            return int(elapsed_ms / 1000.0)
    except Exception:
        pass
    return 0


def _get_uptime_seconds():
    if os.name == "nt":
        try:
            return int(ctypes.windll.kernel32.GetTickCount64() / 1000.0)
        except Exception:
            pass
    if psutil is not None:
        try:
            return max(0, int(time.time() - psutil.boot_time()))
        except Exception:
            pass
    return 0


def _get_foreground_window():
    if os.name != "nt":
        return "", ""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "", ""
        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = (buf.value or "").strip()

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc_name = ""
        if pid.value:
            h_proc = kernel32.OpenProcess(0x1000, False, pid.value)
            if h_proc:
                try:
                    exe_buf = ctypes.create_unicode_buffer(512)
                    size = wintypes.DWORD(512)
                    if kernel32.QueryFullProcessImageNameW(h_proc, 0, exe_buf, ctypes.byref(size)):
                        proc_name = os.path.basename(exe_buf.value)
                finally:
                    kernel32.CloseHandle(h_proc)
        return proc_name, title
    except Exception:
        return "", ""


def _get_cpu_brand():
    if os.name == "nt":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            )
            name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            winreg.CloseKey(key)
            cleaned = " ".join(str(name).split())
            for junk in ("(R)", "(TM)", "12th Gen ", "13th Gen ", "14th Gen ", "CPU "):
                cleaned = cleaned.replace(junk, "")
            return cleaned.strip()
        except Exception:
            pass
    return platform.processor() or "CPU"


def _get_volume_label(root_path):
    if os.name != "nt":
        return ""
    try:
        vol_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root_path),
            vol_buf,
            261,
            None,
            None,
            None,
            fs_buf,
            261,
        )
        if ok:
            return (vol_buf.value or "").strip()
    except Exception:
        pass
    return ""


def _scan_local_drives():
    drives = []
    if os.name == "nt":
        try:
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for idx in range(26):
                if not (bitmask & (1 << idx)):
                    continue
                letter = chr(65 + idx)
                root = letter + ":\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
                if dtype != 3:  # DRIVE_FIXED
                    continue
                try:
                    usage = shutil.disk_usage(root)
                except Exception:
                    continue
                if usage.total <= 0:
                    continue
                label = _get_volume_label(root)
                if label.lower() == "google drive":
                    continue
                used_bytes = usage.total - usage.free
                pct = round((used_bytes / float(usage.total)) * 100.0, 1)
                drives.append({
                    "letter": letter + ":",
                    "label": label,
                    "totalGB": round(usage.total / (1024.0 ** 3), 1),
                    "usedGB": round(used_bytes / (1024.0 ** 3), 1),
                    "freeGB": round(usage.free / (1024.0 ** 3), 1),
                    "percent": pct,
                })
        except Exception:
            pass
    return drives


def _query_nvidia_gpu():
    out = {
        "available": False,
        "name": "",
        "percent": 0,
        "tempC": None,
        "vramUsedMB": 0,
        "vramTotalMB": 0,
        "vramPercent": 0,
        "powerW": None,
    }
    try:
        kwargs = {
            "capture_output": True,
            "text": True,
            "timeout": 4,
            "encoding": "utf-8",
            "errors": "ignore",
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        cmd = [
            "nvidia-smi",
            "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw",
            "--format=csv,noheader,nounits",
        ]
        proc = subprocess.run(cmd, **kwargs)
        if proc.returncode != 0:
            return out
        line = (proc.stdout or "").strip().splitlines()
        if not line:
            return out
        parts = [p.strip() for p in line[0].split(",")]
        if len(parts) < 5:
            return out

        name = parts[0].replace("NVIDIA GeForce ", "").replace("NVIDIA ", "").strip()
        util = int(float(parts[1])) if parts[1] not in ("", "N/A", "[N/A]") else 0
        temp = int(float(parts[2])) if parts[2] not in ("", "N/A", "[N/A]") else None
        v_used = int(float(parts[3])) if parts[3] not in ("", "N/A", "[N/A]") else 0
        v_tot = int(float(parts[4])) if parts[4] not in ("", "N/A", "[N/A]") else 0
        pwr = None
        if len(parts) >= 6 and parts[5] not in ("", "N/A", "[N/A]"):
            try:
                pwr = round(float(parts[5]), 1)
            except Exception:
                pwr = None

        out["available"] = True
        out["name"] = name or "GPU"
        out["percent"] = max(0, min(100, util))
        out["tempC"] = temp
        out["vramUsedMB"] = v_used
        out["vramTotalMB"] = v_tot
        out["vramPercent"] = round((v_used / float(v_tot)) * 100.0, 1) if v_tot > 0 else 0
        out["powerW"] = pwr
    except Exception:
        pass
    return out


def _pretty_app_name(proc_name):
    raw = (proc_name or "").strip()
    if raw.lower().endswith(".exe"):
        raw = raw[:-4]
    low = raw.lower()
    friendly = {
        "chrome": "Chrome",
        "msedge": "Edge",
        "msedgewebview2": "Edge WebView",
        "firefox": "Firefox",
        "brave": "Brave",
        "bambu-studio": "Bambu Studio",
        "explorer": "Windows Explorer",
        "code": "VS Code",
        "node": "Node.js",
        "python": "Python",
        "pythonw": "Python",
        "googledrivefs": "Google Drive",
        "onedrive": "OneDrive",
        "dwm": "Desktop Window",
        "msmpeng": "Windows Defender",
        "searchhost": "Windows Search",
        "svchost": "Windows Services",
        "windowsterminal": "Terminal",
        "powershell": "PowerShell",
        "obs64": "OBS Studio",
        "capcut": "CapCut",
        "ffmpeg": "FFmpeg",
    }
    if low in friendly:
        return friendly[low]
    if not raw:
        return "System"
    return raw[0].upper() + raw[1:] if len(raw) > 1 else raw.upper()


class PCMonitor:
    def __init__(self):
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._cpu_brand = _get_cpu_brand()
        self._cpu_threads = os.cpu_count() or 1
        self._hostname = socket.gethostname()

        self._cpu_pct = 0.0
        self._cpu_freq_ghz = 0.0
        self._ram_pct = 0.0
        self._ram_used_gb = 0.0
        self._ram_total_gb = 0.0
        self._ram_avail_gb = 0.0

        self._gpu = {
            "available": False,
            "name": "",
            "percent": 0,
            "tempC": None,
            "vramUsedMB": 0,
            "vramTotalMB": 0,
            "vramPercent": 0,
            "powerW": None,
        }
        self._drives = []
        self._net_down_kbps = 0.0
        self._net_up_kbps = 0.0
        self._disk_read_mbs = 0.0
        self._disk_write_mbs = 0.0

        self._fg_app = ""
        self._fg_title = ""
        self._idle_sec = 0
        self._uptime_sec = 0
        self._proc_count = 0
        self._top_apps = []

        self._cpu_hist = [0] * HISTORY_LEN
        self._ram_hist = [0] * HISTORY_LEN
        self._gpu_hist = [0] * HISTORY_LEN

        self._prev_net = None
        self._prev_disk = None
        self._prev_io_ts = None
        self._proc_cpu_cache = {}
        self._tick_count = 0
        self._updated_epoch = 0

    def start(self):
        if psutil is not None:
            try:
                psutil.cpu_percent(interval=None)
            except Exception:
                pass
        threading.Thread(target=self._loop, daemon=True, name="pc-monitor").start()

    def stop(self):
        self._stop_event.set()

    def _loop(self):
        while not self._stop_event.is_set():
            try:
                self._sample_once()
            except Exception:
                pass
            self._stop_event.wait(POLL_INTERVAL_SEC)

    def _sample_memory_fallback(self):
        if os.name == "nt":
            try:
                mem = MEMORYSTATUSEX()
                mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                    tot = mem.ullTotalPhys / (1024.0 ** 3)
                    avail = mem.ullAvailPhys / (1024.0 ** 3)
                    used = max(0.0, tot - avail)
                    return float(mem.dwMemoryLoad), round(used, 1), round(tot, 1), round(avail, 1)
            except Exception:
                pass
        return 0.0, 0.0, 0.0, 0.0

    def _collect_top_apps(self, logical_cpus):
        if psutil is None:
            return 0, []
        grouped = {}
        count = 0
        now_pids = set()
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            count += 1
            try:
                pid = p.info["pid"]
                if pid == 0:
                    continue
                raw_name = p.info.get("name") or ""
                if not raw_name or raw_name.lower() in ("system idle process", "system", "registry", "memory compression"):
                    continue
                now_pids.add(pid)
                mi = p.info.get("memory_info")
                rss_mb = (mi.rss / (1024.0 * 1024.0)) if mi else 0.0

                cpu_val = 0.0
                cached = self._proc_cpu_cache.get(pid)
                if cached is not None:
                    try:
                        cpu_val = cached.cpu_percent(interval=None) / float(max(1, logical_cpus))
                    except Exception:
                        cpu_val = 0.0
                else:
                    try:
                        p.cpu_percent(interval=None)
                        self._proc_cpu_cache[pid] = p
                    except Exception:
                        pass

                app_label = _pretty_app_name(raw_name)
                entry = grouped.get(app_label)
                if entry is None:
                    grouped[app_label] = {
                        "name": app_label,
                        "ramMB": rss_mb,
                        "cpuPct": cpu_val,
                        "procs": 1,
                    }
                else:
                    entry["ramMB"] += rss_mb
                    entry["cpuPct"] += cpu_val
                    entry["procs"] += 1
            except Exception:
                continue

        for dead in list(self._proc_cpu_cache.keys()):
            if dead not in now_pids:
                self._proc_cpu_cache.pop(dead, None)

        apps = list(grouped.values())
        apps.sort(key=lambda x: (x["cpuPct"] * 35.0 + x["ramMB"]), reverse=True)
        top = []
        for a in apps[:6]:
            top.append({
                "name": a["name"],
                "ramMB": int(round(a["ramMB"])),
                "cpuPct": round(min(100.0, a["cpuPct"]), 1),
                "procs": a["procs"],
            })
        return count, top

    def _sample_once(self):
        now = time.time()
        self._tick_count += 1

        cpu_pct = 0.0
        cpu_freq = 0.0
        if psutil is not None:
            try:
                cpu_pct = float(psutil.cpu_percent(interval=0.25 if self._tick_count == 1 else None))
            except Exception:
                cpu_pct = 0.0
            try:
                f = psutil.cpu_freq()
                if f and f.current:
                    cpu_freq = round(f.current / 1000.0, 2)
            except Exception:
                pass
            try:
                vm = psutil.virtual_memory()
                ram_pct = float(vm.percent)
                ram_tot = round(vm.total / (1024.0 ** 3), 1)
                ram_avail = round(vm.available / (1024.0 ** 3), 1)
                ram_used = round((vm.total - vm.available) / (1024.0 ** 3), 1)
            except Exception:
                ram_pct, ram_used, ram_tot, ram_avail = self._sample_memory_fallback()
        else:
            ram_pct, ram_used, ram_tot, ram_avail = self._sample_memory_fallback()

        net_down_kbps = 0.0
        net_up_kbps = 0.0
        disk_read_mbs = 0.0
        disk_write_mbs = 0.0
        if psutil is not None:
            try:
                net_now = psutil.net_io_counters()
                disk_now = psutil.disk_io_counters()
                if self._prev_io_ts is not None:
                    dt = max(0.5, now - self._prev_io_ts)
                    if net_now and self._prev_net:
                        net_down_kbps = max(0.0, (net_now.bytes_recv - self._prev_net.bytes_recv) / 1024.0 / dt)
                        net_up_kbps = max(0.0, (net_now.bytes_sent - self._prev_net.bytes_sent) / 1024.0 / dt)
                    if disk_now and self._prev_disk:
                        disk_read_mbs = max(0.0, (disk_now.read_bytes - self._prev_disk.read_bytes) / (1024.0 * 1024.0) / dt)
                        disk_write_mbs = max(0.0, (disk_now.write_bytes - self._prev_disk.write_bytes) / (1024.0 * 1024.0) / dt)
                self._prev_net = net_now
                self._prev_disk = disk_now
                self._prev_io_ts = now
            except Exception:
                pass

        gpu_data = None
        if self._tick_count == 1 or (self._tick_count % GPU_POLL_EVERY == 0):
            gpu_data = _query_nvidia_gpu()

        drives_data = None
        if self._tick_count == 1 or (self._tick_count % DISK_POLL_EVERY == 0):
            drives_data = _scan_local_drives()

        fg_proc, fg_title = _get_foreground_window()
        fg_app = _pretty_app_name(fg_proc) if fg_proc else ""
        idle_sec = _get_idle_seconds()
        uptime_sec = _get_uptime_seconds()
        proc_count, top_apps = self._collect_top_apps(self._cpu_threads)

        with self._lock:
            self._cpu_pct = round(cpu_pct, 1)
            self._cpu_freq_ghz = cpu_freq
            self._ram_pct = round(ram_pct, 1)
            self._ram_used_gb = ram_used
            self._ram_total_gb = ram_tot
            self._ram_avail_gb = ram_avail

            if gpu_data is not None:
                self._gpu = gpu_data
            if drives_data is not None:
                self._drives = drives_data

            self._net_down_kbps = round(net_down_kbps, 1)
            self._net_up_kbps = round(net_up_kbps, 1)
            self._disk_read_mbs = round(disk_read_mbs, 2)
            self._disk_write_mbs = round(disk_write_mbs, 2)

            self._fg_app = fg_app
            self._fg_title = fg_title
            self._idle_sec = idle_sec
            self._uptime_sec = uptime_sec
            self._proc_count = proc_count
            self._top_apps = top_apps

            self._cpu_hist = (self._cpu_hist + [int(round(self._cpu_pct))])[-HISTORY_LEN:]
            self._ram_hist = (self._ram_hist + [int(round(self._ram_pct))])[-HISTORY_LEN:]
            self._gpu_hist = (self._gpu_hist + [int(self._gpu.get("percent", 0))])[-HISTORY_LEN:]
            self._updated_epoch = int(now)

    def refresh_now(self):
        self._tick_count = 0
        self._sample_once()
        return self.get_snapshot()

    def get_snapshot(self):
        with self._lock:
            return {
                "ok": True,
                "psutilAvailable": psutil is not None,
                "nowEpoch": int(time.time()),
                "updatedEpoch": self._updated_epoch,
                "hostname": self._hostname,
                "cpu": {
                    "brand": self._cpu_brand,
                    "threads": self._cpu_threads,
                    "percent": self._cpu_pct,
                    "freqGhz": self._cpu_freq_ghz,
                    "history": list(self._cpu_hist),
                },
                "ram": {
                    "percent": self._ram_pct,
                    "usedGB": self._ram_used_gb,
                    "totalGB": self._ram_total_gb,
                    "availGB": self._ram_avail_gb,
                    "history": list(self._ram_hist),
                },
                "gpu": dict(self._gpu, history=list(self._gpu_hist)),
                "drives": list(self._drives),
                "io": {
                    "diskReadMBs": self._disk_read_mbs,
                    "diskWriteMBs": self._disk_write_mbs,
                    "netDownKBs": self._net_down_kbps,
                    "netUpKBs": self._net_up_kbps,
                },
                "activity": {
                    "fgApp": self._fg_app,
                    "fgTitle": self._fg_title,
                    "idleSec": self._idle_sec,
                    "isIdle": self._idle_sec >= 180,
                    "uptimeSec": self._uptime_sec,
                    "procCount": self._proc_count,
                    "topApps": list(self._top_apps),
                },
            }
