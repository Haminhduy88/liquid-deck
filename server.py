import ctypes
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from pc_monitor import PCMonitor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
START_TIME = time.time()
PC_MONITOR = PCMonitor()

# Chặn dò mã PIN: sai quá số lần cho phép thì thiết bị đó phải chờ
PIN_MIN_LENGTH = 4
PIN_MAX_LENGTH = 12
PIN_MAX_FAILS = 10
PIN_LOCK_SECONDS = 60
PIN_FAILS = {}
PIN_LOCK = threading.Lock()

# Windows virtual-key codes for zero-dependency hotkey & media control
VK_MAP = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "super": 0x5B,
    "meta": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pgup": 0x21,
    "pgdn": 0x22,
    "plus": 0xBB,
    "equal": 0xBB,
    "minus": 0xBD,
    "period": 0xBE,
    "comma": 0xBC,
    "slash": 0xBF,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
    "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "vol_mute": 0xAD,
    "vol_down": 0xAE,
    "vol_up": 0xAF,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "media_stop": 0xB2,
    "media_play_pause": 0xB3,
}

MEDIA_KEYS = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "prev": 0xB1,
    "stop": 0xB2,
    "vol_up": 0xAF,
    "vol_down": 0xAE,
    "mute": 0xAD,
}

SYSTEM_COMMANDS = {
    "lock": lambda: ctypes.windll.user32.LockWorkStation() if os.name == "nt" else None,
    "task_manager": lambda: subprocess.Popen("taskmgr.exe", shell=True),
    "explorer": lambda: subprocess.Popen("explorer.exe", shell=True),
    "settings": lambda: subprocess.Popen("start ms-settings:", shell=True),
    "calculator": lambda: subprocess.Popen("calc.exe", shell=True),
    "notepad": lambda: subprocess.Popen("notepad.exe", shell=True),
    "terminal": lambda: subprocess.Popen("cmd.exe", shell=True),
    "snip": lambda: send_hotkey("win+shift+s"),
    "desktop": lambda: send_hotkey("win+d"),
    "emoji": lambda: send_hotkey("win+period"),
    "clipboard": lambda: send_hotkey("win+v"),
    "task_view": lambda: send_hotkey("win+tab"),
    "run_dialog": lambda: send_hotkey("win+r"),
    "device_manager": lambda: subprocess.Popen("devmgmt.msc", shell=True),
    "sound_settings": lambda: subprocess.Popen("start ms-settings:sound", shell=True),
    "network_settings": lambda: subprocess.Popen("start ms-settings:network", shell=True),
    "downloads": lambda: open_folder(os.path.join(os.path.expanduser("~"), "Downloads")),
    "documents": lambda: open_folder(os.path.join(os.path.expanduser("~"), "Documents")),
}


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(data):
    tmp_path = CONFIG_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, CONFIG_PATH)


def is_valid_pin(pin):
    return pin.isascii() and pin.isdigit() and PIN_MIN_LENGTH <= len(pin) <= PIN_MAX_LENGTH


def ensure_pin(cfg):
    """Chưa có mã PIN hợp lệ thì tự tạo mã 6 số và lưu vào config.json."""
    pin = str(cfg.get("pin", "")).strip()
    if is_valid_pin(pin):
        return pin
    pin = "%06d" % secrets.randbelow(1000000)
    cfg["pin"] = pin
    save_config(cfg)
    return pin


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def key_code_for_token(token):
    t = token.strip().lower()
    if t in VK_MAP:
        return VK_MAP[t]
    if len(t) == 1:
        ch = t.upper()
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return ord(ch)
    return None


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT_UNION(ctypes.Union):
    # padding cho đủ kích thước MOUSEINPUT, sai kích thước là Windows từ chối
    _fields_ = [("ki", KEYBDINPUT), ("padding", ctypes.c_ubyte * (32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 24))]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", INPUT_UNION)]


HOTKEY_LOCK = threading.Lock()
EXTENDED_VKS = (0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3, 0x5B, 0x25, 0x26, 0x27, 0x28, 0x2E, 0x24, 0x23, 0x21, 0x22)


