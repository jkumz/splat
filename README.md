![Splat: Leave a mark. Not a footprint.](art/social-card.png)

# Splat

A minimal port of [Flameshot](https://github.com/flameshot-org/flameshot) that uses far less memory while it waits. It is written in [Blood](https://github.com/anomalyco/blood) and was ported in about a day.

I made it because Flameshot was sitting at about 200 MB on my Mac while doing nothing. Splat waits at about 9 MB there, or 4 MB without its menu bar icon.

**macOS works and I use it daily. Linux is experimental.** The X11 version is built, but has only run on virtual screens. Wayland is unfinished, and I have paused work on it.

## Memory use

Memory while waiting for the shortcut:

| | Flameshot | Splat |
| --- | --- | --- |
| macOS | 199 to 267 MB | 8 to 9.5 MB |
| macOS, no menu bar icon | not measured | 3.7 to 4.5 MB |
| Linux X11, just started | 5.8 MB | 0.4 MB |
| Linux X11, after three 4K screenshots | 73 MB | 0.4 MB |

The macOS numbers come from one M3 Pro with a 3456 x 2234 display and Flameshot 13.3.0. The 267 MB reading came after Flameshot had run for 3.5 days.

The Linux numbers count private memory on a virtual 4K screen. The 73 MB applies to small selections captured directly through X11 inside Flameshot's waiting program. Other ways of taking three screenshots left it holding between 7 and 140 MB.

## Benchmarks

See [BENCHMARKS.md](BENCHMARKS.md).

## Install

On a Mac, you need Apple silicon and macOS 15 or later. Pick one of these:

```sh
# curl
curl -fsSL https://raw.githubusercontent.com/jkumz/splat/main/install.sh | bash

# Nix
nix run github:jkumz/splat

# Homebrew
brew tap jkumz/splat https://github.com/jkumz/splat
brew install jkumz/splat/splat
splat-install
```

Or download the DMG from the [latest release](https://github.com/jkumz/splat/releases/latest), drag Splat into Applications, and open it.

I don't have a paid Apple developer account, so macOS says it "could not verify" Splat and blocks it the first time. To allow it:

1. Click Done, not Move to Trash.
2. Open System Settings > Privacy & Security and scroll down to Security.
3. Click Open Anyway next to the message about Splat, and confirm.

You need to do this again for each DMG you download. The curl, Nix, and Homebrew installs don't need it.

Each one starts Splat now and every time you log in. Then set it up:

1. If Flameshot is running, quit it. Both programs use Cmd+Shift+X.
2. System Settings opens with a small Splat window beside it. Drag Splat from there into the list.
3. Press Cmd+Shift+X.

The app has no paid Apple certificate, so macOS asks for this permission again after every update.

To leave out the menu bar icon or choose another shortcut, add options to the curl command:

```sh
curl -fsSL https://raw.githubusercontent.com/jkumz/splat/main/install.sh | bash -s -- --no-tray Ctrl+Alt+S
```

To uninstall, use `--uninstall` in the same place. With Homebrew, run `splat-uninstall` before `brew uninstall`.

If you installed from the DMG, don't just move Splat to the Trash, because its login entry would stay. Open the DMG again, double-click Splat, and choose Uninstall. The curl command with `--uninstall` works too.

On x86-64 Linux, the curl command puts `splat` in `~/.local/bin` and does not start it.

## Use

Press Cmd+Shift+X and drag a selection. You can then draw on it, copy it, save it, open it in another program, or pin it on top of your other windows.

The drawing tools are pencil, line, arrow, box, filled box, ellipse, marker, text, numbered bubbles, pixelate, and invert.

| Key on macOS | What it does |
| --- | --- |
| Space | Opens the side panel with sizes, colours, fonts, a grid to draw on, and your annotations |
| G | Picks a colour from the screen |
| Cmd+C | Copies the picture |
| Cmd+S | Saves to your folder |
| Cmd+Shift+S | Asks for a name and folder first |
| Cmd+O | Saves the picture and opens it in a program you choose |
| Cmd+M | Moves the selection |
| Cmd+B, Cmd+I, Cmd+U | Bold, italic, and underlined text |
| Escape | Closes the selector |

You can save as PNG, WebP, JPEG, BMP, PPM, or TIFF, and as HEIC on macOS. For a small file, choose WebP. My whole display took 234 KB as WebP and 463 KB as PNG, and WebP keeps every pixel as it was. HEIC took 292 KB, and Apple's encoder needed about 67 MB of memory to make it, against under 6 MB for the other two.

The settings window opens from the menu bar or tray icon. Its Hotkeys page lists every shortcut. Click one and press the new key. Splat also reads your existing Flameshot settings, but never changes them. Its own settings go in `~/.config/splat/splat.ini` and win where the two differ.

Run `splat --help` for the command line options.

## Where Flameshot's memory goes

Before writing any code, I audited Flameshot to find out what it keeps in memory and why. A screenshot tool spends nearly all day waiting, so memory it holds while idle matters most.

Most of the memory I could trace is screenshots. One uncompressed 4K picture takes about 33 MB, and Flameshot holds several copies of it while you edit. On macOS it does this inside the same program that waits all day, so anything left over stays with you. On Linux that happens when you capture from the tray icon. The command `flameshot gui` runs as a separate program and hands only the finished picture to the waiting one.

- **On macOS, copied pictures can leak.** Apple's `leaks` tool found 20 screenshots, 67 MB in total, that my Flameshot 13.3.0 could no longer reach or free. The likely cause is a bug in Qt (https://qt-project.atlassian.net/browse/QTBUG-153546). When another program asks the clipboard for the picture as TIFF, Qt makes an image object and never releases it.
- **On Linux, freed memory does not always go back.** Flameshot frees its screenshots, but the C library keeps the space for later. After three 4K screenshots taken inside the waiting program, it held 73 MB with about 2 MB in use. After three with `flameshot gui`, it held between 7 and 51 MB.
- **On X11, a copied picture stays uncompressed.** A full 4K screen takes 33 MB until something else is copied. The same picture took 3.9 MB as a PNG.

## What Splat does differently

### Each screenshot gets its own process

`splat` is one executable that runs as several processes. A small one stays running and only listens for the shortcut. When you press it, that process starts another one to capture, draw, and save. The settings window is a separate process too.

The second process sets aside its memory when it starts and exits when you finish. The operating system then removes the process and all the memory that belonged to it. Nothing carries over to the next screenshot. In a test on my Mac, 100 captures in a row added no memory to the waiting process.

```mermaid
sequenceDiagram
    actor You
    participant W as splat (always running)
    participant S as splat gui (one per screenshot)
    participant M as macOS
    participant P as splat pins (while pins are open)
    You->>W: Cmd+Shift+X
    W->>S: start
    S->>S: set aside memory
    S->>M: capture the displays
    M-->>S: pictures
    You->>S: select and draw
    alt Copy
        S->>M: PNG to the clipboard
    else Save
        S->>M: picture to a file
    else Pin
        S->>P: picture in shared memory
    end
    S-->>M: exit, all its memory is removed
    Note over W: still waiting
```

### It talks to the system directly instead of using Qt

Flameshot is built on Qt, a large library that gives a program the same windows, buttons, and networking on every operating system. That is a good reason to use it. The price is that the waiting program loads all of it, even though it only needs a shortcut and an icon.

While planning the port, I wrote a minimal C program for Linux with only a shortcut, a D-Bus name, and a tray item, to see how much there was to gain. It used 0.4 MB, against 5.8 MB for a freshly started Flameshot. It had no menu, pins, or settings.

Blood has its own UI library, and the first plan was to use it. One of its windows took 126 to 135 MB at 4K when drawn without a graphics card. Plain X11 windows that Splat draws itself took about 0.6 MB. So Splat calls Apple's frameworks on macOS, and speaks the X11, Wayland, and D-Bus protocols itself on Linux.

The Linux version uses one outside library, HarfBuzz, to turn typed text into the right letter shapes. It loads only when you first type, and takes about 0.17 MB.

### The menu bar icon is optional

On macOS, a menu bar icon needs AppKit, Apple's framework for apps with windows and menus. Loading it adds about 5 MB, more than everything else in the waiting process. Waiting for a shortcut does not need AppKit, so `--no-tray` leaves out both.

### Memory is allocated once, at the start

Splat allocates its working memory at startup and never grows it. This works because the largest size of everything is known up front:

- **Pictures.** The capture process measures your displays first, then reserves enough for the worst case, where you draw over every pixel. A reserved page uses no RAM until something writes to it.
- **Annotations.** They share 1 MB, divided into 64 pages of 16 KB. Drawing more does not add pages.
- **Everything else has a fixed limit.** One text can hold 4,096 bytes, for example, and one selector can cover 16 displays.

The code checks each size against its limit before it writes. If a check that should never fail does fail, Splat stops instead of writing outside its memory.

In the Linux tests, Splat's own code allocated nothing after startup, apart from text and font handling. Apple's frameworks still allocate memory of their own on macOS.

### The number of annotations has no practical limit

When all 64 pages are full, Splat writes the one it used least recently to a temporary file and reuses its space. If you undo back to that annotation, Splat reads the page in again. Memory use was the same with 10 annotations as with 100,000.

The disk is the limit. Splat claims the space on disk before it accepts a new annotation. If the disk is full, it refuses that annotation, and undo and export keep working. The system deletes the file when the process exits. A normal screenshot never needs one.

### Only the changed part is redrawn

While you move an annotation, Flameshot copies the whole picture twice for each mouse movement. I counted 38 full copies for 19 movements. Splat keeps the original picture, stores only the small squares that differ from it, and redraws those. The selector used 13 to 14 MB on my Mac while open, and about 25 MB with the side panel.

### Why Blood

Blood is not what saves the memory. A Blood test program held on to a freed 4K picture in the same way Flameshot does. The savings come from the decisions above, and they would work in C or Rust too.

However, Blood looked like a fun and interesting language with great agent ergonomics and I wanted to try it, so here I am.

## What Flameshot has and Splat does not

- Uploads to Imgur.
- Translations. Splat is in English only.
- Windows and Intel Macs.
- Full Wayland support.

## Not tested yet

- Any Mac other than one M3 Pro with macOS 26.
- More than one display.
- Typing Chinese, Japanese, or Korean with an input method.
- Saving a pin, choosing an emoji, choosing a custom colour in Settings, and starting again after a restart.
- Linux on a real desktop, including GNOME, tiling window managers, and real graphics cards.

## Linux status

- **X11.** Built, with the same features as macOS except HEIC. I tested it in XFCE, KDE, and Openbox sessions on a virtual screen. On a desktop without its own save window, Splat saves straight to your folder. On KDE 5.27, the folder picker in Settings does not open at your current folder.
- **Wayland.** Screenshots, drawing, and the clipboard work in tests on sway. KDE, GNOME, and pins are not built.

## Build it yourself

[Developing Splat](docs/development.md) explains the folders, the tests, and how to build and release.

## Licence

Splat is under the [GPL v3.0](LICENSE), the same licence as Flameshot. Credit for the design goes to the Flameshot authors.

The toolbar icons are Material Design Icons, under Apache 2.0. The built-in letters come from Noto Sans, under the SIL Open Font License. The released programs also contain parts of Blood, under the MIT License. All three licences are in `licences`.
