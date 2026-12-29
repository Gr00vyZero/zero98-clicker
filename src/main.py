#!/usr/bin/env python3
"""
Auto Clicker: the CardputerZero becomes a USB keyboard and mouse for a computer
and clicks (or holds) any key, key combo or mouse button on a timer.

Plug into the computer with the right-hand USB-C port, side switch on Slave.

Keys
  ; .  (or Up/Down)       pick a setting
  , /  (or Left/Right)    change it (hold to change faster)
  OK                      on Key: press the key or combo to use; elsewhere: start
  Space                   start / stop
  ESC                     stop, or quit
"""
import fcntl
import glob
import json
import os
import select
import signal
import struct
import subprocess
import sys
import threading
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HELPER = "/usr/lib/clicker/helper"
W, H = 320, 170
FB_PATHS = [os.environ.get("LV_LINUX_FBDEV_DEVICE"),
            os.environ.get("APPLAUNCH_LINUX_FBDEV_DEVICE"), "/dev/fb_lcd", "/dev/fb0"]
KBD_PATHS = [os.environ.get("LV_LINUX_KEYBOARD_DEVICE"),
             os.environ.get("APPLAUNCH_LINUX_KEYBOARD_DEVICE"),
             "/dev/input/cardputer-zero-internal"]
UNDER_GH0ST = "GH0ST_SHELL_FD" in os.environ
CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
CONFIG = os.path.join(CONFIG_HOME, "clicker", "settings.json")
OLD_CONFIG = os.path.join(CONFIG_HOME, "clicker.json")     # where 1.0 kept it

# Linux key codes we use for the app's own controls
KEY_ESC, KEY_ENTER, KEY_SPACE, KEY_KPENTER = 1, 28, 57, 96
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT = 103, 108, 105, 106
KEY_SEMICOLON, KEY_DOT, KEY_COMMA, KEY_SLASH = 39, 52, 51, 53
UP_KEYS, DOWN_KEYS = (KEY_UP, KEY_SEMICOLON), (KEY_DOWN, KEY_DOT)
LEFT_KEYS, RIGHT_KEYS = (KEY_LEFT, KEY_COMMA), (KEY_RIGHT, KEY_SLASH)
OK_KEYS = (KEY_ENTER, KEY_KPENTER)

EV_KEY, EVIOCGRAB = 1, 0x40044590
EVENT = struct.Struct("llHHi")

# Linux key code -> (USB HID usage, label)
KEYS = {}
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    code = [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50,
            49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44][i]
    KEYS[code] = (4 + i, ch.upper())
for i, ch in enumerate("1234567890"):
    KEYS[2 + i] = (30 + i, ch)
KEYS.update({
    28: (40, "Enter"), 1: (41, "Esc"), 14: (42, "Backspace"), 15: (43, "Tab"),
    57: (44, "Space"), 12: (45, "-"), 13: (46, "="), 26: (47, "["), 27: (48, "]"),
    43: (49, "\\"), 39: (51, ";"), 40: (52, "'"), 41: (53, "`"), 51: (54, ","),
    52: (55, "."), 53: (56, "/"), 58: (57, "Caps Lock"), 99: (70, "Print Screen"),
    70: (71, "Scroll Lock"), 119: (72, "Pause"), 110: (73, "Insert"), 102: (74, "Home"),
    104: (75, "Page Up"), 111: (76, "Delete"), 107: (77, "End"), 109: (78, "Page Down"),
    106: (79, "Right"), 105: (80, "Left"), 108: (81, "Down"), 103: (82, "Up"),
})
for i in range(10):
    KEYS[59 + i] = (58 + i, f"F{i + 1}")
KEYS[87], KEYS[88] = (68, "F11"), (69, "F12")

# Linux modifier code -> (HID modifier bit, label)
MODS = {29: (0x01, "Ctrl"), 42: (0x02, "Shift"), 56: (0x04, "Alt"), 125: (0x08, "Win"),
        97: (0x10, "Ctrl"), 54: (0x20, "Shift"), 100: (0x40, "Alt"), 126: (0x80, "Win")}
