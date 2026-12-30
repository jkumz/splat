"""`splat gui` against a compositor of ours that is strict about the rules, and that lies, stops or floods.
Usage: way_gui_hostile_test.py SHOT [SEEDS]"""
import mmap, os, struct, subprocess, sys, threading, time, zlib
from concurrent.futures import ThreadPoolExecutor
import way_hostile_test as base
from way_hostile_test import W, H, message

seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 300
WINDOWS = [(20, "wl_compositor", 6), (21, "wl_subcompositor", 1), (22, "wp_viewporter", 1),
           (23, "zwlr_layer_shell_v1", 5), (24, "wl_seat", 9), (25, "wp_cursor_shape_manager_v1", 2)]
NUDGE = (26, "zwlr_virtual_pointer_manager_v1", 2)
SIGNED = lambda body: struct.unpack(f"<{len(body) // 4}i", body)
LAYOUT = subprocess.run(["xkbcli", "compile-keymap", "--layout", "us"], capture_output=True, check=True).stdout + b"\0"
ENDS = {"surface": 0, "layer": 7, "view": 0, "small": 0, "region": 0, "pointer": 1, "board": 0, "shape": 0,
        "nudger": 8, "zwlr_virtual_pointer_manager_v1": 1}

def place(x, y, wide, high, turn):
    """Where an upright pixel is in a buffer that is turned, as `wl_output.transform` says."""
    right, low = wide - 1 - x, high - 1 - y
    return [(x, y), (y, right), (right, low), (low, x), (right, y), (y, x), (x, low), (low, right)][turn]

