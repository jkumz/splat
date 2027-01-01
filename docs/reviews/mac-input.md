# Input methods on macOS

Two reviewers read Qt, Chromium, WebKit, Firefox, SDL, GLFW, winit, Zed, iTerm2 and Ghostty, and Apple's pages, on 2026-12-29. Nothing here was run on a Mac by them.

## Options

| Way | For | Against |
| --- | --- | --- |
| A view of my own with `NSTextInputClient` (chosen) | what every program that draws its own text does; also gives the emoji palette | 13 methods, answered from callbacks |
| A hidden `NSTextView` | Apple's own answers | its state has to be kept equal to mine; loads the whole text system |
| `UCKeyTranslate` only (before) | small | no Chinese, Japanese, Korean |

## What follows for Splat

1. Give a key to `[inputContext handleEvent:]`. Its callbacks come before it returns. Apply only what they say. Acting on the raw key as well is the most common bug: Backspace deletes twice, Return commits and starts a line (Qt, SDL, Cursor's report).
2. The raw key counts when `doCommandBySelector:` came, or when nothing came, the call said NO and nothing was being composed (Qt, winit).
3. Keys with Command do not go there (Zed's Cmd keys were eaten on other layouts).
4. One key may bring several `insertText:` (Korean syllable, then space; Firefox bug 1317906), and they may come without any key (palette, clicked candidate).
5. `replacementRange` is a range of my text. `NSNotFound` means the marked text, else the selection. Without this, press-and-hold gives "eé" and Hanja come twice.
6. `selectedRange` must give the caret, not `NSNotFound`; Korean polls it before the call returns, so the text must change inside the callback.
7. Ranges count UTF-16 units and may lie outside: clamp (winit saw it with Pinyin).
8. `setMarkedText:` brings a plain or an attributed string. An underline thicker than single marks the clause being converted. An empty string ends composing.
9. When typing ends, keep the marked text as typed, then `discardMarkedText` before the window goes.
10. `windowLevel` must answer, or candidates open behind a window as high as mine (1000). Some input methods of others ignore it and stay hidden; Apple's own work at 1000 (BopoMola measured 1001).
11. The palette may take the keyboard from the window and still send text to the first responder. Do not end anything on that. Its mouse and key events belong to AppKit.
12. GLFW turns the press-and-hold popup off for its own process, with `registerDefaults:`. It would open behind my window, and a held key would seem dead.

## Only a Mac can tell

Composing while another program is the active one, the first key after typing starts, candidates of Apple's Pinyin and Japanese at level 1000, the palette, the memory all this takes.
