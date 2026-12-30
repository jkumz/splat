# Benchmarks

[**Read this as a web page**](https://jkumz.github.io/splat/benchmarks/), or below.

<a href="https://jkumz.github.io/splat/benchmarks/">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/report-dark.png">
  <img alt="The start of the report, with a summary of the results. The same numbers are in the table below." src="docs/benchmarks/report-light.png">
</picture>
</a>

**Splat starts a screenshot in about 95 ms and peaks at a quarter of Flameshot's memory.**

A benchmark of two screenshot programs on Linux X11, with and without memory pressure. Splat closed more slowly in one of four conditions, and swap activity showed no clear difference.

| Lower is better | Flameshot | Splat | Splat is |
| --- | ---: | ---: | ---: |
| Peak memory, MiB, memory pressure | 110 | 26 | 76% lower |
| Idle memory, MiB, after 50 captures | 8.4 to 10.0 | 0.3 to 0.4 | 8 to 10 MiB lower |
| Startup, recently used, ms, no memory pressure | 219 | 96 | 2.3× faster |
| Startup, idle, ms, memory pressure | 503 | 94 | 5.4× faster |
| Drawing, ms, no memory pressure | 1.2 | 0.7 | 0.5 ms faster |
| Closing, idle, ms, no memory pressure | 8 | 21 | 13 ms slower |

## Environment

- Virtual machine, 4 cores of an Intel Xeon at 2.1 GHz, 16 GB of memory, no graphics card
- Ubuntu 24.04, Linux 6.18, X11 on a virtual 3840 × 2160 display
- Splat 0.1.0, an earlier build
- Flameshot 13.3.0, Qt 6.4.2
- One session of 49 minutes, 30 December 2026

Times are medians. The results describe this machine and a virtual display. They do not predict macOS, Wayland or a computer with a graphics card.

The macOS benchmark has not run yet.

## Splat uses a quarter of the memory at its peak and stays below 1 MiB when idle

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

## Splat was ready to select in under half the time in every condition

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

## Both programs draw within about 1 ms, and closing times fall into two groups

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

## Splat's costs: slower closing after idle time, and a copied picture on disk

- **Closing after idle time, without memory pressure:** 21 ms for Splat against 8 ms for Flameshot. The difference is 13 ms, with a 95% range of 3 to 14 ms. With memory pressure the order reverses, with 7 ms for Splat and 16 ms for Flameshot.
- **Slowest drawing results:** Splat's single worst position was 1 to 2 ms slower than Flameshot's in both conditions.
- **A copied picture is a file:** Splat keeps it in a temporary file, not in its own memory. That lowers its memory numbers and uses disk space instead.

### Swap activity: no clear difference

The helper program that creates the pressure caused most of the swapping. Splat's two runs differ from each other by more than the programs do, and the baseline without a screenshot program lies among them.

**Swap activity of the whole system, under memory pressure**<br>MiB per block of 50 captures, or the same time without captures. One mark is one block.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/benchmarks/swap-dark.svg">
  <img alt="Swap activity in five blocks" src="docs/benchmarks/swap-light.svg">
</picture>

### Reliability

Neither program crashed or lost a copied picture. Flameshot ignored the first drag in 133 captures, Splat in none. The test starts to drag about 1 ms after the overlay appears, faster than a person can. In a separate check, none of 25 drags that started 100 ms later were ignored.

## How the measurements were made

A separate program sends keys and mouse movements to the X server. The X server reports each change on the screen, and the program reads one row of pixels and notes the time. Neither screenshot program reports its own times. The program's own delay, measured with a window of its own, was 0.6 ms at the median and at most 1.4 ms at P99.

### Conditions

- **Recently used:** the capture follows another one by the same program within seconds.
- **Idle 20 s or more:** the other program had its turn in between, and a turn lasts at least 20 s. The exact idle time of each capture was not recorded.
- **Memory pressure:** both programs share a limit of 1 GiB with a helper that keeps 1.25 GiB of random data in use, so Linux has to move memory to a swap file all the time.

### Order and samples

- **Timing:** 20 rounds without pressure, then 20 with it. In each round Flameshot took one idle and seven recent captures, and then Splat did the same. Each capture draws one line of 120 pen positions.
- **Memory and swap:** blocks of 50 copied captures with only one program running. There was one block for each program without pressure. With pressure there were two each, in the order Flameshot, Splat, Splat, Flameshot, after one block without either.
- **What counts as independent:** captures in one round and positions in one stroke are related. The 95% ranges therefore draw whole rounds again, not single captures. All rounds come from one session on one machine, so the ranges do not cover differences between machines or days.

### Setup differences

Both programs had the same pen colour and width, and notifications were off. Flameshot has no hotkey of its own on Linux, so the window manager openbox started `flameshot gui` on Ctrl+Print while Flameshot also waited in the background. Splat waits for the Print key itself. The time to start that extra program is part of Flameshot's startup.

### Limits

- Flameshot always went first in a round, and the rounds with pressure always came after the rounds without it.
- After the pressure ended, two more rounds gave Flameshot 215 ms when recently used (9 captures) and 237 ms after idle time (1 capture). These are too few for more than a plausibility check.
- The idle conditions have 13 to 20 captures. The tables give their maximum and leave P95 empty. No startup or closing condition has enough captures for a P99.
- The test does not cover macOS, Wayland, KDE, GNOME, a real display, several displays, other drawing tools, or processor and battery use.

## Detailed results

### Startup, hotkey to interactive, in ms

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

### Drawing, in ms

| Condition | Program | Positions | P50 | P95 | P99 | Max |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Flameshot | 19,200 | 1.2 | 1.6 | 2.6 | 21.3 |
| No memory pressure | Splat | 19,200 | 0.7 | 1.0 | 1.4 | 22.3 |
| Memory pressure | Flameshot | 19,200 | 1.2 | 1.6 | 2.1 | 10.7 |
| Memory pressure | Splat | 19,200 | 0.7 | 1.0 | 1.3 | 12.7 |

### Closing, Escape to dismissed, in ms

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

### Memory of the program, in MiB, after each number of captures

| Condition | Program | 0 | 1 | 10 | 25 | 50 | +15 s | Peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No memory pressure | Flameshot, run 1 | 5.50 | 7.48 | 10.00 | 10.02 | 10.00 | 10.00 | 102.3 |
| No memory pressure | Splat, run 1 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 25.9 |
| Memory pressure | Flameshot, run 1 | 5.49 | 7.46 | 10.00 | 8.22 | 8.47 | 8.47 | 110.1 |
| Memory pressure | Flameshot, run 2 | 5.42 | 7.39 | 9.94 | 9.94 | 8.36 | 8.36 | 110.2 |
| Memory pressure | Splat, run 1 | 0.36 | 0.36 | 0.33 | 0.33 | 0.34 | 0.34 | 25.9 |
| Memory pressure | Splat, run 2 | 0.62 | 0.35 | 0.35 | 0.35 | 0.35 | 0.35 | 26.2 |

### Swap activity under memory pressure, in MiB

| Block | Swapped in | Swapped out |
| --- | ---: | ---: |
| Neither | 582 | 563 |
| Flameshot, run 1 | 422 | 522 |
| Splat, run 1 | 718 | 649 |
| Splat, run 2 | 429 | 430 |
| Flameshot, run 2 | 506 | 569 |

No outliers were removed. Captures with an ignored first drag have no startup time, and the counts above show how many remain. Their drawing and closing times are included.
