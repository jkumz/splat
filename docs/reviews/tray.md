# Tray, menu, notifications and service activation
This continues `docs/reviews/x11-dbus.md` and does not repeat it. Research only, no product code.

## Evidence labels
- **[ran]** I ran the real program in a container against a small fake item (raw D-Bus, Python) and logged every call.
- **[read]** I read the source on the default branch, fetched on 2026-12-29. Versions there can be newer than the ones I ran.
- **[known]** General knowledge. I did not check it here.

| Program | Status |
| --- | --- |
| xfce4-panel 4.18.4 (Xvfb), Waybar 0.9.24 and swaybar 1.9 (headless sway), KDE Plasma 5.27 tray (Xvfb), GNOME Shell 46 with AppIndicator extension 58 (headless) | ran and read |
| dunst 1.9.2 (Xvfb), mako 1.8.0 (headless sway), KDE `plasma_waitforname` | ran and read |
| quickshell, eww, ironbar, snixembed, i3bar, stalonetray, ksni, KDE/GNOME/XFCE/swaync notification servers | read only |

polybar, tint2 and other bars were not checked. snixembed: I read the 0.3.3 fork at github.com/BYT0723/snixembed, because the original on git.sr.ht was blocked by the network. Building and running it was refused by the permission system, so I did not run it.

## Decisions
1. Register the **unique bus name** with `org.kde.StatusNotifierWatcher` only. Do not own `org.kde.StatusNotifierItem-PID-N`.
2. Serve the item at `/StatusNotifierItem` and the menu at `/MenuBar`.
3. Set `ItemIsMenu` to **false explicitly**. Left click captures, right click opens the menu, and the first menu entry is also "capture".
4. Send `IconPixmap` only (22 and 44 px). Leave `IconName` empty.
5. Use a flat menu with no submenus. Report `Version` 2. Always answer `AboutToShow` with false.
6. Re-register on every non-empty new owner of the watcher name.
7. No XEmbed fallback. Document snixembed for i3bar and similar trays.
8. Send notifications from the resident, asynchronously, one in flight, no actions in v1.
9. Install a D-Bus activation file without `SystemdService`, and an autostart `.desktop` file.

## 1. Registration
**What the watchers accept**
- KDE accepts a bus name, and then assumes the path `/StatusNotifierItem`. It also accepts a string starting with `/`, and then uses the sender as the name. [read] github.com/KDE/plasma-workspace `statusnotifierwatcher/statusnotifierwatcher.cpp`
- GNOME accepts a path, a name, or both joined. [read] github.com/ubuntu/gnome-shell-extension-appindicator `statusNotifierWatcher.js`
- XFCE accepts a path or a name. Anything else gives the error "Invalid bus name". [read] github.com/xfce-mirror/xfce4-panel `plugins/systray/sn-backend.c`
- The unique name worked in KDE, GNOME, XFCE, Waybar and swaybar. The path form and the `PID-N` name also worked in XFCE. [ran]

**Unique name or `PID-N`?** The unique name needs no extra `RequestName` and no second name to track. No host that I read requires the `PID-N` name.

**`org.kde.*` or `org.freedesktop.*`?** Only swaybar serves the freedesktop names, and it serves the KDE names too. [read] github.com/swaywm/sway `swaybar/tray/watcher.c`, `host.c`. Registering with both would show two icons in swaybar, because it treats the two as different items. Use `org.kde.*` only.

**Order at startup**
1. Make both objects ready to answer.
2. `AddMatch` for `NameOwnerChanged` with `arg0='org.kde.StatusNotifierWatcher'`.
3. Call `RegisterStatusNotifierItem` with the `NO_AUTO_START` flag (0x2).
4. Answer incoming calls before the registration reply arrives. In GNOME, `GetAll` came before the reply. [ran]

