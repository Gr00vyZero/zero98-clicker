#!/usr/bin/env python3
"""
Zero98 Clicker: the CardputerZero becomes a USB keyboard and mouse for a computer
and clicks (or holds) any key, key combo or mouse button on a timer.

Plug into the computer with the right-hand USB-C port, side switch on Slave.

  F / X         pick a setting          Z / C   change it (hold to change faster)
  OK            on Key: press the key or combo to use; elsewhere: start
  Space         start / stop            Esc     stop, or quit
  O options  W theme  T screen off  Ctrl+D debug

It keeps clicking behind other apps, with a notice to stop it from anywhere.
"""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clicker_hw as C          # noqa: E402
import win98 as w               # noqa: E402
import zero98 as Z              # noqa: E402
from zero98 import K, UP, DOWN, LEFT, RIGHT, OK   # noqa: E402

w.use_icon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon16.png"))
OLD_CONFIG = os.path.join(Z.CONFIG_HOME, "clicker.json")      # where 1.0 kept it
ROWS = ["type", "target", "mode", "interval", "press", "delay"]


def combo(d, box, value, selected, enabled, role=None):
    """A Win98 drop-down: sunken field, value, arrow button."""
    x0, y0, x1, y1 = box
    w.field(d, box, "window" if enabled else "face")
    b = (x1 - 14, y0 + 2, x1 - 2, y1 - 2)
    d.rectangle(b, fill=w.T["face"])
    w.bevel(d, b, "raised")
    cx, cy = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
    d.polygon([(cx - 3, cy - 1), (cx + 3, cy - 1), (cx, cy + 2)], fill=w.T["text"] if enabled else w.T["gray"])
    vx0, vx1 = x0 + 3, b[0] - 2
    if selected and enabled:
        d.rectangle((vx0, y0 + 3, vx1, y1 - 3), fill=w.T["sel"])
    w.text(d, vx0 + 3, y0 + 2, w.fit(d, value, w.FONT, vx1 - vx0 - 6),
           "sel_text" if (selected and enabled) else (role or ("text" if enabled else "gray")))