MOD_ORDER = [(0x11, "Ctrl"), (0x44, "Alt"), (0x22, "Shift"), (0x88, "Win")]

BUTTONS = [("Left", 1), ("Right", 2), ("Middle", 4), ("Back", 8), ("Forward", 16)]

BG, PANEL, SEL = (17, 17, 20), (40, 40, 46), (34, 44, 62)
MUTED, DIM, TEXT = (140, 140, 150), (80, 80, 88), (235, 235, 240)
BLUE, GREEN, AMBER, RED = (90, 160, 255), (90, 210, 130), (255, 190, 60), (240, 90, 80)


def first_existing(paths):
    return next((p for p in paths if p and os.path.exists(p)), None)


def key_label(mods, usage_code):
    parts = [name for bits, name in MOD_ORDER if mods & bits]
    if usage_code is not None:
        parts.append(KEYS[usage_code][1])
    return "+".join(parts) or "?"


def fmt_ms(ms):
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:g} s"


def ms_step(v):
    for limit, step in ((100, 5), (200, 10), (1000, 50), (2000, 100), (10000, 500)):
        if v < limit:
            return step
    return 1000


# ------------------------------------------------------------ screen, keys
class Screen:
    def __init__(self):
        self.fb = open(first_existing(FB_PATHS), "r+b", buffering=0)

    def show(self, img):
        a = np.asarray(img.convert("RGB"), dtype=np.uint16)
        px = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
        self.fb.seek(0)
        self.fb.write(px.astype("<u2").tobytes())

    def close(self):
        try:
            self.show(Image.new("RGB", (W, H)))
        finally:
            self.fb.close()


class Keyboard:
    def __init__(self):
        path = first_existing(KBD_PATHS) or sorted(glob.glob("/dev/input/event*"))[0]
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.grabbed = False
        if not UNDER_GH0ST:
            try:
                fcntl.ioctl(self.fd, EVIOCGRAB, 1)
                self.grabbed = True
            except OSError:
                pass

    def read(self, timeout):
        """[(code, value)]: value 1 = press, 0 = release, 2 = auto-repeat."""
        if not select.select([self.fd], [], [], max(0, timeout))[0]:
            return []
        try:
            data = os.read(self.fd, EVENT.size * 64)
        except BlockingIOError:
            return []
        out = []
        for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
            _, _, typ, code, value = EVENT.unpack_from(data, i)
            if typ == EV_KEY:
                out.append((code, value))
        return out

    def close(self):
        if self.grabbed:
            try:
                fcntl.ioctl(self.fd, EVIOCGRAB, 0)
            except OSError:
                pass
        os.close(self.fd)


