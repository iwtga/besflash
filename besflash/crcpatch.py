"""Recompute the CRC32 that gates a BES application image.

BES images end with an ASCII footer `CRC32_OF_IMAGE=0x<8 uppercase hex>`. The
bootloader recomputes a CRC32 over the image up to those hex digits and refuses to
boot if it doesn't match. So any edit to a BES image must be followed by patching
this value. Verified against a real stock image (the stored value reproduced exactly).

This fixes one CRC only. Compressed images hold a second one inside; see container.py.
"""
import re
import zlib

_MARKER = re.compile(rb"CRC32_OF_IMAGE=0x(?=[0-9A-Fa-f]{8})")
_HEXLEN = 8


class NoCrcMarker(Exception):
    """The image has no `CRC32_OF_IMAGE=0x` footer to patch."""


def crc_hex_offset(image: bytes) -> int:
    """Byte offset of the 8 CRC hex digits. Raises NoCrcMarker if absent."""
    # The raw firmware also holds the bare text without digits; the real CRC is the last match.
    ends = [m.end() for m in _MARKER.finditer(image)]
    if not ends:
        raise NoCrcMarker("no 'CRC32_OF_IMAGE=0x<8 hex>' marker in image")
    return ends[-1]


def compute_crc(image: bytes) -> int:
    """The CRC32 the bootloader expects: over everything before the hex digits."""
    off = crc_hex_offset(image)
    return zlib.crc32(image[:off]) & 0xFFFFFFFF


def stored_crc(image: bytes) -> int:
    off = crc_hex_offset(image)
    return int(image[off : off + _HEXLEN], 16)


def needs_patch(image: bytes) -> bool:
    return stored_crc(image) != compute_crc(image)


def patch_image_crc(image: bytes) -> bytes:
    """Return a copy with the footer CRC set to the recomputed value."""
    off = crc_hex_offset(image)
    crc = zlib.crc32(image[:off]) & 0xFFFFFFFF
    return image[:off] + f"{crc:08X}".encode("ascii") + image[off + _HEXLEN :]
