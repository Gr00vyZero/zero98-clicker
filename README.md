# Zero98 Clicker

*Formerly Auto Clicker. Installing it replaces Auto Clicker, and your settings come with it.*

Turn a CardputerZero into a USB keyboard and mouse that clicks or holds any key, combo or mouse button on a timer.

![screenshot](store/screenshots/screenshot-0.png)

An app for the [M5Stack CardputerZero](https://docs.m5stack.com/en/CardputerZero). Works on the stock OS and on Gh0st OS.

## Install
Download `zero98-clicker_1.3.0-1_arm64.deb` from [Releases](https://github.com/Gr00vyZero/zero98-clicker/releases), then on the CardputerZero:

```
sudo apt install ~/Downloads/zero98-clicker_1.3.0-1_arm64.deb
```

## Using it
Set the side switch to **Slave** and plug the right-hand USB-C port into a computer.

| Setting | Options |
|---|---|
| Type | Mouse or Keyboard |
| Button / Key | Left, Right, Middle, Back, Forward / press OK, then press any key or combo (e.g. Ctrl+C) |
| Mode | Click (repeat) or Hold down |
| Every | 10 ms to 60 s |
| Press for | 5 ms to just under the interval |
| Start after | 0-10 s countdown |

**F**/**X** pick a setting, **Z**/**C** change it (or the Fn arrows), **Space** starts and stops, **ESC** quits. Settings are kept in `~/.config/zero98-clicker/`.

It keeps clicking when you switch to another app, with a **Stop** notice. Symbols typed with the Sym key (like `!` or `@`) are sent as the right key with Shift on any computer.

## How it works
`system/helper` is started through `sudo` (asks for your password) and holds the USB keyboard and mouse open while the app runs; the app sends it commands through a pipe. If the app closes for any reason, the pipe closes and the helper releases every key and unplugs, so keys can never get stuck. Clicks are timed on their own thread.

Many online games ban auto clickers; check the rules first.

## Look and the standard keys
A Windows 98 look, in light and dark, with the battery in the title bar (a bolt while charging, red under 15%). These keys work the same in every app in this set (Zero98 Groove, LoRa Scope, Torch, USB Files, Clicker, IR and Alarm):

| Key | Does |
|---|---|
| W | Theme: **Auto** (follows your Gh0st OS palette, light on the stock OS), **Light** or **Dark**, shared by every app |
| T | Turn the screen off now (any key wakes it) |
| O | Options: the app's own settings, then low power mode, performance info, screen off after, debug overlay, diagnostic report, controls and help, theme |
| Ctrl+D | Debug overlay: a system page (frame rate, battery, CPU temperature, the last key's code), then the app's own page, then off |
| Esc | Back, or quit |

While the app takes typed text, W, T and O need Ctrl, so those letters can be typed.

**Diagnostic report** (Options): a text file in `Documents` describing the device, the keyboard map, the battery, add-on buses and the app's own state, with passwords and tokens left out. Send it along when something goes wrong. A crash writes one too. The app's log is in `~/.cache/<app>/`.

**Low power mode** (Options): fewer frames a second, the screen off after 15 s, and less background work.

## Tests
Run on the device's Python (3.13), or any computer: `python3 tests/test_app.py` (the app, with stand-in hardware), `python3 tests/test_base.py` (the standard features every app shares) and `python3 tests/test_thread_names.py src/*.py`. `python3 tools/screenshots.py` remakes the Store screenshots.

## Build
`sh build_deb.sh` writes the package to `dist/`. Store listing details are in `app-builder.json`.

## Licence
MIT. See [LICENSE](LICENSE).
