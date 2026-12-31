"""Firmware mods: small, declarative edits applied to the user's own stock image.

A mod is one JSON file in besflash/catalog. It never contains vendor firmware, only the
offsets and bytes to change, and it is pinned to one exact firmware build by hash.
"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from besflash import container

_CATALOG = Path(__file__).parent / "catalog"


class ModError(Exception):
    """The mod is malformed, or it does not fit this firmware."""


@dataclass(frozen=True)
class Edit:
    offset: int  # in the unpacked image
    expect: bytes
    replace: bytes


@dataclass(frozen=True)
class Mod:
    id: str
    name: str
    description: str
    profile: str
    firmware: str
    raw_sha256: str  # of the unpacked stock image
    output_sha256: Optional[str]  # of the finished image that was tested on hardware
    hardware_test: str  # who tested it and what they saw; empty = untested
    credits: str
    edits: tuple

    @classmethod
    def from_dict(cls, data: dict) -> "Mod":
        try:
            edits = tuple(Edit(e["offset"], bytes.fromhex(e["expect"]), bytes.fromhex(e["replace"]))
                          for e in data["edits"])
            mod = cls(**{**data, "edits": edits})
        except (KeyError, TypeError, ValueError) as e:
            raise ModError(f"malformed mod: {e}") from e
        if not edits or any(e.offset < 0 or not e.expect or len(e.expect) != len(e.replace) for e in edits):
            raise ModError("each edit must replace bytes with the same number of bytes")
        return mod


def available() -> list[str]:
    return sorted(p.stem for p in _CATALOG.glob("*.json"))


def get(mod_id: str) -> Mod:
    if mod_id not in available():
        raise ModError(f"unknown mod '{mod_id}'. Available: {', '.join(available())}")
    return Mod.from_dict(json.loads((_CATALOG / f"{mod_id}.json").read_text(encoding="utf-8")))


def apply(chosen: list[Mod], stock: bytes) -> bytes:
    """Return a flashable image: the user's stock image with the chosen mods applied."""
    raw = container.parse(stock).raw
    digest = hashlib.sha256(raw).hexdigest()
    out, touched = bytearray(raw), set()
    for mod in chosen:
        if digest != mod.raw_sha256:
            raise ModError(f"'{mod.id}' only fits unmodified stock firmware {mod.firmware}")
        for e in mod.edits:
            span = range(e.offset, e.offset + len(e.expect))
            if touched.intersection(span):
                raise ModError(f"'{mod.id}' overlaps another chosen mod")
            if raw[span.start:span.stop] != e.expect:
                raise ModError(f"unexpected bytes at 0x{e.offset:x}; refusing to patch")
            out[span.start:span.stop] = e.replace
            touched.update(span)
    return container.repack(stock, bytes(out))
