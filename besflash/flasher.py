"""Flash orchestration: handshake -> init -> metadata -> erase -> transfer -> apply.

The transport is injected (anything with send/recv/close), so the whole sequence is
testable offline and the CLI's --dry-run can confirm the device accepts an image
without writing a single byte to flash.

Derived from besota by nnonickreal (GPL-3.0): https://github.com/nnonickreal/besota
"""
import time
from typing import Callable, Optional

from besflash import protocol

CHECKPOINT_N = 32  # send a CRC checkpoint every N data chunks
ERASE_SETTLE_S = 0.5  # data must start in a window after erase: too soon (still
#                       settling) or too late (session lapses) both return 0x84 busy
STEP_DELAY_S = 0.4  # pace between init steps; some devices reject a rushed sequence


def _noop(_: str) -> None:
    pass


def _expect(transport, cmd: int, ok: bool = False):
    # Keep reading until the expected command byte appears, tolerating unrelated
    # bytes that precede it on the wire. Mirrors besota's recv_packet.
    resp = transport.read_until(cmd, min_len=2 if ok else 1)
    if not resp or resp[0] != cmd:
        got = resp.hex() if resp else "(nothing)"
        raise protocol.ProtocolError(f"expected reply 0x{cmd:02X}, got {got}")
    if ok and (len(resp) < 2 or resp[1] != 0x01):
        raise protocol.ProtocolError(f"command 0x{cmd:02X} not acknowledged: {resp.hex()}")
    return resp


def _negotiate(transport, profile, firmware: bytes, log: Callable[[str], None],
               step_delay: float = STEP_DELAY_S) -> int:
    """Read-only session setup; returns the data-chunk size to use. Writes no flash."""
    transport.send(protocol.build_handshake())
    _expect(transport, 0x8F)
    time.sleep(step_delay)
    transport.send(protocol.build_init1())
    _expect(transport, 0x91)
    time.sleep(step_delay)
    transport.send(protocol.build_init2())
    _expect(transport, 0x8D)
    time.sleep(step_delay)
    transport.send(protocol.build_metadata(firmware))
    meta = _expect(transport, 0x81)
    if profile.protocol == "v1":
        chunk = protocol.parse_meta_response_v1(meta, profile.default_chunk)
    else:
        chunk = profile.default_chunk
    log(f"device accepted image ({len(firmware)} bytes); chunk size {chunk}")
    return chunk


def run_flash(
    transport,
    profile,
    firmware: bytes,
    ota_boot_addr: Optional[int] = None,
    dry_run: bool = False,
    log: Callable[[str], None] = _noop,
    progress: Optional[Callable[[int, int], None]] = None,
    step_delay: float = STEP_DELAY_S,
    erase_settle: float = ERASE_SETTLE_S,
    data_pace: float = 0.0,
    checkpoint_settle: float = 0.0,
    checkpoint_n: Optional[int] = -1,
) -> None:
    """Flash `firmware` to the device behind `transport`. Raises ProtocolError on refusal."""
    addr = ota_boot_addr if ota_boot_addr is not None else profile.ota_boot_addr
    if addr is None:
        raise ValueError(
            f"profile '{profile.key}' has no OTA_BOOT address; pass ota_boot_addr explicitly"
        )

    # -1 (default) means "use the profile's cadence"; None/0 means no mid-stream checkpoints.
    cn = profile.mid_checkpoint_chunks if checkpoint_n == -1 else checkpoint_n

    chunk = _negotiate(transport, profile, firmware, log, step_delay)

    if dry_run:
        log(f"dry-run: would erase at 0x{addr:X}, stream {len(firmware)} bytes, apply. "
            "No mutating command sent.")
        return

    log(f"erasing at 0x{addr:X} ...")
    transport.send(protocol.frame(protocol.CMD_ERASE, protocol.build_erase(addr)))
    _expect(transport, 0x87, ok=True)
    time.sleep(erase_settle)  # device is busy erasing; sending data too soon -> 0x84 busy

    total = len(firmware)
    block_start = 0
    sent = 0
    idx = 0
    for ch in protocol.iter_chunks(firmware, chunk):
        transport.send(protocol.frame(protocol.CMD_DATA, ch))
        if profile.protocol == "v1":
            _expect(transport, protocol.CMD_FLOW_CTRL)
        sent += len(ch)
        idx += 1
        if progress is not None:
            progress(sent, total)
        if data_pace:
            time.sleep(data_pace)  # throttle so we don't outrun the device's flash writes
        if cn and idx % cn == 0:
            transport.send(protocol.build_crc_checkpoint(protocol.crc32(firmware[block_start:sent])))
            _expect(transport, 0x83, ok=True)
            block_start = sent
            if checkpoint_settle:
                time.sleep(checkpoint_settle)  # let the device commit the block to flash

    if block_start < total:
        transport.send(protocol.build_crc_checkpoint(protocol.crc32(firmware[block_start:])))
        _expect(transport, 0x83, ok=True)

    log("applying ...")
    transport.send(protocol.frame(protocol.CMD_APPLY))
    _expect(transport, 0x84)
    transport.send(protocol.frame(protocol.CMD_FINISH, protocol.MAGIC))
    try:
        _expect(transport, 0x93)
    except protocol.ProtocolError:
        log("no finish reply (device likely rebooted) - ok")
    log("done.")
