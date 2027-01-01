# Benchmarks

[**Read this as a web page**](https://jkumz.github.io/splat/benchmarks/), or below.

<a href="https://jkumz.github.io/splat/benchmarks/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/report-dark.png">
  <img alt="The start of the report, with a summary of the results. The same numbers are in the tables below." src="docs/benchmarks/report-light.png">
</picture>
</a>

**Splat peaks at a quarter of Flameshot's memory on Linux and a tenth on macOS.**

A benchmark of two screenshot programs on Linux X11 and macOS. After 50 captures on a Mac, Splat held 10 MiB and Flameshot about 260. Splat also took the mouse sooner on both systems.

| Linux, lower is better | Flameshot | Splat | Splat is |
| --- | ---: | ---: | ---: |
| Peak memory, MiB, memory pressure | 110 | 26 | 4.2× smaller |
| Idle memory, MiB, after 50 captures | 8.4 to 10.0 | 0.3 to 0.4 | 24× smaller |
| Startup, recently used, ms, no memory pressure | 219 | 96 | 2.3× faster |
| Startup, idle, ms, memory pressure | 503 | 94 | 5.4× faster |
| Drawing, ms, no memory pressure | 1.2 | 0.7 | 1.7× faster |
| Closing, idle, ms, no memory pressure | 8.4 | 21.2 | 2.5× slower |
| Installed size, MiB, Flameshot's includes Qt | 29.0 | 1.7 | 17× smaller |

| macOS, lower is better | Flameshot | Splat | Splat is |
| --- | ---: | ---: | ---: |
| Peak memory, MiB, one capture | 238 | 24 | 9.8× smaller |
| Idle memory, MiB, after 50 captures | 259 to 268 | 10 | 26× smaller |
| Overlay appears, ms after the hotkey | 125 | 257 | 2.1× slower |
| Takes every first drag, ms after the hotkey | 825 | 257 | 3.2× faster |
| Drawing, ms | 19.0 | 9.3 | 2.0× faster |
| Closing, ms | 217 | 33 | 6.6× faster |
| Installed size, MiB, whole app | 87.6 | 1.4 | 61× smaller |

### What Splat gives up

Splat is slower in two of these rows. On the Mac, its overlay appears 132 ms later, because every screenshot starts a new process. That process also ends with the screenshot, and its memory goes back to the system. You do not wait longer to start: in the same run, Flameshot ignored the mouse until at least 0.7 s after the hotkey, and Splat took it as soon as the overlay appeared.

On Linux, closing took 13 ms longer in one of four conditions. That is less than one frame on a 60 Hz screen.

## Environment

### Linux

- Virtual machine, 4 cores of an Intel Xeon at 2.1 GHz, 16 GB of memory, no graphics card
- Ubuntu 24.04, Linux 6.18, X11 on a virtual 3840 × 2160 display
- Splat 0.1.0, an earlier build
- Flameshot 13.3.0, Qt 6.4.2
- One session of 49 minutes, 30 December 2026

### macOS

- MacBook Pro (Mac15,7), 18 GB of memory, macOS 26.7.6
- A Mac in daily use, with its usual programs open
- Splat 0.1.0, a build that opens faster than the first one
- Flameshot 13.3.0
- Three runs, 31 December 2026

Times are medians. The results describe these two machines. They do not predict Wayland or other computers. The Linux and macOS times cannot be compared with each other, because the machines and the ways of measuring differ.

## On Linux, Splat uses a quarter of the memory at its peak and stays below 1 MiB when idle

Peak memory is the most that a program held at one moment while it took 50 screenshots. Flameshot needed 102 to 110 MiB, and Splat needed 26 MiB in every run.

**Peak memory during a capture**<br>MiB, lower is better. One bar is one run of 50 captures.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/peak-memory-dark.svg">
  <img alt="Peak memory during a capture" src="docs/benchmarks/peak-memory-light.svg">
</picture>

Flameshot's idle memory rose from 5.5 to 10 MiB during the first 10 captures and did not rise after that. Under memory pressure it later fell to about 8.4 MiB. Splat did not grow in any run.

**Idle memory after repeated captures**<br>MiB, lower is better. Measured before the first capture and after 1, 10, 25 and 50. One line is one run.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/idle-memory-dark.svg">
  <img alt="Idle memory over 50 captures" src="docs/benchmarks/idle-memory-light.svg">
</picture>

These numbers include memory that was moved to swap. They leave out the temporary file in which Splat keeps a copied picture. Before the first capture of one run, Splat held 0.62 MiB in two processes, and 0.35 MiB in one process after that.

## On Linux, Splat was ready to select in under half the time in every condition

Startup runs from the hotkey until the screen shows a selection that follows the mouse. Splat's four medians lie between 94 and 98 ms. Flameshot's lie between 211 and 219 ms in three conditions and reach 503 ms in the fourth.

**Startup latency, hotkey to interactive**<br>Median in ms, lower is better. Recently used: 140 captures for Splat, 122 and 99 for Flameshot. Idle: 20 for Splat, 14 and 13 for Flameshot.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/startup-dark.svg">
  <img alt="Median startup latency of both programs in four conditions" src="docs/benchmarks/startup-light.svg">
</picture>

Flameshot has fewer results because its overlay ignored the test's first drag in some captures, which left no valid time. In the idle condition with memory pressure, 7 of 20 are missing. Even if all 7 had been faster than the rest, the median of all 20 would be 467 ms.

## Memory pressure slowed Flameshot only after it had been idle

Neither idle time nor memory pressure slowed Flameshot alone. Together they added about 290 ms. Splat stayed within 5 ms in all combinations.

**How idle time changes startup latency**<br>Median in ms, lower is better. The thick bars are 95% ranges of the median, from drawing whole rounds again at random. Idle means 20 s or more.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/startup-idle-dark.svg">
  <img alt="Startup latency when recently used and when idle, without and with memory pressure" src="docs/benchmarks/startup-idle-light.svg">
</picture>

**The cause is not established.** Swapped-out memory looks like the obvious explanation, but it does not cover all results. In the first three pressure rounds, none of Flameshot's own waiting memory was in swap, and it still took 462 to 586 ms. In later rounds, with 1.6 to 5.1 MiB in swap, it took 453 to 600 ms. Program files that Linux had dropped from memory and had to read again are another possible cause. The test did not measure that.

## On Linux, both programs draw within about 1 ms, and closing times fall into two groups

### Drawing

Drawing latency runs from a mouse movement until ink appears at that position. Splat was 0.5 ms faster at the median. The gap is consistent but small: a 120 Hz display shows a new frame only every 8.3 ms.

**Drawing latency**<br>Milliseconds, lower is better. 19,200 pen positions for each program and condition, from 160 strokes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/drawing-dark.svg">
  <img alt="Drawing latency at P50, P95 and P99" src="docs/benchmarks/drawing-light.svg">
</picture>

The slowest single position took 22.3 ms with Splat and 21.3 ms with Flameshot. Under memory pressure it was 12.7 and 10.7 ms. Splat was the slower one both times.

### Closing

Closing runs from the Escape key until the screen shows the plain picture again. No result lies between 13 and 16 ms: closing is either faster or slower than that. A median therefore mostly tells which group is larger, and it can jump between the two.

**Closing latency, Escape to dismissed**<br>Share of captures in steps of 2 ms, on the same scale in all panels. Lower is better. "Slow" counts the results of 16 ms and more.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/closing-dark.svg">
  <img alt="Distribution of closing latency in four conditions" src="docs/benchmarks/closing-light.svg">
</picture>

Splat was usually in the fast group, except after idle time without memory pressure. There, all 20 results were slow. The test does not show what puts a capture into one group or the other.

## On a Mac, Flameshot appears first, but Splat takes the mouse first

Flameshot's overlay appeared 125 ms after the hotkey, and Splat's after 257 ms. But Flameshot's overlay did not react to the mouse at first. The test dragged out a selection at a set moment after the overlay appeared. Flameshot ignored all 36 drags that came up to 500 ms after its overlay, took 6 of 12 at 600 ms, and took all 36 from 700 ms on. That is 725 to 825 ms after the hotkey.

**From the hotkey to the first drag that works**<br>Milliseconds. Median time to the overlay from 72 captures each. The moments when Flameshot takes the mouse are the overlay's median plus 600 and 700 ms.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/mac-opening-dark.svg">
  <img alt="Hotkey to overlay, and when each program takes the mouse, on a Mac" src="docs/benchmarks/mac-opening-light.svg">
</picture>

Splat took all 84 drags, even right after its overlay appeared. With a drag at once, the selection was on screen 291 ms after the hotkey. After 30 s or more without use, the overlay took 275 ms with Splat and 144 ms with Flameshot.

**Flameshot did not always ignore early drags.** In an earlier run, it took a drag at once in 33 of 100 copied captures. In those, its overlay itself came later, after about 225 ms. The test does not show why.

The build of Splat measured here starts macOS's window system while the picture is being taken. The build before it, in the same run, took 328 ms to show its overlay.

## On a Mac, Flameshot's memory builds up, and Splat stays near 10 MiB

Flameshot held 15 MiB before its first capture, 65 after one and 73 after 25. For captures 26 to 50, the test also asked the clipboard for each picture as TIFF, and Flameshot grew to 259 and 268 MiB in the two runs. Splat held 8 to 10 MiB throughout.

**Idle memory on a Mac after repeated captures**<br>MiB, lower is better. Measured before the first capture and after 1, 10, 25 and 50. One line is one run. Splat is an earlier build.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/mac-memory-dark.svg">
  <img alt="Idle memory over 50 captures on a Mac" src="docs/benchmarks/mac-memory-light.svg">
</picture>

The growth matches [a bug in Qt](https://qt-project.atlassian.net/browse/QTBUG-153546), the library that Flameshot is built on. Each time a copied picture is requested as TIFF, Qt makes an image object with a full uncompressed copy and never frees it. Each picture here had 2000 × 1000 pixels, which is 7.6 MiB uncompressed. For 25 pictures that is 191 MiB, and Flameshot grew by 186 and 195 MiB.

The Qt inside Flameshot 13.3.0, tested by itself, leaked 20 of 20 pictures when TIFF was requested. Qt 6.9.3 built from source leaked 20 of 20 with the request, none without it, and none after a two-line fix.

**In daily use:** outside this benchmark, my own Flameshot was at 267 MB after running for 3.5 days. Apple's `leaks` tool found 20 leaked screenshots in it, 67 MB in total. The bug is not shown to explain the rest.

## On a Mac, Splat draws in half the time and closes sooner

Ink appeared after 9.3 ms with Splat and 19.0 ms with Flameshot. Escape closed Splat in 33 ms and Flameshot in 217 ms.

## Splat installs in under 2 MiB

| MiB, lower is better | Flameshot | Splat | Splat is |
| --- | ---: | ---: | ---: |
| macOS, whole app | 87.6 | 1.44 | 61× smaller |
| macOS, binary only | 1.89 | 1.29 | 1.5× smaller |
| Linux, Flameshot's includes Qt | 29.0 | 1.66 | 17× smaller |
| Linux, Flameshot's leaves out Qt | 3.28 | 1.66 | 2.0× smaller |
| Linux, binary only | 1.37 | 1.66 | 1.2× larger |

**The binary is the compiled program itself,** without the libraries it needs. Splat's is the larger one on Linux because Flameshot leaves windows, drawing, text and image files to Qt's separate files. Splat's own code for those takes 0.49 MiB of its 1.66 MiB, and the two binaries differ by 0.29 MiB. Blood's runtime, standard library and crash tables take another 0.56 MiB.

**Flameshot's size is mostly libraries.** On a Mac they are 98% of the app: 35.7 MiB of Qt, the library that Flameshot is built on, and 50.0 MiB of 34 others that come in with Qt. The largest of those is ICU, for languages and text, with 34.8 MiB. Flameshot's own binary is 1.9 MiB. On Linux, Qt is 25.7 of the 29.0 MiB. It is shared there, so if another program already installed it, Flameshot adds only 3.28 MiB.

**Splat has one dependency, HarfBuzz.** It shapes text, and only the Linux version uses it. Splat loads the system's copy when you first type text. On a Mac, Splat uses only what comes with macOS.

**Splat is almost pure Blood.** Blood publishes [a size benchmark](https://github.com/anomalyco/blood/blob/v0.0.26/bench/wasm/README.md#size) of its own: the same six workloads, compiled to WebAssembly and compressed, are 25% to 27% smaller in Blood than in Rust. It does not cover native programs like Splat.

## Splat's other costs: more idle memory on macOS than on Linux, and a copied picture on disk

- **Idle memory on macOS:** 8 to 10 MiB for Splat, against less than 1 MiB on Linux.
- **Closing after idle time on Linux, without memory pressure:** 21 ms for Splat against 8 ms for Flameshot. The difference has a 95% range of 3 to 14 ms. With memory pressure the order reverses, with 7 ms for Splat and 16 ms for Flameshot.
- **Slowest drawing results on Linux:** Splat's single worst position was 1 to 2 ms slower than Flameshot's in both conditions.
- **A copied picture is a file on Linux:** Splat keeps it in a temporary file, not in its own memory. That lowers its memory numbers and uses disk space instead.

### Swap activity on Linux: no clear difference

The helper program that creates the pressure caused most of the swapping. Splat's two runs differ from each other by more than the programs do, and the baseline without a screenshot program lies among them.

**Swap activity of the whole system, under memory pressure**<br>MiB per block of 50 captures, or the same time without captures. One mark is one block.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/swap-dark.svg">
  <img alt="Swap activity in five blocks" src="docs/benchmarks/swap-light.svg">
</picture>

### Reliability

Neither program crashed on Linux or macOS, or lost a copied picture on Linux. On Linux, Flameshot ignored the first drag in 133 captures, Splat in none. The test starts to drag about 1 ms after the overlay appears, faster than a person can. In a separate check, none of 25 drags that started 100 ms later were ignored. On macOS, Flameshot's overlay did not appear within 15 s in one of 100 copied captures.

## How the measurements were made

### Linux

A separate program sends keys and mouse movements to the X server. The X server reports each change on the screen, and the program reads one row of pixels and notes the time. Neither screenshot program reports its own times. The program's own delay, measured with a window of its own, was 0.6 ms at the median and at most 1.4 ms at P99.

### Conditions on Linux

- **Recently used:** the capture follows another one by the same program within seconds.
- **Idle 20 s or more:** the other program had its turn in between, and a turn lasts at least 20 s. The exact idle time of each capture was not recorded.
- **Memory pressure:** both programs share a limit of 1 GiB with a helper that keeps 1.25 GiB of random data in use, so Linux has to move memory to a swap file all the time.

### Order and samples on Linux

- **Timing:** 20 rounds without pressure, then 20 with it. In each round Flameshot took one idle and seven recent captures, and then Splat did the same. Each capture draws one line of 120 pen positions.
- **Memory and swap:** blocks of 50 copied captures with only one program running. There was one block for each program without pressure. With pressure there were two each, in the order Flameshot, Splat, Splat, Flameshot, after one block without either.
- **What counts as independent:** captures in one round and positions in one stroke are related. The 95% ranges therefore draw whole rounds again, not single captures. All rounds come from one session on one machine, so the ranges do not cover differences between machines or days.

### Setup differences

Both programs had the same pen colour and width, and notifications were off. Flameshot has no hotkey of its own on Linux, so the window manager openbox started `flameshot gui` on Ctrl+Print while Flameshot also waited in the background. Splat waits for the Print key itself. The time to start that extra program is part of Flameshot's startup.

### macOS

The same kind of program sends keys and mouse movements through macOS and records the screen with ScreenCaptureKit. Its own delay, measured with a window of its own, was 17 ms at the median. That is part of all macOS times here, for both programs. Splat ran with its menu bar icon on, the default, which costs a few MiB.

- **Run 1** compared an earlier build of Splat with Flameshot: 20 rounds of 8 captures each, and two blocks of 50 copied captures each. macOS rated memory pressure as "warning" all the time, with 7 GB in swap. The memory after 50 captures comes from this run.
- **Run 2** measured only the opening, again with the earlier build. Flameshot's overlay took 127 ms and Splat's 355 ms. Flameshot ignored all 60 drags up to 500 ms after its overlay and took all 24 at 1000 and 2000 ms.
- **Run 3** compared Flameshot, the earlier build and the faster build in 12 rounds, and each program went first in four of them. Memory pressure was "normal" all the time, with 9 GB in swap. All macOS numbers come from this run unless the text says otherwise.

### Installed size

All sizes are the lengths of the files from the official downloads of Flameshot 13.3.0 and Splat 0.1.0, added up. Links to other files are not counted twice. 1 MiB is 1,048,576 bytes.

- **macOS, whole app:** every file inside the app from each disk image, for Apple silicon.
- **Linux:** for Flameshot, its package for Ubuntu 24.04, once with and once without the seven Qt 6.4.2 packages it needs from Ubuntu. For Splat, which does not use Qt, the binary, the icon and the menu entry that its installer puts in place. Other system libraries are not counted for either program, and that includes HarfBuzz.
- **Binary only:** the one program file, as it is in the download.
- **Libraries in Flameshot's Mac app:** each file is sorted by its place in the app. Qt is the Qt frameworks and plug-ins, and the 34 others are the rest of the `Frameworks` folder. Flameshot's binary itself links only to Qt and to libraries of macOS.
- **Parts of Splat's Linux binary:** I built the same source again with its symbol names kept, and added up the size of every function by the package it belongs to. The crash tables are two sections of the released binary. They tell where in the source a crash happened.

### Limits

- On Linux, Flameshot always went first in a round, and the rounds with pressure always came after the rounds without it.
- On Linux, after the pressure ended, two more rounds gave Flameshot 215 ms when recently used (9 captures) and 237 ms after idle time (1 capture). These are too few for more than a plausibility check.
- The idle conditions have 12 to 20 captures. The tables give their maximum and leave P95 empty. No startup or closing condition has enough captures for a P99.
- On macOS, nothing controlled the memory pressure. The two levels come from different runs, so they do not show what pressure changes.
- In 13 of 412 macOS strokes with Splat, the last point showed up 0.4 to 1.6 s late in the screen recording. Five of these came in run 3, where the test then took a separate picture of the screen, and all five pictures already showed the ink. So the recording was probably late, not Splat. The maximum in the table includes these points.
- The test does not cover Wayland, KDE, GNOME, several displays, other drawing tools, or processor and battery use.

## Detailed results

### Linux: startup, hotkey to interactive, in ms

| Condition | State | Program | n | P50 | 95% range of P50 | P95 | Max |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Recently used | Flameshot | 122 | 219.3 | 212.0 to 224.0 | 244.1 | 270.2 |
| No memory pressure | Recently used | Splat | 140 | 96.3 | 92.6 to 99.4 | 124.2 | 142.5 |
| No memory pressure | Idle 20 s or more | Flameshot | 14 | 218.1 | 210.0 to 226.7 |  | 279.2 |
| No memory pressure | Idle 20 s or more | Splat | 20 | 96.6 | 92.2 to 104.6 |  | 128.5 |
| Memory pressure | Recently used | Flameshot | 99 | 211.0 | 204.5 to 215.6 | 249.3 | 276.0 |
| Memory pressure | Recently used | Splat | 140 | 98.5 | 93.5 to 100.9 | 130.0 | 156.7 |
| Memory pressure | Idle 20 s or more | Flameshot | 13 | 503.0 | 471.9 to 559.5 |  | 600.0 |
| Memory pressure | Idle 20 s or more | Splat | 20 | 93.7 | 92.1 to 100.6 |  | 111.2 |

### Linux: drawing, in ms

| Condition | Program | Positions | P50 | P95 | P99 | Max |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Flameshot | 19,200 | 1.2 | 1.6 | 2.6 | 21.3 |
| No memory pressure | Splat | 19,200 | 0.7 | 1.0 | 1.4 | 22.3 |
| Memory pressure | Flameshot | 19,200 | 1.2 | 1.6 | 2.1 | 10.7 |
| Memory pressure | Splat | 19,200 | 0.7 | 1.0 | 1.3 | 12.7 |

### Linux: closing, Escape to dismissed, in ms

| Condition | State | Program | n | P50 | 95% range of P50 | P95 | Max |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Recently used | Flameshot | 140 | 21.1 | 20.3 to 21.7 | 26.7 | 37.9 |
| No memory pressure | Recently used | Splat | 140 | 6.9 | 6.7 to 7.1 | 21.0 | 22.4 |
| No memory pressure | Idle 20 s or more | Flameshot | 20 | 8.4 | 7.7 to 18.1 |  | 23.9 |
| No memory pressure | Idle 20 s or more | Splat | 20 | 21.2 | 19.6 to 22.1 |  | 27.0 |
| Memory pressure | Recently used | Flameshot | 140 | 9.3 | 8.8 to 9.8 | 23.1 | 37.2 |
| Memory pressure | Recently used | Splat | 140 | 6.9 | 6.8 to 7.1 | 20.7 | 40.0 |
| Memory pressure | Idle 20 s or more | Flameshot | 20 | 16.1 | 8.0 to 20.7 |  | 22.3 |
| Memory pressure | Idle 20 s or more | Splat | 20 | 7.2 | 6.8 to 7.9 |  | 23.7 |

### Linux: memory of the program, in MiB, after each number of captures

| Condition | Program | 0 | 1 | 10 | 25 | 50 | +15 s | Peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Flameshot, run 1 | 5.50 | 7.48 | 10.00 | 10.02 | 10.00 | 10.00 | 102.3 |
| No memory pressure | Splat, run 1 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 25.9 |
| Memory pressure | Flameshot, run 1 | 5.49 | 7.46 | 10.00 | 8.22 | 8.47 | 8.47 | 110.1 |
| Memory pressure | Flameshot, run 2 | 5.42 | 7.39 | 9.94 | 9.94 | 8.36 | 8.36 | 110.2 |
| Memory pressure | Splat, run 1 | 0.36 | 0.36 | 0.33 | 0.33 | 0.34 | 0.34 | 25.9 |
| Memory pressure | Splat, run 2 | 0.62 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 26.2 |

### Linux: swap activity under memory pressure, in MiB

| Block | Swapped in | Swapped out |
| --- | ---: | ---: |
| Neither | 582 | 563 |
| Flameshot, run 1 | 422 | 522 |
| Splat, run 1 | 718 | 649 |
| Splat, run 2 | 429 | 430 |
| Flameshot, run 2 | 506 | 569 |

No outliers were removed. Captures with an ignored first drag have no startup time, and the counts above show how many remain. Their drawing and closing times are included.

### macOS: times in ms

| Run | Time | Program | n | P50 | 95% range of P50 | P95 | Max |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Run 3 | Overlay, recently used | Flameshot | 72 | 125.0 | 123.0 to 127.9 | 135.1 | 142.6 |
| Run 3 | Overlay, recently used | Splat | 72 | 257.3 | 254.5 to 263.4 | 289.8 | 351.9 |
| Run 3 | Overlay, recently used | Splat, earlier build | 72 | 328.4 | 325.5 to 331.8 | 361.7 | 429.3 |
| Run 3 | Overlay, idle 30 s or more | Flameshot | 12 | 143.7 | 126.4 to 159.4 |  | 164.6 |
| Run 3 | Overlay, idle 30 s or more | Splat | 12 | 274.8 | 257.4 to 288.4 |  | 330.8 |
| Run 3 | Overlay, idle 30 s or more | Splat, earlier build | 12 | 357.0 | 340.6 to 371.3 |  | 430.2 |
| Run 3 | Closing, recently used | Flameshot | 72 | 216.8 | 212.4 to 219.3 | 231.5 | 240.7 |
| Run 3 | Closing, recently used | Splat | 72 | 33.1 | 31.8 to 34.1 | 43.2 | 49.5 |
| Run 3 | Closing, recently used | Splat, earlier build | 72 | 33.9 | 32.5 to 35.3 | 41.7 | 43.0 |
| Run 3 | Closing, idle 30 s or more | Flameshot | 12 | 219.1 | 204.9 to 221.7 |  | 237.3 |
| Run 3 | Closing, idle 30 s or more | Splat | 12 | 35.8 | 28.3 to 38.5 |  | 45.2 |
| Run 3 | Closing, idle 30 s or more | Splat, earlier build | 12 | 30.6 | 25.8 to 34.1 |  | 41.1 |
| Run 3 | Drawing | Flameshot | 10,080 | 19.0 | 17.2 to 19.9 | 23.7 | 41.9 |
| Run 3 | Drawing | Splat | 10,080 | 9.3 | 8.8 to 9.9 | 13.7 | 413.3 |
| Run 3 | Drawing | Splat, earlier build | 10,080 | 9.4 | 8.8 to 9.9 | 14.6 | 431.5 |
| Run 1 | Overlay, recently used | Splat, earlier build | 140 | 337.2 | 334.0 to 341.9 | 385.3 | 438.1 |
| Run 1 | Closing, recently used | Flameshot | 140 | 221.7 | 220.1 to 223.4 | 233.8 | 246.3 |
| Run 1 | Closing, recently used | Splat, earlier build | 140 | 36.5 | 34.9 to 37.7 | 42.8 | 50.1 |
| Run 1 | Drawing | Flameshot | 19,200 | 20.4 | 19.9 to 21.3 | 25.0 | 43.3 |
| Run 1 | Drawing | Splat, earlier build | 19,200 | 9.2 | 8.8 to 9.7 | 13.0 | 1646.2 |

### macOS: first drags that worked, run 3

| First drag, ms after the overlay | 0 | 500 | 600 | 700 | 800 | 900 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Flameshot | 0 of 24 | 0 of 12 | 6 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| Splat | 24 of 24 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| Splat, earlier build | 24 of 24 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |

### macOS: memory of the program in run 1, in MiB, after each number of captures

| Program | 0 | 1 | 10 | 25 | 50 | Later | Peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flameshot, block 1 | 15.3 | 65.0 | 72.1 | 72.7 | 259.1 | 258.9 | 367.7 |
| Flameshot, block 2 | 15.2 | 64.9 | 72.6 | 73.3 | 268.5 | 268.2 | 388.1 |
| Splat, earlier build, block 1 | 8.5 | 8.6 | 9.7 | 10.3 | 10.3 | 10.1 | 27.5 |
| Splat, earlier build, block 2 | 8.4 | 8.5 | 9.6 | 10.3 | 10.3 | 10.1 | 25.2 |
