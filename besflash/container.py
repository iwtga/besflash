"""Unpack, repack and verify the compressed container used by BES OTA images.

Layout: FF FF FF FF, then blocks of (u32 big-endian length, LZMA-alone stream), then an
ASCII footer `CRC32_OF_IMAGE=0x<8 hex> NT_MODE_ID=0x<4 hex>`. Each block holds 128 KiB of
the raw image. The raw image carries its own CRC32_OF_IMAGE line, so changing any byte
means repairing two checksums: the inner one, then the outer one.
"""
import lzma
import re
import struct
import zlib
from dataclasses import dataclass
from typing import Optional

from besflash import crcpatch

_MAGIC = b"\xff" * 4
_BLOCK = 0x20000
_MEMLIMIT = 128 * 1024 * 1024
# These settings reproduce the vendor's compressed blocks byte for byte.
_FILTERS = [{
    "id": lzma.FILTER_LZMA1, "dict_size": 0x4000000, "lc": 3, "lp": 0, "pb": 2,
    "mode": lzma.MODE_NORMAL, "nice_len": 64, "mf": lzma.MF_BT4,
}]


class ContainerError(Exception):
    """The file is not a valid BES container, or it is unsafe to flash."""


@dataclass(frozen=True)
class Container:
    blocks: tuple  # compressed blocks, without their length prefix
    chunks: tuple  # the same blocks, decompressed
    footer: bytes

    @property
    def raw(self) -> bytes:
        return b"".join(self.chunks)

    @property
    def mode_id(self) -> Optional[str]:
        m = re.search(rb"NT_MODE_ID=0x([0-9A-Fa-f]+)", self.footer)
        return m.group(1).decode().lower() if m else None


def _decompress(block: bytes) -> bytes:
    try:
        dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=_MEMLIMIT)
        chunk = dec.decompress(block, max_length=_BLOCK + 1)
    except lzma.LZMAError as e:
        raise ContainerError(f"corrupt LZMA block: {e}") from e
    if len(chunk) > _BLOCK or not dec.eof or dec.unused_data:
        raise ContainerError("LZMA block is incomplete or has an unexpected size")
    return chunk


def _compress(chunk: bytes) -> bytes:
    return lzma.compress(chunk, format=lzma.FORMAT_ALONE, filters=_FILTERS)


def parse(image: bytes) -> Container:
    if image[:4] != _MAGIC:
        raise ContainerError("missing FF FF FF FF container header")
    pos, blocks = 4, []
    while image[pos:pos + 15] != b"CRC32_OF_IMAGE=":
        if pos + 4 > len(image):
            raise ContainerError("container has no CRC footer (truncated?)")
        (size,) = struct.unpack_from(">I", image, pos)
        pos += 4
        if not 0 < size <= len(image) - pos:
            raise ContainerError("invalid block length (truncated, or an unpacked image?)")
        blocks.append(image[pos:pos + size])
        pos += size
    if not blocks:
        raise ContainerError("container has no blocks")
    return Container(tuple(blocks), tuple(_decompress(b) for b in blocks), image[pos:])


def _assemble(blocks, footer: bytes) -> bytes:
    body = b"".join(struct.pack(">I", len(b)) + b for b in blocks)
    return crcpatch.patch_image_crc(_MAGIC + body + footer)


def build(raw: bytes, footer: bytes) -> bytes:
    """Compress a raw image as it is. Repairs only the outer CRC."""
    return _assemble([_compress(raw[i:i + _BLOCK]) for i in range(0, len(raw), _BLOCK)], footer)


def repack(stock: bytes, raw: bytes) -> bytes:
    """Put an edited raw image back in its stock container and repair both CRCs.

    Blocks that did not change keep their original compressed bytes.
    """
    old = parse(stock)
    if len(raw) != len(old.raw):
        raise ContainerError(f"raw image is {len(raw)} bytes, stock is {len(old.raw)}; sizes must match")
    raw = crcpatch.patch_image_crc(raw)
    blocks, pos = [], 0
    for block, chunk in zip(old.blocks, old.chunks):
        new = raw[pos:pos + len(chunk)]
        blocks.append(block if new == chunk else _compress(new))
        pos += len(chunk)
    image = _assemble(blocks, old.footer)
    if parse(image).raw != raw:
        raise ContainerError("repacked image does not unpack to the same bytes")
    return image


def verify(image: bytes, mode_id: Optional[str] = None) -> None:
    """Raise ContainerError unless both CRCs and the hardware model ID are right."""
    box = parse(image)
    for name, data in (("outer", image), ("inner", box.raw)):
        try:
            stale = crcpatch.needs_patch(data)
        except crcpatch.NoCrcMarker as e:
            raise ContainerError(f"{name} image has no CRC") from e
        if stale:
            raise ContainerError(f"{name} CRC does not match; rebuild the image with `besflash pack`")
    if mode_id and box.mode_id != mode_id:
        raise ContainerError(f"image is for hardware ID {box.mode_id}, this device needs {mode_id}")
