"""Container and mod tests, on synthetic images (no firmware is shipped).

Set BESFLASH_STOCK_B187 to your own stock 1.0.1.74 image to also run the
real-image test, which rebuilds a mod known to boot on hardware.
"""
import hashlib
import os
import unittest
import zlib

from besflash import container, crcpatch, mods


def raw_image(size=300_000):
    body = bytearray((i * 7 + i // 251) & 0xFF for i in range(size))
    # Real images also hold this literal with no digits after it; it is not a CRC.
    body[100:118] = b"CRC32_OF_IMAGE=0x\x00"
    return crcpatch.patch_image_crc(bytes(body) + b"CRC32_OF_IMAGE=0x00000000\nBUILD_DATE=x\n")


def stock_image():
    return container.build(raw_image(), b"CRC32_OF_IMAGE=0x00000000 NT_MODE_ID=0x87b1\n")


class ContainerTests(unittest.TestCase):
    def test_unpack_returns_the_raw_image(self):
        self.assertEqual(container.parse(stock_image()).raw, raw_image())

    def test_repack_without_changes_is_byte_identical(self):
        stock = stock_image()
        self.assertEqual(container.repack(stock, container.parse(stock).raw), stock)

    def test_repack_repairs_both_checksums(self):
        stock = stock_image()
        raw = bytearray(raw_image())
        raw[140_000] ^= 0xFF
        out = container.repack(stock, bytes(raw))
        container.verify(out, "87b1")
        self.assertEqual(container.parse(out).raw[140_000], raw[140_000])

    def test_repack_keeps_untouched_blocks(self):
        stock = stock_image()
        raw = bytearray(raw_image())
        raw[140_000] ^= 0xFF
        before = container.parse(stock).blocks
        after = container.parse(container.repack(stock, bytes(raw))).blocks
        self.assertEqual([a == b for a, b in zip(before, after)], [True, False, False])

    def test_repack_refuses_a_different_size(self):
        with self.assertRaises(container.ContainerError):
            container.repack(stock_image(), raw_image() + b"x")


class VerifyTests(unittest.TestCase):
    def test_accepts_stock(self):
        container.verify(stock_image(), "87b1")

    def test_refuses_an_unpacked_image(self):
        with self.assertRaises(container.ContainerError):
            container.verify(raw_image(), "87b1")

    def test_refuses_another_hardware_revision(self):
        with self.assertRaisesRegex(container.ContainerError, "87b1"):
            container.verify(stock_image(), "72b1")

    def test_refuses_a_stale_outer_crc(self):
        bad = stock_image()
        off = crcpatch.crc_hex_offset(bad)
        with self.assertRaises(container.ContainerError):
            container.verify(bad[:off] + b"00000000" + bad[off + 8:], "87b1")

    def test_refuses_a_stale_inner_crc_even_if_the_outer_is_valid(self):
        raw = bytearray(raw_image())
        raw[5000] ^= 0xFF
        bad = container.build(bytes(raw), b"CRC32_OF_IMAGE=0x00000000 NT_MODE_ID=0x87b1\n")
        with self.assertRaisesRegex(container.ContainerError, "inner"):
            container.verify(bad, "87b1")

    def test_refuses_truncation(self):
        with self.assertRaises(container.ContainerError):
            stock = stock_image()
            container.verify(stock[:len(stock) // 2], "87b1")


class CrcMarkerTests(unittest.TestCase):
    def test_skips_the_literal_without_digits(self):
        raw = raw_image()
        off = crcpatch.crc_hex_offset(raw)
        self.assertGreater(off, 1000)
        self.assertEqual(int(raw[off:off + 8], 16), zlib.crc32(raw[:off]))


class ModTests(unittest.TestCase):
    def mod(self, **over):
        raw = raw_image()
        d = dict(id="t", name="T", description="", profile="cmf-buds-pro-2", firmware="1",
                 raw_sha256=hashlib.sha256(raw).hexdigest(), output_sha256=None, hardware_test="",
                 credits="", edits=[dict(offset=5000, expect=raw[5000:5002].hex(), replace="0102")])
        d.update(over)
        return mods.Mod.from_dict(d)

    def test_apply_changes_only_the_edit_and_the_crc(self):
        out = container.parse(mods.apply(self.mod(), stock_image())).raw
        crc = crcpatch.crc_hex_offset(out)
        changed = {i for i, (a, b) in enumerate(zip(raw_image(), out)) if a != b}
        self.assertEqual(out[5000:5002], b"\x01\x02")
        self.assertLessEqual(changed, {5000, 5001, *range(crc, crc + 8)})

    def test_refuses_the_wrong_base_firmware(self):
        with self.assertRaises(mods.ModError):
            mods.apply(self.mod(raw_sha256="0" * 64), stock_image())

    def test_refuses_unexpected_original_bytes(self):
        with self.assertRaises(mods.ModError):
            mods.apply(self.mod(edits=[dict(offset=5000, expect="ffee", replace="0102")]), stock_image())

    def test_refuses_an_edit_that_changes_length(self):
        with self.assertRaises(mods.ModError):
            self.mod(edits=[dict(offset=5000, expect="ff", replace="0102")])

    def test_shipped_catalog_loads(self):
        self.assertIn("b187-mute-dial-ping", mods.available())

    @unittest.skipUnless(os.environ.get("BESFLASH_STOCK_B187"), "needs your own stock image")
    def test_real_mod_matches_the_build_proven_on_hardware(self):
        with open(os.environ["BESFLASH_STOCK_B187"], "rb") as f:
            stock = f.read()
        container.verify(stock, "87b1")
        mod = mods.get("b187-mute-dial-ping")
        self.assertEqual(hashlib.sha256(mods.apply(mod, stock)).hexdigest(), mod.output_sha256)


if __name__ == "__main__":
    unittest.main()