# ---------------------------------------------------------------- the link
class Link:
    """The root helper that is the USB keyboard and mouse."""

    def __init__(self):
        self.proc, self.error, self.lock = None, None, threading.Lock()

    def open(self):
        try:
            self.proc = subprocess.Popen(["sudo", HELPER, "hold"], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            self.error = str(e)[:50]
            return False
        fd = self.proc.stdout.fileno()
        if not select.select([fd], [], [], 120)[0]:
            self.error = "Helper didn't answer"
            self.close()
            return False
        line = self.proc.stdout.readline().decode().strip()
        if line == "ready":
            return True
        if line.startswith("error "):
            msg = line[6:]
            self.error = {"port busy": "USB port in use by another app",
                          "no usb device port": "No USB device port found"}.get(msg, msg)
        else:
            err = self.proc.stderr.read().decode().lower()
            if "password" in err or "terminal" in err or "not allowed" in err:
                self.error = ("Needs root - allow it in Settings > Apps" if UNDER_GH0ST
                              else "sudo didn't start the USB helper - try again")
            else:
                self.error = "Helper failed to start"
        self.close()
        return False

    def send(self, line):
        with self.lock:
            if not self.proc:
                return
            try:
                self.proc.stdin.write(line.encode() + b"\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError):
                self.error = "USB helper stopped"
                self.proc = None

    def close(self):
        """Closing the pipe makes the helper release everything and unplug."""
        p, self.proc = self.proc, None
        if p:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()


def usb_state():
    for p in glob.glob("/sys/class/udc/*/state"):
        try:
            with open(p) as f:
                return f.read().strip()
        except OSError:
            pass
    return None


# ----------------------------------------------------------------- clicker
class Clicker(threading.Thread):
    """Times the presses on its own thread so screen redraws can't delay them."""

    def __init__(self, link, settings):
        super().__init__(daemon=True)
        self.link, self.s = link, dict(settings)
        self.stop_event = threading.Event()
        self.count, self.phase, self.countdown = 0, "waiting", 0

    def press(self, down):
        s = self.s
        if s["type"] == "mouse":
            self.link.send(f"m {BUTTONS[s['button']][1] if down else 0}")
        else:
            usage = KEYS[s["key"]][0] if (down and s["key"] is not None) else 0
            self.link.send(f"k {s['mods'] if down else 0} {usage}")

    def run(self):
        s, stop = self.s, self.stop_event
        for left in range(s["delay"], 0, -1):
            self.countdown = left
            if stop.wait(1):
                return
        self.countdown = 0
        try:
            if s["mode"] == "hold":
                self.phase = "holding"
                self.press(True)
                stop.wait()
                return
            self.phase = "clicking"
            interval, held = s["interval"] / 1000, s["press"] / 1000
            start = time.monotonic()
            n = 0
            while not stop.is_set():
                t = start + n * interval
                if stop.wait(max(0, t - time.monotonic())):
                    break
                self.press(True)
                stop.wait(max(0, t + held - time.monotonic()))
                self.press(False)
                n += 1
                self.count = n
                if time.monotonic() - (start + n * interval) > 1:   # fell far behind:
                    start = time.monotonic() - n * interval          # don't burst to catch up
        finally:
            self.link.send("x")

    def stop(self):
        self.stop_event.set()
        self.join(timeout=2)


# ---------------------------------------------------------------------- UI
def load_font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in ("/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/dejavu/"):
        if os.path.exists(d + name):
            return ImageFont.truetype(d + name, size)
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


F_SMALL, F_ROW = load_font(12), load_font(13)
F_LABEL, F_HEAD, F_BIG = load_font(14, True), load_font(20, True), load_font(40, True)


def centered(d, y, text, font, fill):
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    d.text(((W - (r - l)) // 2 - l, y - t), text, font=font, fill=fill)


def header(d, usb, link_error):
    d.text((12, 9), "AUTO CLICKER", font=F_LABEL, fill=TEXT)
    if link_error:
        pill, color = "USB OFF", RED
    elif usb == "configured":
        pill, color = "CONNECTED", GREEN
    else:
        pill, color = "PLUG IN", AMBER
    pw = d.textbbox((0, 0), pill, font=F_LABEL)[2] + 20
    d.rounded_rectangle((W - 12 - pw, 6, W - 12, 28), radius=11, fill=color)
    d.text((W - 12 - pw + 10, 9), pill, font=F_LABEL, fill=BG)


ROWS = ["type", "target", "mode", "interval", "press", "delay"]


def row_text(s, row, capturing):
    hold = s["mode"] == "hold"
    if row == "type":
        return "Type", "Keyboard" if s["type"] == "key" else "Mouse", True
    if row == "target":
        if s["type"] == "mouse":
            return "Button", BUTTONS[s["button"]][0], True
        if capturing:
            return "Key", "press a key or combo\u2026", True
        return "Key", key_label(s["mods"], s["key"]), True
    if row == "mode":
        return "Mode", "Hold down" if hold else "Click", True
    if row == "interval":
        return "Every", f"{fmt_ms(s['interval'])}  ({1000 / s['interval']:.3g}/s)", not hold
    if row == "press":
        return "Press for", fmt_ms(s["press"]), not hold
    return "Start after", f"{s['delay']} s" if s["delay"] else "no delay", True


def render_settings(s, sel, capturing, usb, error):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    header(d, usb, error)
    y = 35
    for i, row in enumerate(ROWS):
        label, value, active = row_text(s, row, capturing and row == "target")
        if i == sel:
            d.rounded_rectangle((8, y - 2, W - 8, y + 16), radius=5, fill=SEL)
        color = TEXT if active else DIM
        d.text((16, y), label, font=F_ROW, fill=MUTED if active else DIM)
        vcol = AMBER if (capturing and row == "target") else (BLUE if i == sel and active else color)
        arrows = i == sel and active and not capturing and not (row == "target" and s["type"] == "key")
        right = W - (30 if arrows else 16)
        vw = d.textbbox((0, 0), value, font=F_ROW)[2]
        d.text((right - vw, y), value, font=F_ROW, fill=vcol)
        if arrows:
            d.text((right - vw - 14, y), "\u2039", font=F_ROW, fill=MUTED)
            d.text((right + 6, y), "\u203a", font=F_ROW, fill=MUTED)
        y += 18
    if error:
        centered(d, 143, error[:52], F_SMALL, RED)
    elif capturing:
        centered(d, 155, "Press a key (hold Ctrl/Alt/Shift for combos)", F_SMALL, MUTED)
    else:
        hint = "OK choose key   Space start   ESC quit" if (
            ROWS[sel] == "target" and s["type"] == "key") else "\u2191\u2193 pick  \u2190\u2192 change  Space start  ESC quit"
        centered(d, 155, hint, F_SMALL, MUTED)
    return img


def render_running(s, clicker, usb, error):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    header(d, usb, error)
    target = (BUTTONS[s["button"]][0] + " click" if s["type"] == "mouse"
              else key_label(s["mods"], s["key"]))
    if clicker.countdown:
        centered(d, 40, "Starting in", F_HEAD, AMBER)
        centered(d, 68, str(clicker.countdown), F_BIG, TEXT)
        centered(d, 120, "Put the pointer where you want it", F_SMALL, MUTED)
    elif clicker.phase == "holding":
        centered(d, 40, "Holding", F_HEAD, GREEN)
        centered(d, 70, target, F_BIG, TEXT)
    else:
        centered(d, 40, "Clicking", F_HEAD, GREEN)
        centered(d, 68, f"{clicker.count:,}", F_BIG, TEXT)
        centered(d, 118, f"{target} every {fmt_ms(s['interval'])}, held {fmt_ms(s['press'])}",
                 F_SMALL, MUTED)
    if usb != "configured" and not error:
        centered(d, 136, "Not connected: right USB-C, switch on Slave", F_SMALL, AMBER)
    if error:
        centered(d, 136, error[:52], F_SMALL, RED)
    centered(d, 155, "Space, OK or ESC to stop", F_SMALL, MUTED)
    return img


# ------------------------------------------------------------------- app
DEFAULTS = {"type": "mouse", "button": 0, "mods": 0, "key": 57,
            "mode": "click", "interval": 100, "press": 20, "delay": 3}


def load_settings():
    s = dict(DEFAULTS)
    path = CONFIG if os.path.exists(CONFIG) else OLD_CONFIG
    try:
        with open(path) as f:
            s.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    if s["key"] is not None and s["key"] not in KEYS:
        s["key"] = 57
    return s


def save_settings(s):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, "w") as f:
            json.dump(s, f)
    except OSError:
        pass


def adjust(s, row, direction):
    if row == "type":
        s["type"] = "mouse" if s["type"] == "key" else "key"
    elif row == "target" and s["type"] == "mouse":
        s["button"] = (s["button"] + direction) % len(BUTTONS)
    elif row == "mode":
        s["mode"] = "hold" if s["mode"] == "click" else "click"
    elif row == "interval" and s["mode"] == "click":
        v = s["interval"]
        v = v + ms_step(v) if direction > 0 else v - ms_step(v - 1)
        s["interval"] = max(10, min(60000, v))
        s["press"] = min(s["press"], s["interval"] - 5)
    elif row == "press" and s["mode"] == "click":
        v = s["press"]
        v = v + ms_step(v) if direction > 0 else v - ms_step(v - 1)
        s["press"] = max(5, min(s["interval"] - 5, 10000, v))
    elif row == "delay":
        s["delay"] = max(0, min(10, s["delay"] + direction))


def run(screen, kb):
    s = load_settings()
    link = Link()
    screen.show(render_settings(s, 0, False, None, "Starting USB - enter password if asked"))
    link.open()
    sel, capturing, clicker = 0, False, None
    held_mods, cap_mods, cap_used = set(), 0, False
    usb = usb_state()
    last_draw = 0.0

    def draw():
        if clicker:
            screen.show(render_running(s, clicker, usb, link.error))
        else:
            screen.show(render_settings(s, sel, capturing, usb, link.error))

    draw()
    try:
        while True:
            events = kb.read(0.25)
            redraw = False
            for code, value in events:
                if capturing:                      # choosing a key: the next key wins
                    if code in MODS:
                        if value == 1:
                            held_mods.add(code)
                            cap_mods |= MODS[code][0]
                        elif value == 0:
                            held_mods.discard(code)
                            if not held_mods and cap_mods and not cap_used:
                                s["mods"], s["key"], capturing = cap_mods, None, False
                        redraw = True
                    elif value == 1:
                        if code in KEYS:
                            s["mods"], s["key"] = cap_mods, code
                            capturing, cap_used = False, True
                        else:
                            link.error = "That key can't be sent over USB"
                        redraw = True
                    continue
                if value == 0:
                    continue
                if clicker:
                    if value == 1 and code in (KEY_SPACE, KEY_ESC) + OK_KEYS:
                        clicker.stop()
                        clicker = None
                        redraw = True
                    continue
                if value == 2 and code not in LEFT_KEYS + RIGHT_KEYS:
                    continue
                link.error = None if link.proc else link.error
                if code == KEY_ESC:
                    return
                if code in UP_KEYS:
                    sel = (sel - 1) % len(ROWS)
                elif code in DOWN_KEYS:
                    sel = (sel + 1) % len(ROWS)
                elif code in LEFT_KEYS + RIGHT_KEYS:
                    adjust(s, ROWS[sel], 1 if code in RIGHT_KEYS else -1)
                    save_settings(s)
                elif code in OK_KEYS and ROWS[sel] == "target" and s["type"] == "key":
                    capturing, cap_mods, cap_used, held_mods = True, 0, False, set()
                elif code in OK_KEYS + (KEY_SPACE,):
                    if not link.proc:
                        screen.show(render_settings(s, sel, False, usb, "Starting USB..."))
                        link.error = None
                        if not link.open():
                            draw()
                            continue
                    save_settings(s)
                    clicker = Clicker(link, s)
                    clicker.start()
                redraw = True
            state = usb_state()
            if state != usb:
                usb, redraw = state, True
            now = time.monotonic()
            if clicker and now - last_draw > 0.25:
                redraw = True
            if redraw:
                if not capturing:
                    save_settings(s)
                draw()
                last_draw = now
    finally:
        if clicker:
            clicker.stop()
        link.close()


def preview(prefix):
    s = dict(DEFAULTS)
    render_settings(s, 3, False, "configured", None).save(prefix + "settings.png")
    s2 = dict(s, type="key", mods=0x01, key=46, mode="click")
    render_settings(s2, 1, False, "not attached", None).save(prefix + "key.png")
    render_settings(s2, 1, True, "configured", None).save(prefix + "capture.png")
    s3 = dict(s, mode="hold")
    render_settings(s3, 2, False, "configured", None).save(prefix + "hold.png")
    c = Clicker(None, s)
    c.count, c.phase = 1234, "clicking"
    render_running(s, c, "configured", None).save(prefix + "running.png")
    c.countdown = 3
    render_running(s, c, "configured", None).save(prefix + "countdown.png")


def main(argv):
    if "--preview" in argv:
        preview(argv[argv.index("--preview") + 1])
        return
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    screen, kb = Screen(), Keyboard()
    try:
        run(screen, kb)
    finally:
        kb.close()
        screen.close()


if __name__ == "__main__":
    main(sys.argv[1:])
