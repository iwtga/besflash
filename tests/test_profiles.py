"""Device-profile registry tests."""
import unittest

from besflash import profiles


class RegistryTests(unittest.TestCase):
    def test_known_device_resolves_by_key(self):
        p = profiles.get("cmf-buds-pro-2")
        self.assertEqual(p.chip, "BES2710IHC")
        self.assertEqual(p.protocol, "v1")
        self.assertEqual(p.ota_boot_addr, 0x18000)
        self.assertEqual(p.rfcomm_channel, 13)

    def test_unknown_key_raises_keyerror_listing_options(self):
        with self.assertRaises(KeyError):
            profiles.get("no-such-device")

    def test_registry_lists_all_profiles(self):
        keys = profiles.available()
        self.assertIn("cmf-buds-pro-2", keys)
        self.assertIn("generic-v1", keys)
        self.assertIn("generic-v2", keys)

    def test_generic_profiles_have_no_preset_address(self):
        # Generic profiles force the user to supply --ota-addr explicitly.
        self.assertIsNone(profiles.get("generic-v1").ota_boot_addr)
        self.assertIsNone(profiles.get("generic-v2").ota_boot_addr)

    def test_verified_flag_distinguishes_tested_devices(self):
        self.assertTrue(profiles.get("cmf-buds-pro-2").verified)
        self.assertFalse(profiles.get("generic-v1").verified)


if __name__ == "__main__":
    unittest.main()