**Rules**
- With `NO_AUTO_START` and no watcher, the error is `NameHasNoOwner`. [ran] The earlier review recorded `ServiceUnknown` without the flag. Treat both as "no tray now", not as a failure.
- A slow reply is not a failure. GNOME delays it until the shell has started. [read] `statusNotifierWatcher.js`
- Register again whenever the new owner is non-empty, even if the old owner was non-empty too. Waybar takes the name with replacement allowed, so the owner can change directly. [read] github.com/Alexays/Waybar `src/modules/sni/watcher.cpp`
- Late start and restart both worked with Waybar: item first, bar 1 s later, bar killed, bar started again. The item registered each time. [ran]
- Ignore `IsStatusNotifierHostRegistered`. KDE, quickshell and snixembed always say true. [read] The item can only wait in either case.
## 2. The item
### What each host does
| Host | Reads properties with | Left | Middle | Right | Wheel |
| --- | --- | --- | --- | --- | --- |
| KDE 5.27 [ran] | `GetAll` | `Activate` | `SecondaryActivate` | menu | `Scroll(120,"Vertical")` |
| GNOME + ext 58 [ran] | `GetAll`, then `Introspect` | single: menu after a delay; double: `Activate` | `SecondaryActivate` | menu | `Scroll` [read] |
| XFCE 4.18 [ran] | `GetAll` | `Activate` | `SecondaryActivate` | menu | `Scroll(-1,"vertical")` |
| Waybar 0.9.24 [ran] | `GetAll` | `Activate` | `SecondaryActivate` | menu | `Scroll` [read] |
| swaybar 1.9 [ran] | eight `Get` calls | `Activate` | `SecondaryActivate` | **`ContextMenu`, no menu** | `Scroll` [read] |
| quickshell, eww, ironbar, snixembed [read] | mostly `GetAll` | `Activate` | varies | menu | varies |

- swaybar has no dbusmenu support; the source says "TODO menu". [read] `swaybar/tray/item.c`. An item can draw its own menu on `ContextMenu`. I advise doing nothing in v1, because left click still captures.
- KDE and GNOME call `ProvideXdgActivationToken(s)` before clicks. KDE 5.27 does this on X11 too, with an empty string. [ran] `UnknownMethod` is harmless. On Wayland the token is useful, so accept it later.
- Wheel units differ (120 or 1), so ignore `Scroll`. XFCE sends some clicks with `NO_REPLY_EXPECTED`. [ran] Do not reply when that flag is set.
### Missing properties
| Missing or wrong | Result |
| --- | --- |
| `Id` | XFCE: no icon [ran]. GNOME: never ready, retries three times [read] `appIndicator.js` |
| `Menu` | GNOME: never ready [read]. XFCE: icon and `Activate` work, no menu [ran] |
| `Status` | GNOME and Waybar: hidden [ran]. XFCE: shown [ran] |
| `Category` | Waybar master: removed [read] `src/modules/sni/item.cpp`. Waybar 0.9.24: logged as invalid but worked [ran] |
| `ItemIsMenu` | **XFCE and Waybar assume true**, so left click opens the menu and `Activate` never comes [ran] |
| `GetAll` returns an error | KDE marks the item invalid; GNOME destroys it [read] |
### ItemIsMenu
- `true` makes XFCE open the menu on left click. [ran]
- KDE 5.27 ignored `true` and still sent `Activate`. [ran] KDE master respects it. [read] plasma-workspace `applets/systemtray/qml/StatusNotifierItem.qml`
- GNOME does not use it. [read] It looks for `Activate` in the introspection data instead.
### GNOME click choice
- **A.** Introspection lists `Activate`: single click opens the menu after the double-click delay, double click captures.
- **B.** Introspection omits `Activate`: single click opens the menu at once, double click only opens and closes it.

I ran both, and I recommend A. It is honest, and capture stays available on the icon. Capture is also the first menu entry. Choose B only if the delay annoys users more than the lost shortcut. `Introspect` on `/` should list both child nodes. After it starts, GNOME also searches all bus names for items it missed. [read] `tools/busAnalyzer.js`

