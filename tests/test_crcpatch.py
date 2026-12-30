"""CRC-patch tests.

BES application images carry an ASCII footer `CRC32_OF_IMAGE=0x<8 hex>` and are
CRC32-gated: a modified image must have this value recomputed or the bootloader
rejects it. The algorithm (zlib CRC32 over everything up to the hex digits) was
verified against a real stock image. Golden here is from a synthetic image.
"""
import unittest
import zlib

from besflash import crcpatch


def _synthetic(stored=b"00000000"):
    return b"FIRMWARE-BODY-123" + b"CRC32_OF_IMAGE=0x" + stored + b" NT_MODE_ID=0x87b1\n"


class CrcPatchTests(unittest.TestCase):
    def test_finds_the_crc_hex_offset(self):
        img = _synthetic()
        self.assertEqual(crcpatch.crc_hex_offset(img), 34)

    def test_missing_marker_raises(self):
        with self.assertRaises(crcpatch.NoCrcMarker):
            crcpatch.crc_hex_offset(b"no marker here")

    def test_patch_writes_the_recomputed_crc(self):
        patched = crcpatch.patch_image_crc(_synthetic())
        self.assertIn(b"CRC32_OF_IMAGE=0xE0B8E143", patched)

    def test_patch_leaves_everything_except_the_crc_unchanged(self):
        img = _synthetic()
        patched = crcpatch.patch_image_crc(img)
        self.assertEqual(len(patched), len(img))
        off = crcpatch.crc_hex_offset(img)
        self.assertEqual(patched[:off], img[:off])
        self.assertEqual(patched[off + 8:], img[off + 8:])

    def test_patched_image_is_self_consistent(self):
        patched = crcpatch.patch_image_crc(_synthetic(stored=b"DEADBEEF"))
        off = crcpatch.crc_hex_offset(patched)
        stored = int(patched[off:off + 8], 16)
        self.assertEqual(stored, zlib.crc32(patched[:off]) & 0xFFFFFFFF)

    def test_patch_is_idempotent(self):
        once = crcpatch.patch_image_crc(_synthetic())
        twice = crcpatch.patch_image_crc(once)
        self.assertEqual(once, twice)

    def test_already_valid_image_is_reported_unchanged(self):
        valid = crcpatch.patch_image_crc(_synthetic())
        self.assertFalse(crcpatch.needs_patch(valid))
        self.assertTrue(crcpatch.needs_patch(_synthetic()))


if __name__ == "__main__":
    unittest.main()
