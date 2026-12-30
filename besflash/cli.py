"""besflash command-line interface.

    besflash list
    besflash flash <device> <mac> --image fw.bin [--dry-run]
    besflash flash generic-v1 <mac> --image fw.bin --ota-addr 0x18000 --dry-run

A real flash (no --dry-run) requires --yes, and an unverified profile requires an
explicit --ota-addr. --dry-run runs the read-only handshake + metadata negotiation
on the device and reports whether it accepts the image, writing nothing.
"""
import argparse
import sys

from besflash import crcpatch, flasher, profiles, protocol
from besflash.transport import DebugTransport, RfcommTransport


def _parse_addr(text):
    return int(text, 16) if text else None


def _cmd_list(_):
    for key in profiles.available():
        p = profiles.get(key)
        addr = f"0x{p.ota_boot_addr:X}" if p.ota_boot_addr is not None else "(supply --ota-addr)"
        mark = "verified" if p.verified else "UNVERIFIED"
        print(f"  {key:16} {p.label:32} {p.protocol}  ota={addr:16} [{mark}]")
    return 0


def _cmd_flash(args):
    profile = profiles.get(args.device)
    addr = _parse_addr(args.ota_addr) if args.ota_addr else profile.ota_boot_addr
    if addr is None:
        print(f"[!] profile '{profile.key}' has no verified OTA_BOOT address; pass --ota-addr.")
        return 2
    if not profile.verified and args.ota_addr is None:
        print(f"[!] profile '{profile.key}' is UNVERIFIED; refusing without an explicit --ota-addr.")
        return 2

    with open(args.image, "rb") as f:
        firmware = f.read()

    try:
        if crcpatch.needs_patch(firmware):
            if args.patch_crc:
                firmware = crcpatch.patch_image_crc(firmware)
                print(f"[*] Patched image CRC -> 0x{crcpatch.compute_crc(firmware):08X} (modified image)")
            else:
                print("[!] Image CRC does not match its footer (a modified image?). It will likely "
                      "be rejected. Re-run with --patch-crc to recompute it.")
                return 2
    except crcpatch.NoCrcMarker:
        pass  # not a BES image with a CRC footer; flash as-is

    print(f"[*] Device : {profile.label}  ({profile.chip}, protocol {profile.protocol})")
    print(f"[*] Image  : {args.image}  ({len(firmware):,} bytes, CRC32 0x{protocol.crc32(firmware):08X})")
    print(f"[*] Target : {args.mac} ch{profile.rfcomm_channel}, OTA_BOOT 0x{addr:X}")
    if args.dry_run:
        print("[*] DRY RUN — read-only negotiation, no flash writes.")
    elif not args.yes:
        print("[!] This WILL write flash. Re-run with --yes to proceed (or use --dry-run first).")
        return 2

    t = RfcommTransport(args.mac, args.channel or profile.rfcomm_channel)
    if args.debug:
        t = DebugTransport(t)
    try:
        flasher.run_flash(
            t, profile, firmware,
            ota_boot_addr=addr,
            dry_run=args.dry_run,
            data_pace=args.pace,
            checkpoint_settle=args.checkpoint_settle,
            checkpoint_n=args.checkpoint_n,
            log=lambda m: print(f"    {m}"),
            progress=lambda s, n: print(f"\r    {s}/{n} bytes ({100*s//n}%)", end="", flush=True),
        )
        print()
    except (protocol.ProtocolError, OSError) as e:
        print(f"\n[!] {e}")
        return 1
    finally:
        t.close()
    print("[+] Dry run OK — device accepts the image." if args.dry_run else "[+] Flash complete.")
    return 0


def _cmd_patch(args):
    with open(args.image, "rb") as f:
        data = f.read()
    try:
        before = crcpatch.stored_crc(data)
    except crcpatch.NoCrcMarker:
        print("[!] No CRC32_OF_IMAGE footer found — not a patchable BES image.")
        return 2
    patched = crcpatch.patch_image_crc(data)
    after = crcpatch.compute_crc(patched)
    out = args.out or args.image
    with open(out, "wb") as f:
        f.write(patched)
    verb = "already valid" if before == after else f"0x{before:08X} -> 0x{after:08X}"
    print(f"[+] CRC {verb}; wrote {out}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="besflash", description="Open BES earbud firmware flasher.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list device profiles").set_defaults(func=_cmd_list)
    p = sub.add_parser("patch", help="recompute a modified BES image's CRC footer")
    p.add_argument("image", help="BES firmware image")
    p.add_argument("--out", help="output path (default: overwrite input)")
    p.set_defaults(func=_cmd_patch)
    f = sub.add_parser("flash", help="flash firmware to a device")
    f.add_argument("device", help="profile key (see `besflash list`)")
    f.add_argument("mac", help="device Bluetooth MAC")
    f.add_argument("--image", required=True, help="firmware image to flash")
    f.add_argument("--ota-addr", help="OTA_BOOT address override, e.g. 0x18000")
    f.add_argument("--channel", type=int, default=0, help="RFCOMM channel override")
    f.add_argument("--dry-run", action="store_true", help="read-only: confirm acceptance, write nothing")
    f.add_argument("--yes", action="store_true", help="confirm a real (mutating) flash")
    f.add_argument("--patch-crc", action="store_true",
                   help="recompute the image's CRC footer before flashing (for modified images)")
    f.add_argument("--debug", action="store_true", help="log raw TX/RX with timestamps")
    f.add_argument("--pace", type=float, default=0.0, help="inter-chunk delay (s) to throttle data")
    f.add_argument("--checkpoint-settle", type=float, default=0.0, help="delay (s) after each CRC checkpoint")
    f.add_argument("--checkpoint-n", type=int, default=-1,
                   help="chunks per mid-stream CRC checkpoint (default: profile; 0 = none)")
    f.set_defaults(func=_cmd_flash)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