### Icon
- **Do not send an `IconName` that is not installed.** GNOME shows three dots and never uses the pixmap. [ran] KDE and XFCE do use the pixmap. [ran]
- Data is width, height, then ARGB bytes in big-endian order with straight alpha. KDE uses `Format_ARGB32`. [read] `statusnotifieritemsource.cpp`. swaybar draws the bytes as premultiplied. [read] Fully opaque or fully clear pixels look the same in both, so prefer hard edges or accept slightly bright edges in swaybar.
- Send square images. swaybar needs them. [read]
- XFCE and Waybar take the largest image and shrink it. GNOME takes the smallest that is large enough. [read] So the 44 px image must still look good when shrunk.
- 22 + 44 px is 9,680 bytes of pixels. The full `GetAll` reply was **10,209 bytes** with a short title and tooltip. [ran] It fits in 16 KiB. Adding a 48 px image (9,216 bytes) does not.
- Pixmaps carry no theme colour. Use an icon that reads on both dark and light panels, for example a coloured glyph with an outline.
- The alternative is an installed `-symbolic` name. It follows the theme, but fails in GNOME when the file is missing. A packaged build could add it later, after checking for the file.
## 3. The menu
### Calls observed
| Host | Load | Open | Click |
| --- | --- | --- | --- |
| KDE 5.27 [ran] | `GetLayout(0,1,[])` | `AboutToShow(0)`, `Event(0,"opened","",0)` | `Event(1,"clicked","",0)` |
| GNOME ext 58 [ran] | `GetLayout(0,-1,["type","children-display"])`, `AboutToShow(0)`, `GetGroupProperties([1..4],[])` | `Event(0,"opened",int32 0,0)`, `AboutToShow(0)` | `Event(1,"clicked",int32 0,time)` |
| XFCE, Waybar (libdbusmenu) [ran] | `GetAll`, `GetLayout(0,-1,[6 names])`, `GetGroupProperties([0..4],[])` | Version 3: `AboutToShowGroup`. Version 2: `AboutToShow` | Version 3: `EventGroup`. Version 2: `Event` |
### What must be answered
- `GetGroupProperties` is **mandatory**. If it fails, XFCE never opens the menu. [ran] GNOME gets its labels only from it. [ran] Answer for every requested id, including 0. An empty id list means all items.
- `GetLayout` may ignore the property filter and the depth, because the menu is flat. [read] `libdbusmenu-glib/client.c` in Ubuntu libdbusmenu 18.10. My fake item did apply the filter.
- If `GetLayout` fails, XFCE has no menu but `Activate` still works. [ran]
- `Version` 2 removes both group methods from the required set. It passed in XFCE. [ran] If you prefer Version 3, add `AboutToShowGroup(ai)->(aiai)` and `EventGroup(a(isvu))->(ai)`.
- The `Event` data variant differs in type (string or int32). Skip it without checking the type. Act only on `clicked`, and ignore `opened`, `closed`, `hovered` and unknown ids.
### Changes to the menu
- GNOME does **not** re-read a changed label when only `LayoutUpdated` is sent. It kept the old text. [ran] Give changed entries new ids, or also send `ItemsPropertiesUpdated`. XFCE did re-read. [ran]
- Increase the revision on every change. libdbusmenu fetches again only if its own revision is lower. [read] `client.c`
- KDE's importer ignores the next `LayoutUpdated` after `AboutToShow` returned true. [read] plasma-workspace `libdbusmenuqt/dbusmenuimporter.cpp`; github.com/iovxw/ksni contains a workaround. So always return false, and avoid submenus.
- For monitors, use flat entries such as "Capture HDMI-1". On a monitor change, give them fresh ids, add 1 to the revision and send `LayoutUpdated(revision, 0)`.
- An underscore marks a shortcut letter. Write `__` for a real one. `Quit __now` showed as "Quit _now" in KDE and GNOME. [ran]
### Capture from a menu click
`clicked` can arrive while the host's menu still holds the pointer or is still on screen. In GNOME, `clicked` came before `closed`. [ran] In KDE, `closed` came first, in the same 10 ms. [ran] After a menu click, wait a short time (suggest 150 ms; chosen, not measured), then grab, and retry if the grab fails. Left click does not have this problem.

## 4. Minimum set that works in all hosts
"All hosts" means those in the evidence table. swaybar never shows a menu. **We call** `RegisterStatusNotifierItem`, in `s` (our unique name), out empty. Destination and interface `org.kde.StatusNotifierWatcher`, path `/StatusNotifierWatcher`.

**We serve at `/StatusNotifierItem`, interface `org.kde.StatusNotifierItem`**

| Property | Type | Value |
| --- | --- | --- |
| `Category`, `Status` | `s` | `ApplicationStatus`, `Active` |
| `Id`, `Title`, `IconName` | `s` | short fixed id, program name, empty |
| `IconPixmap` | `a(iiay)` | 22 and 44 px |
| `ToolTip` | `(sa(iiay)ss)` | `("", [], title, "")` |
| `ItemIsMenu` | `b` | false, always sent |
| `Menu` | `o` | `/MenuBar` |

| Method | In | Out | Action |
| --- | --- | --- | --- |
| `Activate` | `ii` | empty | capture |
| `SecondaryActivate`, `ContextMenu` | `ii` | empty | none in v1 |
| `Scroll` | `is` | empty | none |

Signals, only if the icon or status changes: `NewIcon` (empty), `NewStatus` (`s`).

**We serve at `/MenuBar`, interface `com.canonical.dbusmenu`**

