# Changelog

All notable changes to besflash are documented here. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/); versions follow semver.

## [Unreleased]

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
- `besflash` CLI: `list`, `flash … --dry-run | --yes`, `--ota-addr`, `--channel`.
- Protocol spec, device docs, contributor guide, CI, packaging (pip/pipx, `besflash` entry point).
- Test suite (TDD): protocol encoders, profile registry, and the full flash sequence against a
  fake transport.
