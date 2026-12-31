# Contributing to besflash

The single most valuable thing you can add is **a new device profile** — that's how besflash
grows to cover more earbuds. Most of the work is *read-only* and can't harm your device.

By contributing you agree your work is licensed under the project's [GPL-3.0 license](LICENSE).

---

## Ground rules

- Be honest about what's **verified on hardware** vs. inferred. A profile marked `verified=True`
  is a promise that someone flashed that device successfully. Don't set it otherwise.
- The `ota_boot_addr` (flash offset) is the value most likely to brick a device. Never guess it
  into a `verified` profile — derive it (SDK/boot layout) *and* confirm it on hardware.
- Keep the core dependency-free (standard library only). Platform-specific code goes behind a
  try/except, like the pybluez fallback in `transport.py`.
- Write a test for protocol/encoding changes. Run `python -m unittest discover -s tests`.

---

## Add a new device profile

### 1. Identify the chip and channel (read-only)
Pair the earbuds to a Linux machine and find the BESOTA RFCOMM channel:

```bash
sdptool records <MAC>      # look for the firmware-update service (often channel 13)
```

### 2. Recon the handshake (read-only, no writes)
Confirm the device speaks the protocol and see what it negotiates. A probe that only does the
handshake + metadata (and **never** erases) is safe; see `besflash flash ... --dry-run`, which
does exactly this. Record:
- whether handshake (`0x8E→0x8F`) and init (`0x90`, `0x8C`) succeed,
- the metadata reply (`0x81`) — its MTU tells you the chunk size and whether it's protocol **v1**
  (negotiated MTU + per-chunk `0x8B` ack) or **v2** (fixed chunk, no ack).

### 3. Determine the flash (OTA_BOOT) address — carefully
This is where the new image is written. Get it from an authoritative source for the chip (the
BES SDK's `__APP_IMAGE_FLASH_OFFSET__` / linker layout for that part), and cross-check it. Common
values are `0x18000` and `0x20000`. **Do not** mark the profile verified until a real flash works.

### 4. Add the profile
Append a `Profile(...)` to `besflash/profiles.py`:

```python
Profile(
    key="my-buds",
    label="My Buds (MODEL)",
    chip="BES....",
    protocol="v1",            # or "v2"
    ota_boot_addr=0x18000,    # or None to force an explicit --ota-addr
    default_chunk=640,
    rfcomm_channel=13,
    verified=False,           # flip to True only after a successful hardware flash
    notes="How the address and protocol were confirmed.",
),
```

Add a test in `tests/test_profiles.py` asserting your profile resolves with the right values.

### 5. Verify on hardware, then open a PR
`--dry-run` first, then a stock reflash (keep the stock image!). If it flashes and boots, set
`verified=True` and include in your PR: the device, chip, how you got the address, the recon
output, and that a stock reflash succeeded. Please redact your device's serial/BT address.

Prefer not to touch code? **Open a [device request issue](.github/ISSUE_TEMPLATE/device_request.md)**
with the recon details and we'll help build the profile.

---

## Add a firmware mod

Add one JSON file to `besflash/catalog/`; copy `b187-mute-dial-ping.json` as a template. Offsets
refer to the unpacked image, and `raw_sha256` pins the exact build (`besflash unpack` prints it).

- State in `hardware_test` who flashed it and what they saw. Leave it empty if nobody has.
- Credit whoever found it. Never commit vendor firmware, whole or in part.
- Explain in the PR how you know what the changed code does.

---

## Development

```bash
git clone https://github.com/iwtga/besflash && cd besflash
pip install -e .
python -m unittest discover -s tests -v    # all tests, no hardware required
```

The protocol/orchestration tests run against a fake transport, so the full flash sequence is
exercised offline. Hardware is only needed to *verify* a profile, never to develop.

## Reporting bugs

Open an issue with: device + profile, the exact command, and the full output. For a flash that
failed mid-way, include whether the device still boots and what `--dry-run` reports now.