class AutoClicker(Z.App):
    APP_ID = "zero98-clicker"
    OLD_IDS = ("clicker",)         # its name before Zero98: settings move over once
    NAME = "Zero98 Clicker"
    DEFAULTS = {"type": "mouse", "button": 0, "mods": 0, "key": 57,
                "mode": "click", "interval": 100, "press": 20, "delay": 3}
    BACKGROUND = True                  # clicking goes on while you use other apps
    FPS, FPS_LOW = 5, 2                # the counter is all that moves
    HELP = [("Settings", None), ("F / X", "Pick a setting"), ("Z / C", "Change it (hold: faster)"),
            ("OK", "On Key: press the key or combo"), ("Space", "Start / stop"),
            ("Running", None), ("Space, OK, Esc", "Stop")]

    def setup(self):
        if not os.path.exists(self.config) and os.path.exists(OLD_CONFIG):      # settings from 1.0
            try:
                import json
                with open(OLD_CONFIG) as f:
                    self.s.update({k: v for k, v in json.load(f).items() if k in self.DEFAULTS})
            except (OSError, ValueError):
                pass
        if self.s["key"] is not None and not C.hid_for(self.s["key"]):
            self.s["key"] = 57
        self.sel, self.capturing, self.clicker = 0, False, None
        self.held_mods, self.cap_mods, self.cap_used = set(), 0, False
        self.usb = C.usb_state()
        self.link = C.Link()
        self.link_job = None
        self._usb_t = 0.0
        self.open_link()

    # -- the USB link, opened on a thread (sudo and the gadget take a while) ------------
    def open_link(self, then=None):
        if self.link_job and self.link_job.is_alive():
            return
        self.link.error = None

        def work():
            ok = self.link.open()
            self.log("USB link " + ("ready" if ok else f"failed: {self.link.error}"))
            if ok and then:
                then()
            self.redraw()
        self.link_job = threading.Thread(target=work, daemon=True, name="clicker-link")
        self.link_job.start()

    def linking(self):
        return self.link_job is not None and self.link_job.is_alive()

    def start(self):
        if self.clicker:
            return
        if not self.link.proc:
            self.open_link(then=self.start)
            return
        self.save()
        self.clicker = C.Clicker(self.link, self.s)
        self.clicker.start()
        self.log(f"started: {self.target_text()}")

    def stop(self):
        if self.clicker:
            self.clicker.stop()
            self.log(f"stopped after {self.clicker.count} clicks")
            self.clicker = None
            self.remove_notice()

    # -- hooks ----------------------------------------------------------------------
    @property
    def grabbing(self):
        return self.capturing                     # choosing a key: every key, Ctrl too, is the answer

    def animated(self):
        return self.clicker is not None or self.linking()

    def on_tick(self, now):
        if now - self._usb_t >= 0.5:
            self._usb_t = now
            st = C.usb_state()
            if st != self.usb:
                self.usb = st
                self.redraw()
        if self.clicker and not self.clicker.is_alive():          # the helper went away mid-run
            self.stop()

    def background_notice(self):
        if self.clicker:
            return ("Zero98 Clicker is clicking", self.target_text(), [("stop", "Stop")], "info")
        return None

    def on_notice_action(self, action, tag="now"):
        if action == "stop":
            self.stop()

    def status_right(self):
        if self.link.error:
            return "USB off", "error"
        if self.linking():
            return "Starting", "warn"
        return ("Connected", "ok") if self.usb == "configured" else ("Plug in", "warn")

    def hw_lines(self):
        c = self.clicker
        return [f"usb {self.usb or 'no port'}  helper {'running' if self.link.proc else 'off'}",
                f"link error: {self.link.error or 'none'}",
                f"target {self.target_text()}  key code {self.s['key']}  mods {self.s['mods']:#04x}",
                f"clicker {c.phase if c else 'idle'}  count {c.count if c else 0}",
                f"helper {'installed' if os.path.exists(C.HELPER) else 'MISSING'}"]

    def debug_lines(self):
        return self.hw_lines()

    def diag_lines(self):
        return self.hw_lines()

    def on_close(self):
        self.stop()
        if self.link_job:
            self.link_job.join(5)
        self.link.close()                        # the helper unplugs: no stuck keys

    # -- settings ----------------------------------------------------------------------
    def target_text(self):
        s = self.s
        return (C.BUTTONS[s["button"]][0] + " click") if s["type"] == "mouse" else C.key_label(s["mods"], s["key"])

    def row_text(self, row):
        s, hold = self.s, self.s["mode"] == "hold"
        if row == "type":
            return "Type", "Keyboard" if s["type"] == "key" else "Mouse", True
        if row == "target":
            if s["type"] == "mouse":
                return "Button", C.BUTTONS[s["button"]][0], True
            if self.capturing:
                return "Key", "press a key or combo\u2026", True
            return "Key", C.key_label(s["mods"], s["key"]), True
        if row == "mode":
            return "Mode", "Hold down" if hold else "Click", True
        if row == "interval":
            return "Every", f"{C.fmt_ms(s['interval'])}  ({1000 / s['interval']:.3g}/s)", not hold
        if row == "press":
            return "Press for", C.fmt_ms(s["press"]), not hold
        return "Start after", f"{s['delay']} s" if s["delay"] else "no delay", True

    def adjust(self, row, direction):
        s = self.s
        if row == "type":
            s["type"] = "mouse" if s["type"] == "key" else "key"
        elif row == "target" and s["type"] == "mouse":
            s["button"] = (s["button"] + direction) % len(C.BUTTONS)
        elif row == "mode":
            s["mode"] = "hold" if s["mode"] == "click" else "click"
        elif row == "interval" and s["mode"] == "click":
            v = s["interval"]
            v = v + C.ms_step(v) if direction > 0 else v - C.ms_step(v - 1)
            s["interval"] = max(10, min(60000, v))
            s["press"] = min(s["press"], s["interval"] - 5)
        elif row == "press" and s["mode"] == "click":
            v = s["press"]
            v = v + C.ms_step(v) if direction > 0 else v - C.ms_step(v - 1)
            s["press"] = max(5, min(s["interval"] - 5, 10000, v))
        elif row == "delay":
            s["delay"] = max(0, min(10, s["delay"] + direction))

    # -- keys ------------------------------------------------------------------------
    def capture(self, code, value):
        """Choosing a key: the next key wins; modifiers alone (pressed and let go) are a combo too."""
        if code in C.MODS:
            if value == 1:
                self.held_mods.add(code)
                self.cap_mods |= C.MODS[code][0]
            elif value == 0:
                self.held_mods.discard(code)
                if not self.held_mods and self.cap_mods and not self.cap_used:
                    self.s["mods"], self.s["key"], self.capturing = self.cap_mods, None, False
                    self.save()
            return True
        if value != 1:
            return True
        if C.hid_for(code):
            self.s["mods"], self.s["key"] = self.cap_mods, code
            self.capturing, self.cap_used = False, True
            self.save()
        else:
            self.say("That key can't be sent over USB", "error")
        return True

    def key_main(self, code, value):
        if self.capturing:
            return self.capture(code, value)
        if self.clicker:
            if value == 1 and code in (K["SPACE"], K["ESC"]) + OK:
                self.stop()
            return True
        if value == 2 and code not in LEFT + RIGHT:
            return True
        if value == 0:
            return True
        if code in UP:
            self.sel = (self.sel - 1) % len(ROWS)
        elif code in DOWN:
            self.sel = (self.sel + 1) % len(ROWS)
        elif code in LEFT + RIGHT:
            self.adjust(ROWS[self.sel], 1 if code in RIGHT else -1)
        elif code in OK and ROWS[self.sel] == "target" and self.s["type"] == "key":
            self.capturing, self.cap_mods, self.cap_used, self.held_mods = True, 0, False, set()
        elif code in OK + (K["SPACE"],):
            self.start()
        else:
            return super().key_main(code, value)
        return True

    # -- screens ---------------------------------------------------------------------
    def render_main(self):
        return self.render_running() if self.clicker else self.render_settings()

    def render_settings(self):
        img, d = self.chrome()
        y = w.CLIENT_TOP + 1
        for i, row in enumerate(ROWS):
            label, value, active = self.row_text(row)
            cap = self.capturing and row == "target"
            w.text(d, 10, y + 2, label + ":", "text" if active else "gray")
            combo(d, (118, y, 313, y + 16), value, i == self.sel and not cap, active, "warn" if cap else None)
            y += 18
        if self.capturing:
            hints = ["Press the key to click, or a combo", "(hold Ctrl/Alt/Shift while pressing)"]
        elif ROWS[self.sel] == "target" and self.s["type"] == "key":
            hints = ["OK choose key   Space start", "O options   Esc quit"]
        else:
            hints = ["F/X pick  Z/C change  Space start", "O options   Esc quit"]
        self.status(d, hints)
        if self.link.error and not (self.tip and self.now() < self.tip_until):
            w.tooltip(d, self.link.error, "error", 2)
        elif self.linking() and not self.tip:
            w.tooltip(d, "Starting USB - enter password if asked", "info", 2)
        return img

    def render_running(self):
        img, d = self.chrome()
        top, s, c = w.CLIENT_TOP, self.s, self.clicker
        target = self.target_text()
        if c.countdown:
            w.text(d, 12, top + 6, "Starting in\u2026", "text", w.BOLD)
            w.display(d, (12, top + 22, 308, top + 62), str(c.countdown), w.font(30, True), "warn")
            w.progress(d, (12, top + 66, 308, top + 80), 1 - c.countdown / max(1, s["delay"]))
            w.text(d, 12, top + 85, "Put the pointer where you want it", "gray")
        elif c.phase == "holding":
            w.text(d, 12, top + 6, "Holding down\u2026", "text", w.BOLD)
            w.display(d, (12, top + 24, 308, top + 70), target, w.font(24, True), "ok")
            w.text(d, 12, top + 80, "Released when you stop.", "gray")
        else:
            w.text(d, 12, top + 6, "Clicking\u2026", "text", w.BOLD)
            w.display(d, (12, top + 24, 308, top + 70), f"{c.count:,}", w.font(32, True), "ok")
            w.text(d, 12, top + 80, w.fit(d, f"{target} every {C.fmt_ms(s['interval'])}, held {C.fmt_ms(s['press'])}",
                                          w.FONT, 296), "text")
        self.status(d, "Space, OK or Esc stop")
        if self.link.error:
            w.tooltip(d, self.link.error, "error")
        elif self.usb != "configured":
            w.tooltip(d, "Not connected: right USB-C, switch on Slave", "warn")
        return img


APP = AutoClicker

if __name__ == "__main__":
    Z.main(APP, sys.argv[1:])
