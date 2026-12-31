# BES OTA (BESOTA) wire protocol

How besflash talks to a Bestechnic earbud to flash firmware. This documents the protocol as
implemented in `besflash/protocol.py` and `besflash/flasher.py`, verified against a BES2710IHC
(CMF Buds Pro 2). The protocol itself was reverse-engineered by the community (see
[references](#references)); this is a clean, implementation-oriented write-up.

## Transport and framing

- Firmware transfer runs over a dedicated **RFCOMM channel** (the "BESOTA" / firmware-update
  service, commonly channel **13**). This is separate from the settings/control channel.
- Framing is **raw**: each message is a single **command byte** followed by its payload, written
  as one RFCOMM send. The link layer provides message boundaries; there is no length/sync/CRC
  wrapper around the command (unlike the settings channel).
- **Magic** is the ASCII string `"BEST"` (`0x42 0x45 0x53 0x54`), used in several payloads.
- Integers are little-endian. Checkpoint/metadata CRCs are standard zlib **CRC32**.

## Command set

| Dir | Cmd | Name | Payload | Reply |
|----|-----|------|---------|-------|
| → | `0x8E` | handshake | `"BEST"` | `0x8F` + device info |
| → | `0x90` | init / prepare | `0x00` | `0x91` |
| → | `0x8C` | session init | `"BEST"` + 40-byte session blob | `0x8D` + session token/nonce |
| → | `0x80` | metadata | `"BEST"` + u32 size + u32 CRC32(image) | `0x81` + status + MTU |
| → | `0x86` | erase | u32 `0x58` + u32 ota_boot_addr + 80×`0x00` + u32 CRC32(body) | `0x87` (`0x01` = ok) |
| → | `0x85` | data chunk | raw firmware bytes (≤ chunk size) | `0x8B` (v1 only) |
| → | `0x82` | CRC checkpoint | `"BEST"` + u32 CRC32(block since last checkpoint) | `0x83` (`0x01` = ok) |
| → | `0x88` | apply / commit | — | `0x84` |
| → | `0x92` | finish / reboot | `"BEST"` | `0x93` (often none — device reboots) |

### Metadata reply (`0x81`) and protocol variants
`0x81 "BEST" <u16 status> <u16 mtu> …`. `status == 0x0001` means the device accepts the image.
The MTU determines the data-chunk size (`chunk = mtu − 16`) and the variant:

- **V1** — the device returns a negotiated MTU and sends a `0x8B` flow-control ack after **every**
  data chunk. besflash waits for each ack. (CMF Buds Pro 2: MTU 669 → 653-byte chunks.)
- **V2** — fixed chunk size (commonly 512), **no** per-chunk ack; chunks are streamed back-to-back.

### Erase (`0x86`)
The 92-byte payload embeds the target `ota_boot_addr`. On a single-bank device the image is
written **in place** at that address, so a wrong address bricks the device — this is why besflash
only takes the address from a verified profile or an explicit, acknowledged `--ota-addr`.

### Transfer
Stream the image in `chunk`-sized `0x85` frames. For V1, read the `0x8B` ack after each. A `0x82`
checkpoint carries the CRC32 of the block since the previous checkpoint and is answered `0x83 0x01`.

**Checkpoint cadence is device-specific** (profile field `mid_checkpoint_chunks`):

- Some devices (besota-style) accept a checkpoint every ~32 chunks mid-stream.
- **Others abort if a checkpoint interrupts the stream.** On the CMF Buds Pro 2 (BES2710IHC), a
  mid-stream checkpoint causes the device to accept only ~6 more chunks and then reject the next
  data with `0x84 0x03` — the stream must run **uninterrupted**, with a **single final** `0x82`
  checkpoint (CRC over the whole image) just before apply. This is besflash's default for that
  profile (`mid_checkpoint_chunks = None`).

Finally `0x88` (apply) then `0x92` (finish); the device validates the whole image's CRC and reboots
into it. (`0x93` often doesn't arrive — the device reboots first — which is fine.)

## Device conditions (important)

Observed on BES2710IHC and likely shared across the family:

- **Erase settle.** After the `0x87` erase ack the device needs a brief moment before it accepts
  data; sending the first `0x85` too soon returns a busy status (`0x84 0x03`).
- **Update state.** The device only accepts the firmware **data** stream under the right
  conditions — typically **docked in the case and freshly powered on**, and often only for the
  **first** OTA session after boot. Outside that, erase/metadata still succeed but the first data
  chunk is refused (`0x84 0x03`). Reboot (dock, power-cycle) and flash in that first session.

## Firmware image / CRC

A compressed BES OTA image, as used by the CMF Buds Pro 2, is laid out like this:

| Part | Content |
|---|---|
| Header | `FF FF FF FF` |
| Blocks | u32 **big-endian** length + LZMA-alone stream, each holding 128 KiB of the raw image |
| Footer | `CRC32_OF_IMAGE=0x<8 hex> NT_MODE_ID=0x<4 hex>` |

The raw image has its own `CRC32_OF_IMAGE=0x<8 hex>` line near its end. Both values are
`zlib.crc32` over everything before their hex digits, marker text included. An edit must repair the
inner CRC, recompress, then repair the outer one; `besflash pack` does all three. `besflash patch`
repairs a single CRC line and is not enough for a compressed image.

LZMA settings that reproduce the vendor's blocks byte for byte: lc=3, lp=0, pb=2, 64 MiB
dictionary, BT4 match finder, nice length 64. `NT_MODE_ID=0x87b1` is the B187 hardware.

A modified image has been accepted and booted on B187 (VesselWave), so on that firmware no
signature check stopped it.

## References

- The **besota** project — first public standalone BES OTA flasher; the command semantics and the
  V1/V2 distinction here match its findings.
- Community documentation of the BES firmware container (`FF FF FF FF` + LZMA streams + CRC/NT
  footer) and the Bestechnic SDKs (OpenHarmony `device_soc_bestechnic`), which corroborate the
  flash layout and OTA offsets.
