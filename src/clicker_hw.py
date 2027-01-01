"""Zero98 Clicker's USB side: key tables, the root helper that is the USB keyboard and
mouse, and the thread that times the clicks."""
import glob
import os
import select
import subprocess
import threading
import time

import keymap

HELPER = "/usr/lib/zero98-clicker/helper"
UNDER_GH0ST = "GH0ST_SHELL_FD" in os.environ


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


# What a character is on a US keyboard: (HID usage, needs Shift). The Cardputer's Sym layer
# sends its own key codes for symbols (Sym+A arrives as 79, meaning ';'), so a captured
# symbol goes through the device's keymap to its character, and from there to USB.
CHAR_HID = {" ": (44, False)}
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    CHAR_HID[ch], CHAR_HID[ch.upper()] = (4 + i, False), (4 + i, True)
for i, (ch, sh) in enumerate(zip("1234567890", "!@#$%^&*()")):
    CHAR_HID[ch], CHAR_HID[sh] = (30 + i, False), (30 + i, True)
for usage, ch, sh in ((45, "-", "_"), (46, "=", "+"), (47, "[", "{"), (48, "]", "}"), (49, "\\", "|"),
                      (51, ";", ":"), (52, "'", '"'), (53, "`", "~"), (54, ",", "<"), (55, ".", ">"), (56, "/", "?")):
    CHAR_HID[ch], CHAR_HID[sh] = (usage, False), (usage, True)
SHIFT_BIT = 0x02


def hid_for(code):
    """(HID usage, needs Shift, label) for a key code from the Cardputer, or None."""
    if code in keymap.SYM:                              # the Cardputer's symbol layer first
        ch = keymap.SYM[code]
        if ch in CHAR_HID:
            usage, shift = CHAR_HID[ch]
            return usage, shift, ch
        return None
    if code in KEYS:
        usage, label = KEYS[code]
        return usage, False, label
    return None


def key_label(mods, code):
    parts = [name for bits, name in MOD_ORDER if mods & bits]
    if code is not None:
        h = hid_for(code)
        parts.append(h[2] if h else f"#{code}")
    return "+".join(parts) or "?"


def fmt_ms(ms):
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:g} s"


def ms_step(v):
    for limit, step in ((100, 5), (200, 10), (1000, 50), (2000, 100), (10000, 500)):
        if v < limit:
            return step
    return 1000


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
            h = hid_for(s["key"]) if (down and s["key"] is not None) else None
            usage = h[0] if h else 0
            mods = (s["mods"] | (SHIFT_BIT if h and h[1] else 0)) if down else 0
            self.link.send(f"k {mods} {usage}")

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
        if self.is_alive():
            self.join(timeout=2)


