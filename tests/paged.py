"""The picture file and the hand-over packet, written from their description in
`store/scratch.blood` and `clip/message.blood`. Needs the `xxhash` package."""
import array, socket, struct, subprocess, tempfile
import xxhash
PAGE = 16384
STORED = PAGE + 8

def paged(data):
    """A nameless file with `data` in checked pages."""
    f = tempfile.TemporaryFile()
    for number in range((len(data) + PAGE - 1) // PAGE):
        page = data[number * PAGE:(number + 1) * PAGE].ljust(PAGE, b"\0")
        f.write(page + struct.pack("<Q", xxhash.xxh64_intdigest(page, number)))
    f.flush()
    return f

def head(kind, size=0, text=b"", magic=b"SHOT", version=2):
    return struct.pack("<4sIIIII", magic, version, kind, len(text), size, 0) + text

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

def offer(connection, data):
    with paged(data) as f:
        send(connection, head(1, len(data)), [f.fileno()])
        return answer(connection)
