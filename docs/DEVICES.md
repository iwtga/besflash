# Device profiles

A profile pins the device-specific values besflash needs. Source of truth:
[`besflash/profiles.py`](../besflash/profiles.py). To add one, see [CONTRIBUTING](../CONTRIBUTING.md).

| Key | Device | Chip | Protocol | OTA_BOOT | Channel | Verified |
|-----|--------|------|----------|----------|---------|----------|
| `cmf-buds-pro-2` | CMF Buds Pro 2 (B187) | BES2710IHC | v1 | `0x18000` | 13 | ✅ |
| `generic-v1` | any BES BESOTA-V1 device | — | v1 | (supply `--ota-addr`) | 13 | — |
| `generic-v2` | any BES BESOTA-V2 device | — | v2 | (supply `--ota-addr`) | 13 | — |

## Field meaning

- **protocol** — `v1` (device negotiates an MTU and sends a `0x8B` ack per data chunk) or `v2`
  (fixed chunk, no per-chunk ack). Determined from the metadata (`0x81`) reply. See
  [PROTOCOL.md](PROTOCOL.md).
- **OTA_BOOT** — flash address the new image is written to. The most dangerous value; only pinned
  in a `verified` profile after a successful hardware flash.
- **channel** — BESOTA RFCOMM channel (from SDP; commonly 13).
- **verified** — confirmed on real hardware end-to-end (dry-run + a successful stock reflash).

## CMF Buds Pro 2 (B187) notes

- Chip **BES2710IHC**; BESOTA **V1**, MTU 669 → 653-byte chunks.
- `OTA_BOOT = 0x18000`, matching the chip SDK's `__APP_IMAGE_FLASH_OFFSET__`.
- **No mid-stream checkpoints** (`mid_checkpoint_chunks = None`): the whole image must stream
  uninterrupted, with one final CRC checkpoint before apply. A mid-stream `0x82` makes the device
  reject the next data with `0x84 0x03` after ~6 chunks.
- Flash while **docked in the case and freshly powered on**. (erase/metadata succeed regardless,
  but a clean docked boot is what let the full data stream through in testing.)
- A second hardware revision also sells as "CMF Buds Pro 2" (model **B172**, chip BES2600Z) and is
  **not** covered by this profile — firmware is not interchangeable. Check your model.
