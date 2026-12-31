<div align="center">

```
 ┌───────────────────────────────────────────────┐
 │   ___  ___ ___ ___ _      _   ___ _  _          │
 │  | _ )| __/ __| __| |    /_\ / __| || |   ((• ))│
 │  | _ \| _|\__ \ _|| |__ / _ \\__ \ __ |    )  ) │
 │  |___/|___|___/_| |____/_/ \_\___/_||_|   (( •))│
 │                                                 │
 │   flash BES earbuds. no vendor app. no guessing.│
 └───────────────────────────────────────────────┘
```

# besflash

**Open, cross-platform firmware flasher for Bestechnic (BES) Bluetooth earbuds — with verified, per-device profiles so you never guess the one setting that bricks.**

</div>

[![tests](https://github.com/iwtga/besflash/actions/workflows/tests.yml/badge.svg)](https://github.com/iwtga/besflash/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![deps](https://img.shields.io/badge/runtime%20deps-none-brightgreen)

A huge share of wireless earbuds — Nothing, CMF, and many white-label brands — run on
**Bestechnic (BES)** chips that accept firmware over a Bluetooth RFCOMM "BESOTA" channel.
`besflash` speaks that protocol directly, so you can flash stock or custom firmware **without
the vendor app**, from the command line or as a Python library.

> ⚠️ **Flashing firmware can brick hardware.** Read [SAFETY](#safety) first. `besflash` is
> built to minimise that risk — verified profiles, a read-only `--dry-run`, and refusal to
> flash a device it hasn't been told how to flash — but the risk is never zero. No warranty.

---

## Why besflash

| | besflash | raw/other BES flashers |
|---|---|---|
| **Verified device profiles** | ✅ chip, protocol, flash offset & channel pinned per device and confirmed on hardware | ❌ you pick the flash offset from a dropdown — wrong value bricks |
| **Cross-platform** | ✅ Linux-first via stdlib `AF_BLUETOOTH`, zero runtime deps | ⚠️ often Windows/pybluez only |
| **Read-only dry-run** | ✅ confirms the device accepts an image, writes nothing | ❌ |
| **Guardrails** | ✅ refuses unverified profiles without an explicit, acknowledged offset | ❌ |
| **Tested** | ✅ TDD, unit-tested protocol & orchestration | ❌ usually none |
| **Library API** | ✅ clean, injectable transport | ⚠️ |

`besflash` stands on the shoulders of the community that first reverse-engineered the BES OTA
protocol — see [CREDITS](#credits). Its job is to make that knowledge **safe, portable, tested,
and easy to extend to new devices.**

---

## Supported devices

Run `besflash list` for the live list. Profiles marked **verified** have been confirmed on real
hardware end-to-end.

| Profile key | Device | Chip | Status |
|---|---|---|---|
| `cmf-buds-pro-2` | CMF Buds Pro 2 (B187) | BES2710IHC | ✅ verified |
| `generic-v1` | any BES BESOTA-V1 device | — | ⚠️ needs `--ota-addr` |
| `generic-v2` | any BES BESOTA-V2 device | — | ⚠️ needs `--ota-addr` |

**Your device isn't listed?** Adding one is the most valuable contribution you can make — see
[CONTRIBUTING](CONTRIBUTING.md). Most of the work is read-only recon that can't hurt the device.

### Is my device BES-based?

Check a teardown, the firmware file name, or the FCC photos for a chip marked **BES2xxx**. Brands
mix chip vendors between models, so don't assume from the name. Then follow the read-only recon
steps in [CONTRIBUTING](CONTRIBUTING.md) and open a
[device request](.github/ISSUE_TEMPLATE/device_request.md).

---

## Install

```bash
pipx install besflash        # or: pip install besflash
# from source:
git clone https://github.com/iwtga/besflash && cd besflash && pip install -e .
```

Linux needs no extra dependencies (uses the kernel's Bluetooth stack directly). On Windows/macOS
install the extra: `pip install "besflash[nonlinux]"`.

---

## Usage

```bash
# 1. See what besflash can flash
besflash list

# 2. Dry run — read-only. Negotiates with the device and reports whether it accepts the
#    image. Writes NOTHING to flash. Always do this first.
besflash flash cmf-buds-pro-2 2C:BE:EE:xx:xx:xx --image fw.bin --dry-run

# 3. Real flash (requires --yes)
besflash flash cmf-buds-pro-2 2C:BE:EE:xx:xx:xx --image fw.bin --yes

# Unverified / unknown device: you must supply and acknowledge the flash offset
besflash flash generic-v1 AA:BB:CC:DD:EE:FF --image fw.bin --ota-addr 0x18000 --dry-run
```

As a library:

```python
from besflash import flasher, profiles
from besflash.transport import RfcommTransport

profile = profiles.get("cmf-buds-pro-2")
t = RfcommTransport("2C:BE:EE:xx:xx:xx", profile.rfcomm_channel)
flasher.run_flash(t, profile, open("fw.bin", "rb").read(), dry_run=True, log=print)
```

---

## Firmware mods

A mod is a small JSON file listing the bytes to change. besflash applies it to **your own** stock
image and repairs both checksums. No vendor firmware is distributed here.

```bash
besflash mods                                                   # what exists, and who tested it
besflash mod b187-mute-dial-ping stock.bin --out silent.bin     # build it from your stock image
besflash flash cmf-buds-pro-2 <MAC> --image silent.bin --dry-run
```

| Mod | Device | What it does | Hardware test |
|---|---|---|---|
| `b187-mute-dial-ping` | CMF Buds Pro 2 (B187), 1.0.1.74 | Silences the ping on each step of the case dial | By [VesselWave](https://github.com/VesselWave/nothing-x), who found it, using the vendor updater, and by iwtga using besflash |
| `b187-keep-charge-limit` | CMF Buds Pro 2 (B187), 1.0.1.74 | Keeps the hidden charge limit on; stock resets it whenever a phone connects | **Not yet tested** |

Combine mods with a comma: `besflash mod b187-mute-dial-ping,b187-keep-charge-limit ...`

To make your own, `besflash unpack stock.bin --out raw.bin`, edit `raw.bin` without changing its
size, then `besflash pack raw.bin --stock stock.bin --out modded.bin`. See
[CONTRIBUTING](CONTRIBUTING.md#add-a-firmware-mod).

A mod with a bug can stop the earbuds from booting, and nobody has confirmed a way back from that
state on this device.

---

## Safety

- **Always `--dry-run` first.** It proves the handshake and that the device accepts your image,
  without writing anything.
- **Keep the stock firmware** for your device before flashing anything custom. Re-flashing stock
  is the recovery path.
- **Follow the device's update conditions.** Many BES earbuds only accept firmware data when
  **docked in the case** and freshly powered on. `besflash` can't enforce this — you must.
- **Don't interrupt a flash.** On most BES devices the bootloader (below the app image) is left
  intact, so an interrupted flash drops into a re-flashable recovery state rather than a hard
  brick — but don't rely on it.
- besflash refuses to flash a device whose profile has no **verified** flash offset unless you
  pass `--ota-addr` explicitly, because that address is the value most likely to brick hardware.

See [docs/PROTOCOL.md](docs/PROTOCOL.md) for exactly what each step does on the wire.

---

## How it works

`besflash` connects to the device's BESOTA RFCOMM channel and runs the BES OTA sequence:
handshake → init → metadata (size + CRC) → erase → streamed data with per-chunk flow control and
CRC checkpoints → apply → finish. Full protocol spec: **[docs/PROTOCOL.md](docs/PROTOCOL.md)**.
Device-specific values live in **[docs/DEVICES.md](docs/DEVICES.md)**.

---

## Contributing

New device profiles, platform fixes, and protocol notes are all welcome — start with
**[CONTRIBUTING.md](CONTRIBUTING.md)**. Adding a device is mostly safe, read-only recon.

```bash
python -m unittest discover -s tests   # run the test suite (no hardware needed)
```

## Credits

The BES OTA / BESOTA protocol was reverse-engineered by the wider earbud-hacking community,
notably the **besota** project and contributors who documented the BES firmware format. besflash
reimplements that protocol cleanly and portably, adds verified device profiles and safety rails,
and aims to be the easiest and safest place to start. See [docs/PROTOCOL.md](docs/PROTOCOL.md) for
references.

## License

MIT — see [LICENSE](LICENSE). Provided **as is, with no warranty**; flashing firmware is at your
own risk.
