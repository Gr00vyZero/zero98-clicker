# Auto Clicker

Turn a CardputerZero into a USB keyboard and mouse that clicks or holds any key, combo or mouse button on a timer.

![screenshot](store/screenshots/screenshot-0.png)

An app for the [M5Stack CardputerZero](https://docs.m5stack.com/en/CardputerZero). Works on the stock OS and on Gh0st OS.

## Install
Download `clicker_1.1.0-1_arm64.deb` from [Releases](https://github.com/R0GUEP1CKLE/clicker/releases), then on the CardputerZero:

```
sudo apt install ~/Downloads/clicker_1.1.0-1_arm64.deb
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

Up/Down (`;` `.`) pick a setting, Left/Right (`,` `/`) change it, **Space** starts and stops, **ESC** quits. Settings are kept in `~/.config/clicker/`.

## How it works
`system/helper` is started through `sudo` (asks for your password) and holds the USB keyboard and mouse open while the app runs; the app sends it commands through a pipe. If the app closes for any reason, the pipe closes and the helper releases every key and unplugs, so keys can never get stuck. Clicks are timed on their own thread.

Many online games ban auto clickers; check the rules first.

## Build
`sh build_deb.sh` writes the package to `dist/`. Store listing details are in `app-builder.json`.

## Licence
MIT. See [LICENSE](LICENSE).
