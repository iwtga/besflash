"""Wire-protocol encoder tests for the BES OTA (BESOTA) protocol.

Golden bytes are either fixed protocol constants (handshake/init, verified against a
live BES2710IHC device) or derived from a small synthetic image so the repo ships no
firmware. The encoders must reproduce them independently.
"""
import struct
import unittest
import zlib

from besflash import protocol


class FrameTests(unittest.TestCase):
    def test_frame_is_command_byte_then_raw_payload(self):
        self.assertEqual(protocol.frame(0x85, b"\x01\x02"), b"\x85\x01\x02")

    def test_frame_with_empty_payload_is_just_the_command(self):
        self.assertEqual(protocol.frame(0x88), b"\x88")


class HandshakeInitTests(unittest.TestCase):
    def test_handshake_request(self):
        self.assertEqual(protocol.build_handshake().hex(), "8e42455354")

    def test_init1_request(self):
        self.assertEqual(protocol.build_init1().hex(), "9000")

    def test_init2_request_carries_fixed_session_payload(self):
        self.assertEqual(
            protocol.build_init2().hex(),
            "8c42455354" + "00" * 32 + "010203040496cefd",
        )


class MetadataTests(unittest.TestCase):
    def test_metadata_request_is_magic_size_crc(self):
        img = bytes([0xAB]) * 1000
        self.assertEqual(
            protocol.build_metadata(img).hex(), "8042455354e803000064f970a6"
        )

    def test_meta_response_v1_returns_negotiated_chunk_size(self):
        resp = bytes([0x81]) + b"BEST" + struct.pack("<H", 0x0001) + struct.pack("<H", 656)
        self.assertEqual(protocol.parse_meta_response_v1(resp, default_chunk=512), 640)

    def test_meta_response_v1_rejects_nonok_status(self):
        resp = bytes([0x81]) + b"BEST" + struct.pack("<H", 0x0000) + struct.pack("<H", 656)
        with self.assertRaises(protocol.ProtocolError):
            protocol.parse_meta_response_v1(resp, default_chunk=512)


class EraseTests(unittest.TestCase):
    def test_erase_payload_embeds_address_and_crc_at_0x18000(self):
        self.assertEqual(
            protocol.build_erase(0x18000).hex(),
            "5800000000800100" + "00" * 80 + "cb5dee3f",
        )

    def test_erase_address_changes_the_trailing_crc(self):
        self.assertNotEqual(protocol.build_erase(0x18000), protocol.build_erase(0x20000))

    def test_erase_body_is_always_92_bytes(self):
        self.assertEqual(len(protocol.build_erase(0x18000)), 92)


class CrcCheckpointTests(unittest.TestCase):
    def test_checkpoint_payload_is_magic_plus_crc(self):
        crc = zlib.crc32(bytes([0xAB]) * 1000) & 0xFFFFFFFF
        self.assertEqual(
            protocol.build_crc_checkpoint(crc).hex(), "824245535464f970a6"
        )


class DataChunkingTests(unittest.TestCase):
    def test_chunks_cover_the_whole_image_in_order(self):
        img = bytes(range(256)) * 5  # 1280 bytes
        chunks = list(protocol.iter_chunks(img, chunk_size=653))
        self.assertEqual(b"".join(chunks), img)

    def test_no_chunk_exceeds_chunk_size(self):
        img = bytes(range(256)) * 5
        chunks = list(protocol.iter_chunks(img, chunk_size=653))
        self.assertTrue(all(len(c) <= 653 for c in chunks))

    def test_last_chunk_holds_the_remainder(self):
        img = b"x" * 1000
        chunks = list(protocol.iter_chunks(img, chunk_size=653))
        self.assertEqual([len(c) for c in chunks], [653, 347])


if __name__ == "__main__":
    unittest.main()
