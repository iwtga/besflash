"""RFCOMM transport over a Bluetooth socket (Linux AF_BLUETOOTH; pybluez fallback)."""
import socket
import time


class DebugTransport:
    """Wraps a transport and prints every send/read with timestamps (for --debug)."""

    def __init__(self, inner):
        self._inner = inner
        self._t0 = time.monotonic()

    def _st(self):
        return f"{time.monotonic() - self._t0:7.3f}s"

    def send(self, data: bytes) -> None:
        head = data[:12].hex() + ("..." if len(data) > 12 else "")
        print(f"  [{self._st()}] TX [{len(data):>5}] {head}")
        self._inner.send(data)

    def read_until(self, cmd: int, min_len: int = 1, timeout: float = None) -> bytes:
        r = self._inner.read_until(cmd, min_len=min_len, timeout=timeout)
        print(f"  [{self._st()}] RX want=0x{cmd:02X} [{len(r):>5}] {r.hex()}")
        return r

    def close(self) -> None:
        self._inner.close()


class RfcommTransport:
    def __init__(self, mac: str, channel: int, timeout: float = 15.0):
        self._timeout = timeout
        try:
            self._s = socket.socket(
                socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
            )
        except (AttributeError, OSError):
            import bluetooth  # pybluez fallback (e.g. on Windows/macOS)

            self._s = bluetooth.BluetoothSocket(bluetooth.RFCOMM)
        self._s.settimeout(timeout)
        self._s.connect((mac, channel))

    def send(self, data: bytes) -> None:
        self._s.sendall(data)

    def read_until(self, cmd: int, min_len: int = 1, timeout: float = None) -> bytes:
        """Read until a packet starting with byte `cmd` and >= min_len bytes is seen.

        Accumulates and keeps reading past unrelated bytes until the expected
        command appears (mirrors besota's recv_packet). Returns the buffer from the
        command byte onward, or b"" if it never arrives within the window.
        """
        deadline = time.monotonic() + (timeout if timeout is not None else self._timeout)
        self._s.settimeout(0.3)
        buf = bytearray()
        try:
            while time.monotonic() < deadline:
                try:
                    chunk = self._s.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf += chunk
                idx = buf.find(bytes([cmd]))
                if idx != -1 and len(buf) - idx >= min_len:
                    return bytes(buf[idx:])
        finally:
            self._s.settimeout(self._timeout)
        return bytes(buf)

    def close(self) -> None:
        try:
            self._s.close()
        except OSError:
            pass
