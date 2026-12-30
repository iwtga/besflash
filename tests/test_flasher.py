"""End-to-end orchestration tests using a fake transport.

The fake transport records every frame sent and replays scripted device responses
(the handshake/init/metadata replies are the real bytes captured from a BES2710IHC
during recon). Running the flasher against it exercises the complete sequence with no
hardware and no risk, which is exactly what the CLI's --dry-run does.
"""
import struct
import unittest

from besflash import flasher, profiles, protocol


class FakeTransport:
    def __init__(self, responses):
        self.sent = []
        self._responses = list(responses)

    def send(self, data: bytes):
        self.sent.append(data)

    def read_until(self, cmd: int, min_len: int = 1, timeout: float = 15.0) -> bytes:
        resp = self._responses.pop(0)
        idx = resp.find(bytes([cmd]))
        return resp[idx:] if idx != -1 else resp

    def close(self):
        pass


def _mtu_meta_response(mtu: int) -> bytes:
    # 0x81 + "BEST" + u16 status(ok) + u16 mtu
    return bytes([0x81]) + b"BEST" + struct.pack("<HH", 0x0001, mtu)


def _script_for(num_data_chunks: int, mtu: int) -> list:
    resp = [
        bytes.fromhex("8f42455354000000010000000000"),  # handshake (real)
        bytes.fromhex("9101"),                            # init1 (real)
        bytes.fromhex("8d00000000") + b"\x00" * 36,       # init2 (shape of real reply)
        _mtu_meta_response(mtu),                           # metadata
        bytes([0x87, 0x01]),                               # erase ok
    ]
    resp += [bytes([0x8B, 0x01])] * num_data_chunks        # per-chunk flow-ctrl acks
    resp += [bytes([0x83, 0x01])]                          # final crc checkpoint ok
    resp += [bytes([0x84, 0x01])]                          # apply ok
    resp += [bytes([0x93, 0x01])]                          # finish ok
    return resp


class Responder:
    """Fake transport that answers whatever command is asked for (order-independent)."""

    _CANNED = {
        0x8F: bytes.fromhex("8f42455354000000010000000000"),
        0x91: bytes.fromhex("9101"),
        0x8D: bytes.fromhex("8d00000000") + b"\x00" * 36,
        0x81: bytes([0x81]) + b"BEST" + struct.pack("<HH", 0x0001, 128),  # mtu 128 -> chunk 112
        0x87: bytes([0x87, 0x01]),
        0x8B: bytes([0x8B]),
        0x83: bytes([0x83, 0x01]),
        0x84: bytes([0x84, 0x01]),
        0x93: bytes([0x93, 0x01]),
    }

    def __init__(self):
        self.sent = []

    def send(self, data):
        self.sent.append(data)

    def read_until(self, cmd, min_len=1, timeout=15.0):
        return self._CANNED[cmd]

    def close(self):
        pass

    def checkpoints_sent(self):
        return [f for f in self.sent if f[0] == 0x82]


class CheckpointCadenceTests(unittest.TestCase):
    def setUp(self):
        self.image = b"x" * (112 * 100)  # 100 chunks at chunk size 112

    def test_profile_without_mid_checkpoints_sends_only_the_final_crc(self):
        t = Responder()
        flasher.run_flash(t, profiles.get("cmf-buds-pro-2"), self.image,
                          step_delay=0, erase_settle=0)
        self.assertEqual(len(t.checkpoints_sent()), 1)  # final only

    def test_explicit_cadence_sends_periodic_mid_checkpoints(self):
        t = Responder()
        flasher.run_flash(t, profiles.get("cmf-buds-pro-2"), self.image,
                          checkpoint_n=32, step_delay=0, erase_settle=0)
        # 100 chunks -> checkpoints after 32, 64, 96, plus a final for the remainder
        self.assertEqual(len(t.checkpoints_sent()), 4)


class FlashSequenceTests(unittest.TestCase):
    def setUp(self):
        self.profile = profiles.get("cmf-buds-pro-2")
        self.image = bytes(range(256)) + bytes(range(44))  # 300 bytes -> 3 chunks at mtu 128

    def test_full_v1_sequence_sends_expected_frames_in_order(self):
        t = FakeTransport(_script_for(num_data_chunks=3, mtu=128))  # mtu 128 -> chunk 112
        flasher.run_flash(t, self.profile, self.image, step_delay=0, erase_settle=0)

        cmds = [f[0] for f in t.sent]
        self.assertEqual(
            cmds,
            [0x8E, 0x90, 0x8C, 0x80, 0x86, 0x85, 0x85, 0x85, 0x82, 0x88, 0x92],
        )

    def test_erase_targets_the_profile_ota_boot_address(self):
        t = FakeTransport(_script_for(3, mtu=128))
        flasher.run_flash(t, self.profile, self.image, step_delay=0, erase_settle=0)
        erase_frame = next(f for f in t.sent if f[0] == 0x86)
        self.assertEqual(erase_frame[1:], protocol.build_erase(0x18000))

    def test_explicit_address_overrides_the_profile(self):
        t = FakeTransport(_script_for(3, mtu=128))
        flasher.run_flash(t, self.profile, self.image, ota_boot_addr=0x20000, step_delay=0, erase_settle=0)
        erase_frame = next(f for f in t.sent if f[0] == 0x86)
        self.assertEqual(erase_frame[1:], protocol.build_erase(0x20000))

    def test_final_checkpoint_covers_the_whole_image(self):
        t = FakeTransport(_script_for(3, mtu=128))
        flasher.run_flash(t, self.profile, self.image, step_delay=0, erase_settle=0)
        ckpt = next(f for f in t.sent if f[0] == 0x82)
        self.assertEqual(ckpt, protocol.build_crc_checkpoint(protocol.crc32(self.image)))

    def test_data_frames_reconstruct_the_image(self):
        t = FakeTransport(_script_for(3, mtu=128))
        flasher.run_flash(t, self.profile, self.image, step_delay=0, erase_settle=0)
        data = b"".join(f[1:] for f in t.sent if f[0] == 0x85)
        self.assertEqual(data, self.image)

    def test_rejecting_erase_response_raises(self):
        script = _script_for(3, mtu=128)
        script[4] = bytes([0x87, 0x00])  # erase NAK
        t = FakeTransport(script)
        with self.assertRaises(protocol.ProtocolError):
            flasher.run_flash(t, self.profile, self.image, step_delay=0, erase_settle=0)

    def test_dry_run_sends_no_mutating_frames(self):
        t = FakeTransport(_script_for(3, mtu=128))
        flasher.run_flash(t, self.profile, self.image, dry_run=True, step_delay=0, erase_settle=0)
        cmds = [f[0] for f in t.sent]
        for mutating in (0x86, 0x85, 0x88, 0x92):
            self.assertNotIn(mutating, cmds)


if __name__ == "__main__":
    unittest.main()
