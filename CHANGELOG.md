# Changelog

All notable changes to besflash are documented here. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/); versions follow semver.

## [Unreleased]

### Added
- Apply several mods at once: `besflash mod id1,id2 stock.bin --out modded.bin`.
- Mod `b187-keep-charge-limit` (not yet tested on hardware).

## [0.2.1]

### Changed
- **License is now GPL-3.0.** Parts of `protocol.py` and `flasher.py` are derived from besota, which is
  GPL-3.0, so the MIT label on 0.1.0 to 0.2.0 was wrong.
- README: replaced an unfair comparison with besota, and stated what has and has not been tested.

## [0.2.0]

### Added
- Firmware mods: `besflash mods` and `besflash mod <id> <stock> --out`, with a JSON catalog. First
  entry: `b187-mute-dial-ping`, found by VesselWave. Flashed with besflash and confirmed working.
- `besflash unpack` and `besflash pack` for compressed BES images.
- The CMF Buds Pro 2 profile now refuses images that are unpacked, corrupt, have a stale inner or
  outer CRC, or are built for other hardware such as B172.

### Fixed
- `besflash patch` crashed on unpacked images.
- 0.1.0 and 0.1.1 said `patch` / `--patch-crc` was enough for custom firmware. It repairs only the
  outer CRC of a compressed image. Use `mod` or `pack`.
- Removed a README list of "likely BES-based" models that had not been checked.

## [0.1.1]

### Changed
- First release published to PyPI — `pip install besflash` / `pipx install besflash`.
- Automated, token-free publishing via PyPI Trusted Publishing (OIDC); license metadata
  modernized to the PEP 639 SPDX form.

## [0.1.0]

### Added
- Core BES OTA (BESOTA) protocol: handshake, init, metadata, erase, data transfer with V1
  per-chunk flow control and CRC checkpoints, apply, finish (`besflash/protocol.py`).
- Flash orchestration with an injectable transport and a read-only `dry_run` mode
  (`besflash/flasher.py`).
- Device-profile registry with verified per-device configuration (`besflash/profiles.py`).
  First verified profile: **CMF Buds Pro 2 (B187 / BES2710IHC)** — flashed end-to-end on hardware.
- Per-profile checkpoint cadence (`mid_checkpoint_chunks`): some BES devices abort if a CRC
  checkpoint interrupts the data stream, so the whole image is streamed with a single final CRC.
  Discovered on the CMF Buds Pro 2; configurable per device and overridable via `--checkpoint-n`.
- RFCOMM transport (Linux `AF_BLUETOOTH`, pybluez fallback) (`besflash/transport.py`).
- CRC-patching for custom firmware (`besflash/crcpatch.py`): recompute the `CRC32_OF_IMAGE`
  footer a BES image is gated on. Algorithm verified against a real stock image. Exposed as
  `besflash patch` and the flash flag `--patch-crc`; flashing an image whose CRC doesn't match
  is refused unless `--patch-crc` is given.
- `besflash` CLI: `list`, `flash … --dry-run | --yes`, `--ota-addr`, `--channel`.
- Protocol spec, device docs, contributor guide, CI, packaging (pip/pipx, `besflash` entry point).
- Test suite (TDD): protocol encoders, profile registry, and the full flash sequence against a
  fake transport.
