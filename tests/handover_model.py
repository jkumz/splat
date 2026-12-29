"""All orders of events around handing over a picture, checked one by one. Usage:
handover_model.py [BUG]. Bugs: door, time, early, nolock, nopend, nostop. With a bug it must fail.

Actors: the resident (R), its capture (C), one capture from the command line (L), and up to two
holders. Pictures are numbered by when a program takes them over, since that is the time it owns
the clipboard from; 1 is the user's old one. Any program may be killed at any step, once in all."""
import sys
from collections import deque, namedtuple
BUG = sys.argv[1] if len(sys.argv) > 1 else ""
# res: up, quit, gone. c and l: what a capture does. lock: who selects. clip: (owner, picture).
# said: the newest picture that somebody reported as copied. next: number of the next picture.
S = namedtuple("S", "res c l lock clip old holders said next pend presses kills lost")
START = S("up", "-", "-", "-", ("R", 1), 0, (), 1, 2, 0, 3, 1, "")
IDLE = ("-",)

def own(s, who, picture, passed=False):
    """The display refuses an owner whose time lies before the present owner's."""
    if passed and picture < s.clip[1] and BUG != "time":
        return s, False
    return s._replace(clip=(who, picture)), True

def steps(s):
    out = []
    add = lambda name, t: out.append((name, t))
    if s.presses:
        less = s._replace(presses=s.presses - 1)
        if s.res == "up" and s.c == "-":
            add("press", less._replace(c="start"))
        if s.res == "up" and s.c != "-" and s.lock != "C":
            add("late press", less._replace(pend=1) if BUG != "nopend" else less._replace(lost="press"))
        if s.l == "-":
            add("command line", less._replace(l="start"))
    for who, now in (("C", s.c), ("L", s.l)):
        put = lambda t, state, w=who: t._replace(**{w.lower(): state})
        if now == "start":
            free = s.lock == "-" or BUG == "nolock"
            add(who + " selects", put(s, "select")._replace(lock=who) if free else put(s, "end"))
            if not free:
                continue
        elif now == "select":
            add(who + " cancels", put(s, "end")._replace(lock="-"))
            add(who + " copies", put(s, "full")._replace(lock="-"))
        elif now == "full":
            n = s.next
            if s.res == "up" or s.res == "quit" and BUG == "door":
                t = own(s, "R", n)[0]._replace(next=n + 1)
                add(who + " gives to R", put(t, ("yes", n)))
                # R is slow. The capture waits no longer, but R still takes the picture.
                add(who + " gives up on R", put(t, "hold"))
            else:
                add(who + " finds no R", put(s, "hold"))
            if BUG == "early":
                add(who + " reports too early", put(s, ("yes", n)))
        elif now == "hold":
            n = s.next
            t = own(s, "H%d" % n, n)[0]._replace(next=n + 1)
            add(who + " starts a holder", put(t, ("yes", n))._replace(
                holders=tuple(sorted(s.holders + (n,)))))
        elif now[0] == "yes":
            add(who + " reports", put(s, "end")._replace(said=max(s.said, now[1])))
        elif now == "stopped":
            if who == "C" and s.res != "gone" and BUG != "nostop":
                add("R kills stopped C", put(s, "end")._replace(lock="-" if s.lock == who else s.lock))
        if now not in ("-", "end", "stopped") and s.kills:
            t = s._replace(kills=0, lock="-" if s.lock == who else s.lock)
            add(who + " killed", put(t, "end"))
            if who == "C":
                add("C stopped", put(s, "stopped")._replace(kills=0))
    if s.l == "end":
        add("L gone", s._replace(l="-"))
    if s.c == "end" and s.res == "up":
        add("R reaps", s._replace(c="start" if s.pend else "-", pend=0))
    if s.res == "up":
        # It closes its door, then passes the picture on, if it still has the clipboard.
        add("R quits", s._replace(res="quit", old=s.clip[1] if s.clip[0] == "R" else 0))
    if s.res == "quit":
        if s.old:
            t, good = own(s, "H%d" % s.old, s.old, passed=True)
            add("R's holder", t._replace(old=0, holders=tuple(sorted(s.holders + (s.old,))))
                if good else s._replace(old=0))
        else:
            clip = ("nobody", s.clip[1]) if s.clip[0] == "R" else s.clip
            # Its own capture is asked to end first.
            c = "end" if s.c in ("start", "select", "stopped") else s.c
            lock = "-" if s.lock == "C" and c == "end" else s.lock
            add("R gone", s._replace(res="gone", clip=clip, c=c, lock=lock))
    return out

def wrong(s):
    if s.c == "select" and s.l == "select":
        return "two selectors"
    if s.lost:
        return "a press was lost"
    # A program that was killed takes its own picture along. Nothing else may.
    if s.clip[0] == "nobody":
        return "the clipboard is empty"
    if s.clip[1] < s.said:
        return "an older picture came back"
    return ""

seen, queue, after = {START: None}, deque([START]), {}
while queue:
    s = queue.popleft()
    if wrong(s):
        path, end = [], s
        while seen[s]:
            path.append(seen[s][0])
            s = seen[s][1]
        print("BROKEN:", wrong(end), "|", " > ".join(reversed(path)))
        sys.exit(1)
    after[s] = [t for _, t in steps(s)]
    for name, t in steps(s):
        if t not in seen:
            seen[t] = (name, s)
            queue.append(t)
# While the resident is up it must always get ready for the next press without the user's help.
ready = {s for s in seen if s.res != "up" or s.c == "-"}
grown = True
helpful = ("C selects", "C cancels", "C gives", "C finds", "C starts", "C reports", "R reaps",
           "R kills", "L cancels", "L gone")
while grown:
    grown = False
    for s in seen:
        if s not in ready and any(t in ready and name.startswith(helpful) for name, t in steps(s)):
            ready.add(s)
            grown = True
stuck = [s for s in seen if s not in ready]
if stuck:
    print("STUCK:", stuck[0])
    sys.exit(1)
print(f"{len(seen)} states, {sum(map(len, after.values()))} steps, none wrong, none stuck")
print("ok")
