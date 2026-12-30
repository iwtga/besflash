---
name: Device request / new profile
about: Ask for support for a BES earbud, or share recon to build a profile
title: "[device] <brand + model>"
labels: device-profile
---

**Device**: brand, model, and model/revision code if known (e.g. "CMF Buds Pro 2 (B187)")
**Chip** (if known): e.g. BES2710IHC

### Recon (all read-only — safe)
Please run on Linux with the buds paired, and paste the output. Redact your serial and BT address.

- `sdptool records <MAC>` — which RFCOMM channel is the firmware-update service?
- `besflash flash generic-v1 <MAC> --image <stock-fw> --dry-run` (if you have a stock image), or
  the raw handshake/metadata replies if you captured them.

### What do you have?
- [ ] A stock firmware image for this device (and where it came from)
- [ ] The flash (OTA_BOOT) offset, and how you derived it
- [ ] Ability to test a flash on hardware you can risk

Anything else you know about the device's update conditions (must be in case? etc.).