| Member | In | Out |
| --- | --- | --- |
| `GetLayout` | `iias` (parent, depth, names) | `u(ia{sv}av)` |
| `GetGroupProperties` | `aias` | `a(ia{sv})` |
| `AboutToShow` | `i` | `b` = false |
| `Event` | `isvu` | empty |
| property `Version` | | `u` = 2 |
| properties `Status`, `TextDirection`, `IconThemePath` | | `s` = `normal`, `s` = `ltr`, `as` = empty |
| signal `LayoutUpdated` | | `ui` (revision, parent 0) |

Item properties: root has `children-display` `s` = `submenu`. Entries have `label` `s`. Separators have `type` `s` = `separator`. Use exact types, because GNOME checks them. [read] `dbusMenu.js`

**We serve on both objects**
- `org.freedesktop.DBus.Properties`: `Get` `ss` -> `v`, `GetAll` `s` -> `a{sv}`
- `org.freedesktop.DBus.Introspectable`: `Introspect` -> `s`, also on `/`
- `org.freedesktop.DBus.Peer`: `Ping`
- Everything else: `UnknownMethod`, `UnknownInterface` or `UnknownProperty`, unless no reply is expected

Largest messages seen: 10,225 bytes out and 248 bytes in. [ran]

## 5. No tray, and XEmbed-only trays
i3bar's tray only handles XEmbed docking. [read] github.com/i3/i3 `i3bar/src/xcb.c`. stalonetray has no StatusNotifierItem support in the source I read. [read] github.com/kolbusa/stalonetray

| Option | For | Against |
| --- | --- | --- |
| Raw XEmbed icon | works in i3bar with no extra program | second tray path: selection owner tracking, docking, drawing, background, resize; no menu without drawing one |
| snixembed (**recommended**) | no product code; gives icon, left click and menu [read] | the user installs and starts it; it cannot run beside another watcher |

Recommendation: no raw XEmbed. With no tray, the hotkey and the D-Bus service still work. Say this once in the log, and mention snixembed in the user documentation. Add XEmbed later only if users ask. snixembed sends `Activate(0,0)`, so do not use the click position. [read] `proxyicon.vala`

## 6. Notifications
**Call:** `org.freedesktop.Notifications.Notify`, `susssasa{sv}i` -> `u`, path `/org/freedesktop/Notifications`. A typical message was 340 bytes at most. [ran]

| Argument | Value |
| --- | --- |
| app_name, replaces_id, app_icon | program name, last id or 0, empty |
| summary, body | short text; escape `&`, `<`, `>` in the body, because servers may read markup [known] |
| actions | empty |
| hints | `urgency` `y`, `desktop-entry` `s`; `transient` `b` only when true |
| expire_timeout | -1 |

**Server quirks**
- A wrong type for `urgency` (a string) makes mako reject the whole call with `AccessDenied`. dunst accepts it. [ran] Always use type `y`.
- An unknown `replaces_id` is safe. dunst returned the same number, and mako made a new id. [ran] Always store the returned id.
- GNOME gives an error if `replaces_id` belongs to another connection. [read] github.com/GNOME/gnome-shell `js/dbusServices/notifications/`. Reset the id when the server's owner changes.
- KDE rejects an identical notification within 1 s with `ExcessNotificationGeneration`. [read] plasma-workspace `libnotificationmanager/server_p.cpp`. Ignore this error.
- xfce4-notifyd treats the **presence** of `transient` as true. [read] github.com/xfce-mirror/xfce4-notifyd. Omit the hint instead of sending false.
- GNOME removes an app's notifications when the sender leaves the bus. [read] `js/ui/notificationDaemon.js`. So the resident must send them, not the short-lived capture child.
- A missing `image-path` file was accepted by dunst and mako. [ran] `image-path` can show a thumbnail cheaply. Never send `image-data`; it does not fit in 16 KiB.

**Actions** ("open", "copy path"): not in v1. They need signal handling, state for each id, and opening a file. Without them, GNOME activates the app on click. [read] That makes the `.desktop` file matter: starting it a second time must be harmless.

**No server, and slow activation**
- No server and `NO_AUTO_START`: `NameHasNoOwner` at once. With the dunst file, dunst started and replied in 0.01 s. With only the mako file and no Wayland: `NoReply` at once. [ran]
- Only KDE's file, no server: error after 25 s on my test bus. [ran] The stock limit is 120 s (dbus `bus/session.conf.in`), and KDE's helper waits up to 60 s. [read]
- Only KDE's file, and dunst starts 5 s later: delivered, with the reply at 5.01 s. [ran] So a machine with KDE files installed that runs i3 can hold a reply for a minute.

**Client rule**
1. Send with auto-start allowed. Never wait for the reply. Match it later by serial number.
2. Keep one call in flight. While it is unanswered, keep only the newest pending message.
3. Accept a reply at any time up to 130 s, then forget it. Any error means "not shown", and the capture has still succeeded.

