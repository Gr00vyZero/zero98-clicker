"""Store screenshots: python3 tools/screenshots.py"""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as hz
from harness import w
from shots_common import theme, save
import clicker_hw as C


class Link:
    proc, error = True, None
    def open(self): return True
    def send(self, line): pass
    def close(self): pass


C.Link = Link
C.usb_state = lambda: "configured"
import main as M
imgs = []
theme(w, "light"); app = hz.make(M.APP); app.link_job.join(); app.sel = 3; imgs.append(hz.frame(app))
theme(w, "dark"); app = hz.make(M.APP); app.link_job.join()
app.s.update(type="key", mods=0x01, key=46); app.sel = 1; imgs.append(hz.frame(app))
theme(w, "light"); app = hz.make(M.APP); app.link_job.join()
app.clicker = C.Clicker(Link(), app.s); app.clicker.count, app.clicker.phase = 1234, "clicking"
app.chrome_cache.clear(); imgs.append(app.render())
theme(w, "auto"); save(ROOT, imgs)