class Desk(base.Desk):
    """Sends one drag and one Enter once the window shows its picture."""
    def __init__(self, link, rules):
        super().__init__(link, rules)
        self.state, self.views, self.busy, self.frames, self.shown = {}, {}, {}, 0, False
        self.layer = self.pointer = self.board = None
        self.deaf, self.unanswered = False, 0

    def run(self):
        super().run()
        assert self.unanswered == self.rules.get("deaf", 0)
        assert not self.rules.get("slow") or self.frames > 1, "nothing was drawn without an answer"
        # What is shown now was not changed either.
        for buffer in {state["buffer"] for state in self.state.values()} & set(self.busy):
            assert self.busy[buffer] == self.sum(buffer), "pixels changed while they are shown"

    def gone(self, number, request=None):
        kind = self.objects[number]
        if kind not in ENDS: return super().gone(number, request)
        assert request == ENDS[kind], (kind, request)
        del self.objects[number]
        self.send(message(1, 1, number))

    def on(self, target, request, body):
        kind, field = self.objects[target], lambda i: struct.unpack_from("<I", body, i * 4)[0]
        if request == ENDS.get(kind): self.gone(target, request)
        elif self.deaf and (target, request) == (1, 0) and self.layer in self.objects:
            self.make(field(0), "unanswered")
            self.unanswered += 1
            assert self.unanswered == 1, "asks again without an answer"
        elif kind == "wl_compositor":
            self.make(field(0), "region" if request else "surface")
            if not request: self.state[field(0)] = {"turn": 0, "source": None, "size": None, "buffer": 0, "next": None}
        elif kind == "wl_subcompositor":
            self.make(field(0), "small")
            assert self.objects[field(1)] == self.objects[field(2)] == "surface"
            self.state[field(1)]["parent"] = field(2)
        elif kind == "small": assert request == 1 and min(SIGNED(body)) >= 0, SIGNED(body)
        elif kind == "wp_viewporter": self.make(field(0), "view"); self.views[field(0)] = field(1)
        elif kind == "view":
            state, values = self.state[self.views[target]], SIGNED(body)
            assert min(values[:2]) >= 0 < min(values[-2:]), values
            state["source" if request == 1 else "size"] = values
        elif kind == "zwlr_layer_shell_v1":
            self.make(field(0), "layer")
            self.layer, self.window = field(0), field(1)
            assert self.objects[field(2)] == "wl_output" and field(3) == 3
            self.state[self.window]["layer"] = "new"
        elif kind == "layer":
            if request == 6:
                assert field(0) == 77
                self.state[self.window]["layer"] = "open"
        elif kind == "wl_seat":
            self.make(field(0), ["pointer", "board"][request])
            if request: self.board = field(0); self.on_board()
            else: self.pointer = field(0)
        elif kind == "wp_cursor_shape_manager_v1": self.make(field(0), "shape")
        elif kind == "shape": assert field(0) == 9 and 1 <= field(1) <= 34, "a wrong serial"
        elif kind == "zwlr_virtual_pointer_manager_v1":
            self.make(field(1), "nudger")
            if self.rules.pop("nudged", 0): self.play()
        elif kind == "nudger": pass
        elif kind == "surface": self.on_surface(target, request, body, field)
        elif kind == "registry":
            super().on(target, request, body)
            number, = struct.unpack("<I", body[-4:])
            if self.objects[number] == "wl_seat":
                self.seat = number
                if self.moment("seat"): self.send(message(self.seat, 0, self.rules.get("has", 3)) + message(self.seat, 1, "seat0"))
        else: super().on(target, request, body)

    def on_board(self):
        self.send(message(self.board, 5, *self.rules.get("repeat", (25, 600))))
        if not self.moment("layout"): return
        text = self.rules.get("text", LAYOUT)
        file = os.memfd_create("layout")
        os.write(file, text)
        self.link.sendmsg([message(self.board, 0, self.rules.get("code", 1), len(text))],
                          [(base.socket.SOL_SOCKET, base.socket.SCM_RIGHTS, struct.pack("i", file))])
        os.close(file)

    def on_surface(self, target, request, body, field):
        state = self.state[target]
        if request == 1:
            assert not field(0) or self.objects[field(0)] == "buffer"
            state["next"] = field(0)
        elif request == 3: self.make(field(0), "callback"); state["frame"] = field(0)
        elif request == 5: assert not field(0) or self.objects[field(0)] == "region"
        elif request == 7: state["turn"] = field(0)
        elif request == 9: pass
        elif request == 6: self.commit(target, state)
        else: raise AssertionError(("surface", request))

    def commit(self, target, state):
        if state.get("layer") == "new":
            assert not state["next"], "a buffer before the first configure"
            state["layer"] = "told"
            if self.moment("configure"): self.send(message(self.layer, 0, 77, *self.rules.get("size", (W, H))))
            return
        assert state.get("layer") != "told", "a commit without an answer to configure"
        if state["next"] is not None: self.attach(state)
        if "frame" in state:
            answer = state.pop("frame")
            self.frames += 1
            if self.moment("frame"): self.send(message(answer, 0, 5)); base.Desk.gone(self, answer)
        if target == self.window and state["buffer"] and not self.shown:
            self.check_turn(state)
            self.shown = True
            if self.moment("shown"):
                # The answers must go on while a slow user moves.
                if self.rules.get("slow"): threading.Thread(target=self.play, daemon=True).start()
                else: self.play()

    def attach(self, state):
        old, state["buffer"], state["next"] = state["buffer"], state["next"], None
        if state["buffer"]:
            _, _, _, width, height, _, _ = self.buffers[state["buffer"]]
            if state["turn"] % 2: width, height = height, width
            left, top, wide, high = [v / 256 for v in state["source"] or (0, 0, width * 256, height * 256)]
            assert left + wide <= width and top + high <= height, ("a source outside of the buffer", state)
            assert state["size"] or wide == int(wide) and high == int(high)
            self.busy[state["buffer"]] = self.sum(state["buffer"])
        used = [s["buffer"] for s in self.state.values()]
        if old and old not in used and not self.rules.get("keeps"):
            assert self.busy.pop(old, None) == self.sum(old), "pixels changed while they were shown"
            self.send(message(old, 0))

    def check_turn(self, state):
        """Shows the captured picture upright: its corners are where the monitor has them."""
        file, size, offset, _, _, stride, code = self.buffers[state["buffer"]]
        turn = self.rules.get("turn", 0)
        wide, high = (H, W) if turn % 2 else (W, H)
        with mmap.mmap(file, size, prot=mmap.PROT_READ) as view:
            for x, y in ((0, 0), (wide - 1, 0), (0, high - 1)):
                column, row = place(x, y, wide, high, state["turn"])
                at = offset + row * stride + column * 4
                column, row = place(x, y, wide, high, turn)
                assert view[at:at + 3] == self.row(row, code)[column * 4:column * 4 + 3], ("turned wrongly", x, y, state["turn"])

    def sum(self, buffer):
        file, size, offset, width, height, stride, _ = self.buffers[buffer]
        with mmap.mmap(file, size, prot=mmap.PROT_READ) as view:
            return zlib.crc32(view[offset:offset + stride * height])

    def enter(self):
        self.send(message(self.pointer, 0, 9, self.window, 5 * 256, 5 * 256) + message(self.pointer, 5))

    def play(self):
        p, k = self.pointer, self.board
        if self.rules.get("nudged"): return
        if p and not self.rules.get("still"): self.enter()
        if k: self.send(message(k, 1, 3, self.window, b"\4\0\0\0" + struct.pack("<I", 28)) + message(k, 4, 3, 0, 0, 0, 0))
        extra = self.rules.get("events")
        if extra: self.send(extra(self))
        # The first picture is drawn before the drag, and another one after it.
        if self.rules.get("slow"): time.sleep(0.4)
        if p:
            self.send(message(p, 2, 0, 3 * 256, 4 * 256) + message(p, 3, 4, 10, 272, 1) + message(p, 5)
                      + message(p, 2, 0, 20 * 256, 9 * 256) + message(p, 5) + message(p, 2, 0, 30 * 256 + 255, 15 * 256)
                      + message(p, 3, 5, 20, 272, 0) + message(p, 5))
        if self.rules.get("slow"): time.sleep(0.7)
        if k: self.send(message(k, 3, 6, 30, 28, 1) + message(k, 3, 7, 31, 28, 0))

