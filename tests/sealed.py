"""The encrypted picture file and the hand-over packet, written from their description in
`store/scratch.blood` and `clip/message.blood`. Needs the `cryptography` package."""
import array, os, socket, struct, subprocess, tempfile
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
PAGE = 16384
STORED = PAGE + 32

def seal(data, key):
    """A nameless file with `data` in sealed pages."""
    f = tempfile.TemporaryFile()
    cipher = AESGCM(key)
    for number in range((len(data) + PAGE - 1) // PAGE):
        page = data[number * PAGE:(number + 1) * PAGE].ljust(PAGE, b"\0")
        count = struct.pack("<Q", number + 1)
        f.write(count + bytes(8) + cipher.encrypt(count + bytes(4), page,
                                                  struct.pack("<Q", number)))
    f.flush()
    return f

def head(kind, size=0, key=bytes(32), text=b"", magic=b"SHOT", version=1):
    return struct.pack("<4sIIIQ", magic, version, kind, len(text), size) + key + text

def send(connection, packet, files=()):
    rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", files))] if files else []
    connection.sendmsg([packet], rights)

def answer(connection, wait=10):
    connection.settimeout(wait)
    try:
        return connection.recv(16)
    except ConnectionResetError:
        return b""

def holder(shot, env=None):
    """Starts `splat hold` and gives it with our end of the socket."""
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    # The child needs its end as number 3.
    p = subprocess.Popen(["bash", "-c", f'exec "$0" hold 3<&{theirs.fileno()}', shot],
                         pass_fds=[theirs.fileno()], stderr=subprocess.PIPE, env=env)
    theirs.close()
    return p, ours

def offer(connection, data, key=None):
    key = key or os.urandom(32)
    with seal(data, key) as f:
        send(connection, head(1, len(data), key), [f.fileno()])
        return answer(connection)