Rule 2 matters because the bus delivers all queued messages when a server finally appears. [read] dbus `bus/activation.c`. Without it, old notifications come in a burst.

## 7. Activation file and autostart
`/usr/share/dbus-1/services/<bus name>.service`, or the user's `~/.local/share/dbus-1/services/`:
```
[D-BUS Service]
Name=<bus name>
Exec=/usr/bin/<program> <resident option>
```
- Name the file after the bus name. The specification asks for this in session directories. [read] dbus `doc/dbus-specification.xml`
- `Exec` needs an absolute path. A user install must write its real path.
- **Without `SystemdService` (recommended):** one file that works everywhere, but no systemd restart or per-unit log.
- **With it and a user unit:** restart, log and ordering, but it needs `graphical-session.target` and a correct environment. Many i3 setups lack these. [known]

**Races**
- An activated program gets the bus's environment, not the caller's. In my first KDE run the bus started before `DISPLAY` was set, and the activated helpers aborted. [ran] If the resident has no `DISPLAY` (or later `WAYLAND_DISPLAY`), it must exit at once with a clear message. Documentation can mention `dbus-update-activation-environment DISPLAY XAUTHORITY` for hand-made sessions. [known]
- Autostart and activation can start two copies. Call `RequestName` with `DO_NOT_QUEUE` (0x4). The one that does not get the name exits with 0.
- Prepare the capture object **before** `RequestName`, because queued calls arrive as soon as the name is owned.
- Autostart uses a plain `Exec` of the resident in `/etc/xdg/autostart/` or `~/.config/autostart/`. Do not add a delay. The watcher rule in section 1 handles a panel that starts later. i3 does not read this directory itself [known], so document an `exec` line.

**When to use `NO_AUTO_START`:** set it for the tray watcher and for "is it running?" or "quit" commands. Leave it off for notifications, and for capture commands to our own resident, so that they start it.

## 8. Test plan
**Automatic, with fakes (private bus from `dbus-run-session`)**
1. Fake watcher that accepts, rejects, never answers, or answers after 5 s. The item answers `GetAll` in every case.
2. Watcher order: absent then present; vanish and return; direct change from one owner to another. Expect one registration for each new owner.
3. Fake hosts that replay the exact call sequences from sections 2 and 3 for KDE, GNOME, libdbusmenu and swaybar. Compare the replies with stored bytes.
4. Hostile calls: wrong signature, unknown id, unknown property, `NO_REPLY_EXPECTED`, a very long filter list, a 16 KiB message. Expect an error or silence, never an exit.
5. The `GetAll` reply stays below 16 KiB with the longest title. A menu change gives new ids, a larger revision and one `LayoutUpdated`.
6. Fake notification server: normal, error, never answers, answers after 30 s, owner changes. Ten quick captures give at most two messages while one is unanswered. The poll loop must keep serving calls.
7. Activation: private service directory; two clients at once give one resident; no `DISPLAY` gives a quick error.

**Real hosts, headless (all of these worked in my container)**

| Host | How |
| --- | --- |
| XFCE (**run this in CI**) | Xvfb, `xfce4-panel`, `xdotool` clicks |
| Waybar, swaybar | `WLR_BACKENDS=headless sway`; needs a virtual pointer client for clicks |
| GNOME | `gnome-shell --headless --wayland --no-x11 --virtual-monitor 800x400 --unsafe-mode`; a private system bus with `python3-dbusmock` logind and upower; clicks through `org.gnome.Shell.Eval` |
| KDE | start Xvfb **before** the bus, then `kded5` and `plasmawindowed org.kde.plasma.systemtray` |

For notifications, use dunst on Xvfb and mako on headless sway. For each tray host: icon visible in a screenshot, left click captures (double click in GNOME), right click then first entry captures, and the bar can restart.

**By hand before release:** a normal KDE 6 and a GNOME desktop, i3bar with snixembed, light and dark panels, and scaling at 200%.

## 9. Not settled
- KDE Plasma 6 was read, not run. KDE, GNOME and XFCE notification servers were read, not run.
- The 150 ms delay after a menu click is a guess. Real grabs, and icons with partly transparent pixels, were not tested.
- In one XFCE run with two quick menu updates, two clicks did not arrive. I did not find the cause, and it did not repeat with a single update.
- During testing the container ran out of processes for a few minutes. I did not find the cause. Separately, my KDE test logged thousands of activations of `org.bluez.obex`, so give KDE tests a time limit.