BASE = [*base.BASE, *base.NEW, *WINDOWS]
def play(rules):
    return base.play(rules, ("gui", "-g"), Desk)

def fine(want="28x12+3+4", limit=2, **rules):
    code, said, out, seconds, problems = play({"offers": BASE, **rules})
    assert code == 0 and not problems and out.decode().strip() == want, (rules, code, said, out, problems)
    assert seconds < limit, (rules, seconds)

def bad(words, code=1, limit=3, **rules):
    got, said, _, seconds, problems = play({"offers": BASE, **rules})
    assert got == code and words in said and said.startswith("splat: "), (rules, got, said)
    assert seconds < limit and not problems, (rules, seconds, problems)

def hold_key(desk):
    # The selector asks once itself when it starts.
    time.sleep(0.4)
    desk.deaf = True
    return message(desk.board, 3, 1, 1, 103, 1)

def unwanted_layouts(desk):
    """Takes the keyboard away and still sends it more files than a program may have open."""
    desk.send(message(desk.seat, 0, 1))
    file = os.memfd_create("layout")
    os.write(file, LAYOUT)
    for _ in range(1_000):
        desk.link.sendmsg([message(desk.board, 0, 1, len(LAYOUT))],
                          [(base.socket.SOL_SOCKET, base.socket.SCM_RIGHTS, struct.pack("i", file))])
    os.close(file)
    return message(desk.layer, 1)