def send_key_events(events):
    """Gửi cả cụm nhấn + nhả trong một lần SendInput.

    Gửi rời từng phím thì có lúc phím Win/Ctrl đã nhấn mà lệnh nhả bị Windows
    chặn (cửa sổ quyền admin vừa bật lên), làm bàn phím máy tính bị kẹt.
    """
    arr = (INPUT * len(events))()
    for i, (vk, key_up) in enumerate(events):
        arr[i].type = 1
        arr[i].union.ki.wVk = vk
        arr[i].union.ki.dwFlags = (0x0002 if key_up else 0) | (0x0001 if vk in EXTENDED_VKS else 0)
    return ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def press_keys(vks):
    if not vks:
        return
    with HOTKEY_LOCK:
        downs = [(vk, False) for vk in vks]
        ups = [(vk, True) for vk in reversed(vks)]
        sent = send_key_events(downs + ups)
        # Lưới an toàn: phím nào vẫn còn bị giữ thì nhả lại
        for _ in range(10):
            time.sleep(0.03)
            stuck = [vk for vk in vks if ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000]
            if not stuck:
                break
            send_key_events([(vk, True) for vk in reversed(stuck)])
        if sent != len(downs) + len(ups):
            raise RuntimeError("Windows đang chặn phím tắt (có cửa sổ quyền admin ở trên cùng)")


def send_hotkey(combo):
    if os.name != "nt":
        print("[SIMULATE] Hotkey:", combo)
        return
    parts = [p for p in combo.replace(" ", "").split("+") if p]
    vks = []
    for p in parts:
        vk = key_code_for_token(p)
        if vk is not None:
            vks.append(vk)
    press_keys(vks)


def send_media(action_name, steps=1):
    vk = MEDIA_KEYS.get(action_name)
    if vk is None:
        raise ValueError("Unknown media action: " + str(action_name))
    if os.name != "nt":
        print("[SIMULATE] Media:", action_name)
        return
    for _ in range(max(1, int(steps))):
        press_keys([vk])


def open_folder(path):
    expanded = os.path.expandvars(os.path.expanduser(path))
    if os.name == "nt":
        os.startfile(expanded)
    else:
        print("[SIMULATE] Open folder:", expanded)


def launch_app(target):
    expanded = os.path.expandvars(os.path.expanduser(target))
    if os.name == "nt":
        try:
            os.startfile(expanded)
        except Exception:
            subprocess.Popen(expanded, shell=True)
    else:
        print("[SIMULATE] Launch app:", expanded)


def execute_action(payload):
    action_type = str(payload.get("type", "")).strip().lower()
    value = str(payload.get("value", "")).strip()
    label = str(payload.get("label", action_type))

    if action_type == "url":
        if not value.startswith(("http://", "https://")):
            value = "https://" + value
        webbrowser.open(value)
        return "Đã mở: " + label

    if action_type == "app":
        launch_app(value)
        return "Đã chạy: " + label

    if action_type == "folder":
        open_folder(value)
        return "Đã mở thư mục: " + label

    if action_type == "hotkey":
        send_hotkey(value)
        return "Đã gửi phím: " + value.upper()

    if action_type == "media":
        steps = 2 if value in ("vol_up", "vol_down") else 1
        send_media(value, steps=steps)
        return "Media: " + label

    if action_type == "system":
        fn = SYSTEM_COMMANDS.get(value)
        if not fn:
            raise ValueError("Lệnh hệ thống không hợp lệ: " + value)
        fn()
        return "Đã thực hiện: " + label

    if action_type == "cmd":
        if os.name == "nt":
            subprocess.Popen(value, shell=True)
        else:
            print("[SIMULATE] CMD:", value)
        return "Đã chạy lệnh: " + label

    raise ValueError("Loại hành động không hỗ trợ: " + action_type)


class LiquidDeckHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def is_localhost(self):
        client_ip = self.client_address[0] if self.client_address else ""
        host = (self.headers.get("Host", "") or "").rsplit(":", 1)[0].strip("[]").lower()
        return client_ip in ("127.0.0.1", "::1") and host in ("localhost", "127.0.0.1", "::1", "")

    def is_same_origin(self):
        # Trang web lạ mở trên cùng máy không được gửi lệnh hay đổi cấu hình
        origin = self.headers.get("Origin")
        if not origin:
            return True
        return urlparse(origin).netloc.lower() == (self.headers.get("Host", "") or "").strip().lower()

    def send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, rel_path, content_type):
        full_path = os.path.join(BASE_DIR, rel_path)
        if not os.path.isfile(full_path):
            self.send_json({"ok": False, "error": "File not found"}, code=404)
            return
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def check_pin(self, payload):
        cfg = load_config()
        required_pin = str(cfg.get("pin", "")).strip()
        if not is_valid_pin(required_pin):
            return False
        provided = str(payload.get("pin", self.headers.get("X-Deck-Pin", ""))).strip()
        client_ip = self.client_address[0]
        now = time.time()
        with PIN_LOCK:
            fails, last = PIN_FAILS.get(client_ip, (0, 0))
            if now - last > PIN_LOCK_SECONDS:
                fails = 0
            if fails >= PIN_MAX_FAILS:
                return False
            if hmac.compare_digest(provided.encode("utf-8"), required_pin.encode("utf-8")):
                PIN_FAILS.pop(client_ip, None)
                return True
            if provided:
                PIN_FAILS[client_ip] = (fails + 1, now)
            return False

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("Payload quá lớn")
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self.send_file("index.html", "text/html; charset=utf-8")
            return

        if path in ("/admin", "/admin.html"):
            if not self.is_localhost():
                self.send_json({"ok": False, "error": "Trang /admin chỉ mở được trên máy tính chạy server (localhost)."}, code=403)
                return
            self.send_file("admin.html", "text/html; charset=utf-8")
            return

        if path == "/api/config":
            cfg = load_config()
            safe_cfg = dict(cfg)
            safe_cfg["pinRequired"] = bool(str(cfg.get("pin", "")).strip())
            safe_cfg.pop("pin", None)
            self.send_json({"ok": True, "config": safe_cfg})
            return

        if path == "/api/admin/config":
            if not self.is_localhost():
                self.send_json({"ok": False, "error": "Chỉ truy cập được từ localhost"}, code=403)
                return
            cfg = load_config()
            self.send_json({"ok": True, "config": cfg})
            return

        if path == "/api/status":
            self.send_json({
                "ok": True,
                "hostname": socket.gethostname(),
                "ip": get_local_ip(),
                "uptimeSec": int(time.time() - START_TIME),
                "os": "windows" if os.name == "nt" else os.name,
            })
            return

        if path == "/api/pc-monitor":
            self.send_json(PC_MONITOR.get_snapshot())
            return

        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return

        self.send_json({"ok": False, "error": "Not found"}, code=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if not self.is_same_origin():
            self.send_json({"ok": False, "error": "Yêu cầu từ trang khác bị chặn"}, code=403)
            return

        try:
            payload = self.read_json_body()
        except Exception as e:
            self.send_json({"ok": False, "error": "JSON không hợp lệ: " + str(e)}, code=400)
            return
        if not isinstance(payload, dict):
            self.send_json({"ok": False, "error": "JSON không hợp lệ"}, code=400)
            return

        if path == "/api/action":
            if not self.check_pin(payload):
                self.send_json({"ok": False, "error": "Sai mã PIN", "pinRequired": True}, code=401)
                return
            try:
                msg = execute_action(payload)
                self.send_json({"ok": True, "message": msg})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, code=400)
            return

        if path == "/api/verify-pin":
            if self.check_pin(payload):
                self.send_json({"ok": True})
            else:
                self.send_json({"ok": False, "error": "Sai mã PIN"}, code=401)
            return

        if path == "/api/admin/config":
            if not self.is_localhost():
                self.send_json({"ok": False, "error": "Chỉ lưu cấu hình được từ máy tính chạy server (localhost)"}, code=403)
                return
            if not is_valid_pin(str(payload.get("pin", "")).strip()):
                self.send_json({"ok": False, "error": "Mã PIN phải là số, từ %d đến %d chữ số" % (PIN_MIN_LENGTH, PIN_MAX_LENGTH)}, code=400)
                return
            try:
                save_config(payload)
                self.send_json({"ok": True, "message": "Đã lưu cấu hình thành công!"})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, code=400)
            return

        self.send_json({"ok": False, "error": "Not found"}, code=404)


def main():
    cfg = load_config()
    port = int(cfg.get("port", 7788))
    pin = ensure_pin(cfg)
    ip = get_local_ip()
    PC_MONITOR.start()
    server = ThreadingHTTPServer(("0.0.0.0", port), LiquidDeckHandler)

    print("=" * 58)
    print("  LIQUIDDECK (FREE EDITION) — SẴN SÀNG KẾT NỐI")
    print("=" * 58)
    print("  1. Mở Safari trên iPad (chung Wi-Fi), nhập địa chỉ:")
    print("     -> http://%s:%d" % (ip, port))
    print("")
    print("  2. Nhập mã PIN trên iPad: %s" % pin)
    print("")
    print("  3. Chỉnh sửa nút bấm & đổi mã PIN trên PC Windows:")
    print("     -> http://localhost:%d/admin" % port)
    print("=" * 58)
    print("  Giữ cửa sổ này mở khi đang dùng. Nhấn Ctrl + C để tắt.")
    print("")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng LiquidDeck.")
        PC_MONITOR.stop()
        server.server_close()


if __name__ == "__main__":
    main()
