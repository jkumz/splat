"""Every key with every modifier against libxkbcommon. Usage: key_test.py KEY_CHECK. Needs DISPLAY
without a cookie, setxkbmap and xkbcomp."""
import ctypes as C, os, subprocess, sys
lib = C.CDLL("libxkbcommon.so.0")
for name in ("xkb_context_new", "xkb_keymap_new_from_string", "xkb_state_new"):
    getattr(lib, name).restype = C.c_void_p
context = C.c_void_p(lib.xkb_context_new(0))
display = os.environ["DISPLAY"]

def check(*names):
    subprocess.run(["setxkbmap", *names], check=True)
    text = subprocess.run(["xkbcomp", "-xkb", display, "-"], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=True).stdout
    keymap = C.c_void_p(lib.xkb_keymap_new_from_string(context, text, 1, 0))
    assert keymap.value
    state = C.c_void_p(lib.xkb_state_new(keymap))
    said = subprocess.run([sys.argv[1], display.strip(":").split(".")[0]], check=True,
                          stdout=subprocess.PIPE).stdout.decode()
    mine = {(int(a), int(b)): (int(c), int(d))
            for a, b, c, d in (line.split() for line in said.splitlines())}
    wrong, letters = [], 0
    for code in range(8, 256):
        for group in range(4):
            for mix in range(16):
                held = sum(bit for i, bit in enumerate((1, 2, 16, 128)) if mix >> i & 1)
                lib.xkb_state_update_mask(state, held, 0, 0, 0, 0, group)
                want = lib.xkb_state_key_get_one_sym(state, code)
                point = lib.xkb_keysym_to_utf32(want)
                got, typed = mine.get((code, held | group << 13), (0, 0))
                # Control characters are not typed. Enter and its like are keys.
                point = 0 if point < 32 or point == 127 else point
                letters += point > 0
                # One character can have two symbols.
                same = got == want if point == 0 else typed == point
                # Four letters where Caps Lock follows Unicode here and libxkbcommon differs.
                odd = held & 2 and typed in (0xDF, 0x39C, 0x49, 0x3CF)
                if not same and not odd:
                    wrong.append((code, held, group, hex(got), hex(want), typed, point))
    print("ok  " if not wrong else "FAIL", " ".join(names), "characters", letters, wrong[:4])
    return not wrong

results = [check(*names) for names in (
    ["us"], ["us,th"], ["us,ru,gr,il"], ["de"], ["fr"], ["us", "-variant", "intl"], ["pl"],
    ["ara"], ["vn"], ["jp"], ["us,th,ua,am"], ["cz"], ["tr"], ["lv"])]
subprocess.run(["setxkbmap", "us", "-variant", ""], check=True)
sys.exit(not all(results))
