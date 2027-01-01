"""Zero98 Clicker: python3 tests/test_app.py (a stand-in for the USB helper records every report)."""
import os
import sys
import time

import harness as hz
from harness import K, L, SH, w
import clicker_hw as C
import keymap

sent, opened = [], []


class FakeLink:
    def __init__(self):
        self.proc, self.error = None, None

    def open(self):
        time.sleep(0.2)                              # sudo and the gadget take a moment
        opened.append(1)
        self.proc = True
        return True

    def send(self, line):
        sent.append(line)

    def close(self):
        sent.append("closed")
        self.proc = None


C.Link = FakeLink
import main as M                                     # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))


def settle(app, secs=0.4):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        hz.frame(app); time.sleep(0.02)


app = hz.make(M.APP)
check("the USB link opens on a thread", app.linking() and app.status_right()[0] == "Starting")
hz.key(app, L["x"]); hz.frame(app)
check("keys work while it opens", app.sel == 1)
settle(app)
check("then it's ready", app.link.proc and not app.linking())

# choose a key: a Sym-layer symbol goes to USB as the right key with Shift
app.s["type"] = "key"; app.sel = 1
hz.key(app, K["ENTER"])
check("OK on Key starts capturing (every key grabbed)", app.capturing and app.grabbing)
bang = next(c for c, ch in keymap.SYM.items() if ch == "!")
hz.key(app, bang)
check("Sym+! is captured as '!'", not app.capturing and C.key_label(app.s["mods"], app.s["key"]) == "!",
      C.key_label(app.s["mods"], app.s["key"]))
hz.key(app, K["ENTER"]); hz.key(app, L["w"], mods=(K["LCTRL"],))
check("Ctrl+W is captured, not the theme key", C.key_label(app.s["mods"], app.s["key"]) == "Ctrl+W")
hz.key(app, K["ENTER"])
app.handle(K["LCTRL"], 1); app.handle(K["LALT"], 1); app.handle(K["LALT"], 0); app.handle(K["LCTRL"], 0)
check("modifiers alone make a combo", C.key_label(app.s["mods"], app.s["key"]) == "Ctrl+Alt")
hz.key(app, K["ENTER"]); hz.key(app, bang)

# run it
app.s.update(mode="click", interval=40, press=10, delay=0)
sent.clear()
hz.key(app, K["SPACE"]); settle(app, 0.5)
check("clicking: '!' goes as Shift (2) + usage 30", "k 2 30" in sent and "k 0 0" in sent, sent[:4])
check("the count goes up", app.clicker and app.clicker.count >= 5, app.clicker and app.clicker.count)
hz.frame(app)

# behind other apps it keeps going, with a Stop chip
app.on_shell(["pause"]); app.tick()
n = app.clicker.count; time.sleep(0.3)
notice = os.path.join(SH.NOTIFY_DIR, "zero98-clicker.now")
check("behind: still clicking, notice with Stop", app.clicker.count > n and "action.stop=Stop" in open(notice).read())
app.on_shell(["action", "now", "stop"])
check("Stop from the notice", app.clicker is None and sent[-1] == "x" and not os.path.exists(notice))
app.on_shell(["resume"])

# hold mode, countdown, Esc stops before it quits
app.s.update(mode="hold", delay=1)
sent.clear(); hz.key(app, K["SPACE"]); hz.frame(app)
check("countdown shown first", app.clicker.countdown == 1)
time.sleep(1.2)
check("then held down", app.clicker.phase == "holding" and sent == ["k 2 30"], sent)
check("Esc stops, doesn't quit", hz.key(app, K["ESC"]) is True and app.clicker is None and sent[-1] == "x")
check("Esc again quits", hz.key(app, K["ESC"]) is False)

# a key the Cardputer can't send
app.sel = 1; app.s["type"] = "key"
hz.key(app, K["ENTER"]); hz.key(app, 240)
check("unknown keys are refused", app.capturing and "can't be sent" in app.tip)
hz.key(app, L["a"])
app.s["type"] = "mouse"
check("mouse buttons still step", (app.adjust("target", 1), app.s["button"])[1] == 1)

app.close()
check("quitting closes the link (the computer sees it unplug)", sent[-1] == "closed")

# settings from 1.0 and keys that no longer exist
old = os.path.join(hz.HOME, ".config", "clicker.json")
os.remove(os.path.join(hz.HOME, ".config", "zero98-clicker", "settings.json"))
open(old, "w").write('{"interval": 250, "key": 9999}')
a2 = hz.make(M.APP)
check("1.0 settings read, a bad key reset", a2.s["interval"] == 250 and a2.s["key"] == 57)
a2.close()
check("text fits the house rules", not hz.problems(), hz.problems()[:3])
print(f"\nPython {sys.version.split()[0]}: {sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
