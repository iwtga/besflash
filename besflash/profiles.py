"""Device profiles for besflash.

A profile captures everything device-specific the flasher needs: the BES protocol
variant, the flash (OTA_BOOT) address the new image is written to, the RFCOMM channel,
and the default data-chunk size. Add a new earbud by appending a Profile here.

ota_boot_addr is the single most dangerous value: on a device without a second bank the
image is written in place, so a wrong address bricks it. Only mark a profile `verified`
once the address and protocol have been confirmed on real hardware. Generic profiles
leave the address unset so the user must pass it explicitly.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Profile:
    key: str
    label: str
    chip: str
    protocol: str  # "v1" (negotiated chunk + per-chunk ack) or "v2" (fixed chunk)
    ota_boot_addr: Optional[int]
    default_chunk: int
    rfcomm_channel: int
    verified: bool
    # Chunks per mid-stream CRC checkpoint. None = stream the whole image with no
    # mid-stream checkpoints (one final CRC before apply). Some devices abort if a
    # checkpoint interrupts the stream; others (besota-style) want one every 32.
    mid_checkpoint_chunks: Optional[int] = 32
    # NT_MODE_ID that images for this hardware carry. When set, the image must be a valid
    # compressed container with this ID, or besflash refuses to flash it.
    mode_id: Optional[str] = None
    notes: str = ""


_PROFILES = {
    p.key: p
    for p in (
        Profile(
            key="cmf-buds-pro-2",
            label="CMF Buds Pro 2 (B187)",
            chip="BES2710IHC",
            protocol="v1",
            ota_boot_addr=0x18000,
            default_chunk=653,
            rfcomm_channel=13,
            verified=True,
            mid_checkpoint_chunks=None,  # this device aborts if a checkpoint interrupts the stream
            mode_id="87b1",
            notes="Flashed end-to-end on hardware. MTU 669 -> chunk 653; ota_boot addr agrees "
            "with the chip SDK's __APP_IMAGE_FLASH_OFFSET__. Must stream the whole image with NO "
            "mid-stream checkpoints (one final CRC before apply); flash only when docked + freshly "
            "booted.",
        ),
        Profile(
            key="generic-v1",
            label="Generic BES device (BESOTA V1)",
            chip="unknown",
            protocol="v1",
            ota_boot_addr=None,
            default_chunk=640,
            rfcomm_channel=13,
            verified=False,
            notes="Supply --ota-addr. Confirm the address against the device's SDK/boot layout first.",
        ),
        Profile(
            key="generic-v2",
            label="Generic BES device (BESOTA V2)",
            chip="unknown",
            protocol="v2",
            ota_boot_addr=None,
            default_chunk=512,
            rfcomm_channel=13,
            verified=False,
            notes="Supply --ota-addr. V2 sends fixed-size chunks with no per-chunk ack.",
        ),
    )
}


def get(key: str) -> Profile:
    try:
        return _PROFILES[key]
    except KeyError:
        raise KeyError(
            f"unknown device '{key}'. Available: {', '.join(sorted(_PROFILES))}"
        ) from None


def available() -> list[str]:
    return sorted(_PROFILES)
