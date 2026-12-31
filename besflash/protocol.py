"""BES (Bestechnic) over-the-air (BESOTA) wire protocol.

Frames are raw: a single command byte followed by its payload, written directly to
the BESOTA RFCOMM channel (the link layer provides framing). Magic is ASCII "BEST".

Command bytes:
    0x8E -> 0x8F  handshake            0x90 -> 0x91  init/prepare
    0x8C -> 0x8D  session init         0x80 -> 0x81  metadata (size + crc)
    0x86 -> 0x87  erase flash          0x85          data chunk (0x8B flow-ctrl ack)
    0x82 -> 0x83  crc checkpoint       0x88 -> 0x84  apply/commit
    0x92 -> 0x93  finish/reboot

Protocol variants: V1 negotiates the chunk size from the metadata reply and waits for a
0x8B ack per chunk; V2 uses a fixed chunk size with no per-chunk ack. See profiles.py.

Derived from besota by nnonickreal (GPL-3.0): https://github.com/nnonickreal/besota
"""
import struct
import zlib

MAGIC = b"BEST"

CMD_HANDSHAKE = 0x8E
CMD_INIT1 = 0x90
CMD_INIT2 = 0x8C
CMD_METADATA = 0x80
CMD_ERASE = 0x86
CMD_DATA = 0x85
CMD_FLOW_CTRL = 0x8B
CMD_CRC = 0x82
CMD_APPLY = 0x88
CMD_FINISH = 0x92

# fixed 40-byte session payload for init2 (observed constant across BES devices)
_INIT2_PAYLOAD = bytes(32) + bytes.fromhex("010203040496cefd")


class ProtocolError(Exception):
    """The device replied with something unexpected or rejecting."""


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def frame(command: int, payload: bytes = b"") -> bytes:
    """A wire frame: one command byte followed by the raw payload."""
    if not 0 <= command <= 0xFF:
        raise ValueError("command must be a single byte")
    return bytes([command]) + payload


def build_handshake() -> bytes:
    return frame(CMD_HANDSHAKE, MAGIC)


def build_init1() -> bytes:
    return frame(CMD_INIT1, b"\x00")


def build_init2() -> bytes:
    return frame(CMD_INIT2, MAGIC + _INIT2_PAYLOAD)


def build_metadata(image: bytes) -> bytes:
    """0x80: MAGIC + u32 image size + u32 CRC32 of the image."""
    return frame(CMD_METADATA, MAGIC + struct.pack("<II", len(image), crc32(image)))


def parse_meta_response_v1(resp: bytes, default_chunk: int) -> int:
    """Validate the 0x81 reply and return the negotiated data-chunk size.

    Layout: 0x81, MAGIC, u16 status (0x0001 = accepted), then a u16 MTU the device
    wants; the usable chunk size is MTU minus the 16-byte frame overhead.
    """
    if len(resp) < 7:
        raise ProtocolError("metadata response too short")
    status = struct.unpack_from("<H", resp, 5)[0]
    if status != 0x0001:
        raise ProtocolError(f"device rejected firmware (status=0x{status:04X})")
    for off in (9, 7):
        if len(resp) >= off + 2:
            mtu = struct.unpack_from("<H", resp, off)[0]
            if 128 <= mtu <= 65535:
                return mtu - 16
    return default_chunk


def build_erase(ota_boot_addr: int) -> bytes:
    """0x86 payload: u32 len(0x58) + u32 target address + 80 zero bytes + u32 CRC32.

    Note: this is the host-offset erase. The device erases in place at the address;
    passing the wrong address can brick a device with no second bank. See profiles.py.
    """
    body = struct.pack("<I", 0x58) + struct.pack("<I", ota_boot_addr) + b"\x00" * 80
    return body + struct.pack("<I", crc32(body))


def build_crc_checkpoint(crc_value: int) -> bytes:
    """0x82: MAGIC + u32 CRC32 of the block transferred since the last checkpoint."""
    return frame(CMD_CRC, MAGIC + struct.pack("<I", crc_value))


def iter_chunks(image: bytes, chunk_size: int):
    """Yield successive data chunks of at most chunk_size bytes covering the image."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    for off in range(0, len(image), chunk_size):
        yield image[off : off + chunk_size]