def cases():
    whole = f"{W}x{H}+0+0"
    yield fine, {}
    yield fine, {"split": 1}
    for turn in range(8): yield fine, {"turn": turn, **({"size": (H, W)} if turn % 2 else {}),
                                       **({"want": "20x12+3+4"} if turn % 2 else {})}
    for low in (True, False):
        for turn in range(8):
            yield fine, {"offers": [*base.BASE, *base.OLD, *WINDOWS], "low": low, "turn": turn,
                         **({"size": (H, W), "want": "20x12+3+4"} if turn % 2 else {})}
    yield fine, {"offers": BASE[:-1]}
    yield fine, {"offers": [*BASE, NUDGE], "nudged": True}
    yield fine, {"still": True, "events": lambda d: message(d.pointer, 0, 9, d.window, 0, 0)}
    yield fine, {"frame": "silent", "slow": True}
    yield fine, {"slow": True}
    yield fine, {"keeps": True}
    yield fine, {"has": 2, "want": whole}
    for name in ("wl_compositor", "wl_subcompositor", "wp_viewporter", "zwlr_layer_shell_v1", "wl_seat"):
        yield bad, {"words": name, "offers": [o for o in BASE if o[1] != name]}
    yield bad, {"words": "wl_seat 5", "offers": [o if o[1] != "wl_seat" else (24, "wl_seat", 4) for o in BASE]}
    yield bad, {"words": "does not answer", "configure": "silent"}
    yield bad, {"words": "broke", "configure": "close"}
    yield bad, {"words": "does not answer", "configure": "flood", "limit": 7}
    for size in ((0, 0), (0, H), (W, 0), (-1, H), (W, 1 << 20)): yield bad, {"words": "broke", "size": size}
    yield bad, {"words": "could not", "configure": lambda d: message(d.layer, 1)}
    # Closed, or given another size, while the picture is shown.
    yield bad, {"words": "cancelled", "code": 2, "shown": lambda d: message(d.layer, 1)}
    yield bad, {"words": "cancelled", "code": 2, "shown": lambda d: message(d.layer, 0, 77, W + 1, H)}
    yield fine, {"shown": lambda d: message(d.layer, 0, 77, W, H), "then": ["shown"]}
    yield bad, {"words": "cancelled", "code": 2, "shown": lambda d: message(d.registry, 0, 50, "wl_output", 4)}
    yield fine, {"shown": lambda d: message(d.registry, 0, 50, "wl_seat", 4) + message(d.registry, 1, 24), "then": ["shown"]}
    # Input that makes no sense.
    yield fine, {"events": lambda d: message(d.pointer, 1, 1, d.window) + message(d.pointer, 3, 1, 1, 999, 1)}
    yield fine, {"events": lambda d: message(d.pointer, 0, 9, 999, 0, 0) + message(d.pointer, 2, 0, 5, 5)
                 + message(d.pointer, 3, 1, 1, 272, 1) + message(d.pointer, 0, 9, d.window, 0, 0)}
    yield fine, {"events": lambda d: message(d.board, 3, 1, 1, 0xffffffff, 1) + message(d.board, 3, 1, 1, 248, 1)}
    yield fine, {"events": lambda d: message(d.pointer, 2, 0, -(1 << 31), (1 << 31) - 1) + message(d.pointer, 5)}
    yield fine, {"events": lambda d: message(d.board, 5, 0, 0) + message(d.board, 3, 1, 1, 42, 1)}
    yield fine, {"events": lambda d: message(d.pointer, 2, 0, 700, 700) * 20_000, "limit": 6}
    yield bad, {"words": "broke", "events": lambda d: message(d.pointer, 9, 0, 1 << 30)}
    yield bad, {"words": "broke", "events": lambda d: message(d.pointer, 8, 0, -(1 << 31))}
    yield bad, {"words": "broke", "events": lambda d: message(d.board, 5, -1, 5)}
    yield bad, {"words": "broke", "events": lambda d: message(d.board, 0, 1, 10)}
    yield bad, {"words": "broke", "events": lambda d: message(d.board, 4, 1, 1)}
    # The mouse goes and comes back.
    yield fine, {"events": lambda d: message(d.seat, 0, 2), "has": 3, "want": whole}
    # An arrow is held and would act 1,000 times a second, but the desktop does not keep up.
    yield fine, {"deaf": 1, "slow": True, "repeat": (1000, 1), "events": hold_key}
    yield bad, {"words": "cancelled", "code": 2, "events": unwanted_layouts,
                "under": ("prlimit", "--nofile=256")}
    # Layouts that make no sense: the keys do nothing, and nothing else ends it but the close.
    for text in (b"", b"\0", b"nonsense {{{{", LAYOUT[:5000], b"{" * 100_000, bytes(range(256)) * 50):
        yield bad, {"words": "cancelled", "code": 2, "text": text,
                    "events": lambda d: message(d.pointer, 5) + message(d.layer, 1)}
    yield bad, {"words": "cancelled", "code": 2, "layout": "silent", "events": lambda d: message(d.layer, 1)}

def fuzz(seed):
    offers = [*base.BASE, *(base.NEW if seed % 2 else base.OLD), *WINDOWS]
    code, said, _, seconds, _ = play({"offers": offers, "seed": seed, "events": lambda d: message(d.pointer, 9, 0, 240) + message(d.pointer, 5)})
    assert code in (0, 1, 2) and seconds < 12, (seed, code, said, seconds)
    assert code == 0 or said.startswith("splat: "), (seed, said)
    return code

if __name__ == "__main__":
    with ThreadPoolExecutor(16) as pool:
        jobs = [pool.submit(kind, **rules) for kind, rules in cases()]
        wrong = [repr(job.exception()) for job in jobs if job.exception()]
        print(f"{len(jobs)} cases, {len(wrong)} wrong", *wrong[:12], sep="\n")
        if wrong: sys.exit(1)
        codes = list(pool.map(fuzz, range(seeds)))
    print(f"{len(codes)} changed streams, {codes.count(0)} of them still gave a selection")
    print("ok")
