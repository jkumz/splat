"""Every order of events when a capture hands over one pin on macOS, where a program that answers
does not notice that nobody listens any more.

The capture sends the picture, a host says "ready" and shows nothing yet, the capture says "keep".
Sending "keep" is the moment of decision. Hosts: 0 = running already or absent, 1 = started by the
capture. Each may be slow for ever, refuse, or die at any moment.

python3 pin_model_mac.py [bug]
  old       the order used on Linux: the host shows first, then answers
  hurry     the host shows when it says "ready"
  deaf      a host never looks whether the capture is gone
"""
import sys
from collections import namedtuple

BUG = sys.argv[1] if len(sys.argv) > 1 else ""
assert BUG in ("", "old", "hurry", "deaf")
# host: absent, door (about to end), idle, ready, shown, refused, dead.
# line: what the host has said, whether "keep" was sent, whether the capture still holds its end.
Host = namedtuple("Host", "state shown")
Line = namedtuple("Line", "sent said keep held")
State = namedtuple("State", "phase target hosts lines")
EMPTY = Line(False, "", False, False)
FINAL = ("ok", "saved", "killed")


def put(pair, i, **change):
    new = list(pair)
    new[i] = pair[i]._replace(**change)
    return tuple(new)


def capture_steps(s):
    i, hosts, lines = s.target, s.hosts, s.lines
    own = State("wait", 1, put(hosts, 1, state="idle"), put(lines, 1, sent=True, held=True))
    if s.phase == "try":
        if hosts[0].state in ("idle", "door"):
            yield "send", s._replace(phase="wait", lines=put(lines, 0, sent=True, held=True))
        else:
            yield "start own host", own
    if s.phase == "wait":
        gone = hosts[i].state == "dead"
        if lines[i].said == "no" or (gone and not lines[i].said):
            yield "no", s._replace(phase="next", lines=put(lines, i, held=False))
        if lines[i].said == "ready":
            if BUG == "old":
                yield "read yes", s._replace(phase="ok")
            elif gone:  # "keep" cannot be sent to a closed socket
                yield "keep fails", s._replace(phase="next", lines=put(lines, i, held=False))
            else:
                yield "keep", s._replace(phase="ok", lines=put(lines, i, keep=True, held=False))
        yield "give up", s._replace(phase="next", lines=put(lines, i, held=False))
    if s.phase == "next":
        yield ("own host", own) if i == 0 else ("save to a file", s._replace(phase="saved"))
    if s.phase not in FINAL:
        ended = tuple(line._replace(held=False) for line in lines)
        yield "kill capture", s._replace(phase="killed", lines=ended)


def host_steps(s, i):
    host, line = s.hosts[i], s.lines[i]
    if host.state == "door":
        yield "ends", s._replace(hosts=put(s.hosts, i, state="dead"))
    if host.state == "idle" and line.sent:
        early = BUG in ("old", "hurry")
        yield "ready", s._replace(hosts=put(s.hosts, i, state="ready", shown=early),
                                  lines=put(s.lines, i, said="ready"))
        yield "refuses", s._replace(hosts=put(s.hosts, i, state="refused"),
                                    lines=put(s.lines, i, said="no"))
    if host.state == "ready":
        if line.keep:
            yield "shows", s._replace(hosts=put(s.hosts, i, state="shown", shown=True))
        elif BUG not in ("old", "deaf") and not line.held:
            yield "drops it", s._replace(hosts=put(s.hosts, i, state="refused", shown=False))
    if host.state in ("idle", "ready"):
        yield "dies", s._replace(hosts=put(s.hosts, i, state="dead", shown=False))


def steps(s):
    yield from capture_steps(s)
    for i in (0, 1):
        for name, new in host_steps(s, i):
            yield f"host {i} {name}", new


def fault(s, is_end):
    pins = sum(host.shown for host in s.hosts)
    if pins > 1:
        return "two pins"
    if not is_end:
        return None
    if s.phase not in FINAL:
        return "stuck"
    if any(host.state == "ready" and BUG != "old" for host in s.hosts):
        return "a host waits for ever"
    if s.phase == "saved" and pins:
        return "a pin and a file"
    # A host that dies after "keep" takes its pin along, as it would a second later.
    lost = any(host.state == "dead" and (line.keep or (BUG == "old" and line.said))
               for host, line in zip(s.hosts, s.lines))
    return "said yes, no pin" if s.phase == "ok" and not pins and not lost else None


start = [State("try", 0, (Host(h, False), Host("absent", False)), (EMPTY, EMPTY))
         for h in ("absent", "idle", "door")]
seen, todo, wrong = {s: None for s in start}, list(start), None
ends = set()
while todo and not wrong:
    now = todo.pop(0)
    following = list(steps(now))
    # Nobody has to die, so a state in which only that can happen is an end.
    is_end = all(name.endswith(" dies") for name, _ in following)
    if is_end:
        ends.add(now.phase)
    what = fault(now, is_end)
    if what:
        wrong = (what, now)
    for name, new in following:
        if new not in seen:
            seen[new] = (now, name)
            todo.append(new)
if wrong:
    path, at = [], wrong[1]
    while seen[at]:
        path.append(seen[at][1])
        at = seen[at][0]
    print(f"WRONG, {wrong[0]}:", ", ".join(reversed(path)))
    sys.exit(1)
assert ends == set(FINAL), ends
print(f"ok {len(seen)} states: one pin after success, none after a failure, nobody waits for ever")
