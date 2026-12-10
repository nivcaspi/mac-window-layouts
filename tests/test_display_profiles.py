import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

MODULE_PATH = Path(__file__).resolve().parents[1] / "display_profiles.py"
SPEC = importlib.util.spec_from_file_location("display_profiles", MODULE_PATH)
profiles = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(profiles)


def display(identity, x, y, width=1920, height=1080, built_in=False, main=False):
    return dict(uuid=identity, x=x, y=y, width=width, height=height,
                pixels_wide=width, pixels_high=height, built_in=built_in,
                main=main, rotation=0, mirrored=False)


DUAL = [display("left", 0, 0, main=True), display("right", 1920, 0)]
LAPTOP = [display("internal", 0, 0, 1512, 982, built_in=True, main=True),
          display("above", -235, -1080)]


class DisplayProfilesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        original = self.root / "windows_position"
        original.mkdir()
        for i, name in enumerate(profiles.DESKTOP_FILES):
            (original / name).write_bytes(b"legacy desktop " + str(i).encode())
        (self.root / "desktop1_positions_empty.scpt").write_bytes(b"empty template")

    def files(self, folder):
        return [(folder / name).read_bytes() for name in profiles.DESKTOP_FILES]

    def save(self, displays):
        stage, name, mode, key = profiles.select_profile(self.root, "Save", displays)
        for i, filename in enumerate(profiles.DESKTOP_FILES):
            (stage / filename).write_bytes(b"new desktop " + str(i).encode())
        profiles.finish_profile(self.root, stage, "Save", displays)
        return profiles.find_profile(self.root, displays)[0]

    def test_live_arrangement_shapes(self):
        self.assertEqual(profiles.arrangement(DUAL), "two_external_side_by_side")
        self.assertEqual(profiles.arrangement(LAPTOP), "external_above_laptop")
        below = copy.deepcopy(LAPTOP)
        below[1]["y"] = 982
        self.assertEqual(profiles.arrangement(below), "other")

    def test_fingerprint_ignores_enumeration_order(self):
        self.assertEqual(profiles.fingerprint(LAPTOP), profiles.fingerprint(list(reversed(LAPTOP))))

    def test_fingerprint_distinguishes_identity_geometry_resolution_and_primary(self):
        for field, value in [("uuid", "other-screen"), ("x", 20), ("height", 1200),
                             ("main", False), ("rotation", 90), ("pixels_wide", 3840)]:
            changed = copy.deepcopy(LAPTOP)
            changed[0][field] = value
            self.assertNotEqual(profiles.fingerprint(LAPTOP), profiles.fingerprint(changed), field)

    def test_migration_preserves_originals_and_is_idempotent(self):
        before = self.files(self.root / "windows_position")
        profiles.migrate_legacy(self.root)
        migrated = self.root / "profiles/two_external_side_by_side"
        self.assertEqual(self.files(migrated), before)
        (migrated / profiles.DESKTOP_FILES[0]).write_bytes(b"saved update")
        profiles.migrate_legacy(self.root)
        self.assertEqual(self.files(self.root / "windows_position"), before)
        self.assertEqual((migrated / profiles.DESKTOP_FILES[0]).read_bytes(), b"saved update")

    def test_unknown_laptop_setup_cannot_restore_legacy_profile(self):
        with self.assertRaisesRegex(ValueError, "No saved layout"):
            profiles.select_profile(self.root, "Restore", LAPTOP)

    def test_clean_checkout_first_save_needs_no_personal_legacy_files(self):
        for p in (self.root / "windows_position").iterdir():
            p.unlink()
        (self.root / "windows_position").rmdir()
        with self.assertRaisesRegex(ValueError, "No saved layout"):
            profiles.select_profile(self.root, "Restore", LAPTOP)
        folder = self.save(LAPTOP)
        self.assertEqual(profiles.select_profile(self.root, "Restore", LAPTOP)[0], folder)

    def test_partial_legacy_files_are_not_silently_discarded(self):
        (self.root / "windows_position" / profiles.DESKTOP_FILES[2]).unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            profiles.select_profile(self.root, "Save", LAPTOP)

    def test_new_save_isolated_from_old_profile(self):
        before = self.files(self.root / "windows_position")
        new = self.save(LAPTOP)
        self.assertEqual(self.files(self.root / "profiles/two_external_side_by_side"), before)
        self.assertEqual(self.files(self.root / "windows_position"), before)
        selected, name, mode, key = profiles.select_profile(self.root, "Restore", LAPTOP)
        self.assertEqual(selected, new)
        self.assertEqual(mode, "exact")

    def test_incomplete_save_never_becomes_active(self):
        stage, *_ = profiles.select_profile(self.root, "Save", LAPTOP)
        (stage / profiles.DESKTOP_FILES[2]).unlink()
        with self.assertRaisesRegex(ValueError, "Not all three"):
            profiles.finish_profile(self.root, stage, "Save", LAPTOP)
        self.assertIsNone(profiles.find_profile(self.root, LAPTOP))

    def test_mid_save_disconnect_preserves_previous_profile(self):
        original = self.save(LAPTOP)
        before = self.files(original)
        stage, *_ = profiles.select_profile(self.root, "Save", LAPTOP)
        (stage / profiles.DESKTOP_FILES[0]).write_bytes(b"interrupted change")
        with self.assertRaisesRegex(ValueError, "changed during"):
            profiles.finish_profile(self.root, stage, "Save", DUAL)
        self.assertEqual(self.files(original), before)

    def test_overwrite_backs_up_all_previous_desktops(self):
        original = self.save(LAPTOP)
        before = self.files(original)
        self.save(LAPTOP)
        backups = list((self.root / "backups/profile_saves").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(self.files(backups[0]), before)

    def test_legacy_binding_only_after_successful_restore(self):
        folder, *_ = profiles.select_profile(self.root, "Restore", DUAL)
        metadata_path = folder / "profile.json"
        import json
        self.assertIsNone(json.loads(metadata_path.read_text())["fingerprint"])
        profiles.finish_profile(self.root, folder, "Restore", DUAL)
        self.assertEqual(json.loads(metadata_path.read_text())["fingerprint"], profiles.fingerprint(DUAL))
        changed = copy.deepcopy(DUAL)
        changed[1]["uuid"] = "a-different-monitor"
        self.assertIsNone(profiles.find_profile(self.root, changed))

    def test_same_aggregate_size_does_not_share_profiles(self):
        horizontal = [display("a", 0, 0, 200, 100, main=True), display("b", 200, 0, 200, 100)]
        vertical = [display("a", 0, 0, 400, 50, main=True), display("b", 0, 50, 400, 50)]
        self.assertNotEqual(profiles.fingerprint(horizontal), profiles.fingerprint(vertical))
        self.save(horizontal)
        self.assertIsNone(profiles.find_profile(self.root, vertical))

    def test_mirroring_does_not_match_legacy_topology(self):
        mirrored = copy.deepcopy(DUAL)
        mirrored[1]["mirrored"] = True
        profiles.migrate_legacy(self.root)
        self.assertIsNone(profiles.find_profile(self.root, mirrored))

    def test_explicit_identity_alias_keeps_both_matches_and_window_files(self):
        folder = self.save(DUAL)
        before = self.files(folder)
        changed = copy.deepcopy(DUAL)
        changed[1]["uuid"] = "new-identifier-same-geometry"
        self.assertIsNone(profiles.find_profile(self.root, changed))
        profiles.register_equivalent(self.root, folder, changed)
        for screens in (DUAL, changed):
            selected, *_ = profiles.select_profile(self.root, "Restore", screens)
            self.assertEqual(selected, folder)
            profiles.finish_profile(self.root, folder, "Restore", screens)
        self.assertEqual(self.files(folder), before)

    def test_identity_alias_rejects_geometry_or_primary_changes(self):
        folder = self.save(DUAL)
        before = (folder / "profile.json").read_bytes()
        for field, value in [("x", 2000), ("main", True), ("width", 1680), ("built_in", True)]:
            changed = copy.deepcopy(DUAL)
            changed[1][field] = value
            with self.assertRaisesRegex(ValueError, "differs"):
                profiles.register_equivalent(self.root, folder, changed)
        self.assertEqual((folder / "profile.json").read_bytes(), before)

    def test_saving_through_alias_preserves_original_match(self):
        folder = self.save(DUAL)
        changed = copy.deepcopy(DUAL)
        changed[1]["uuid"] = "updated-identifier"
        profiles.register_equivalent(self.root, folder, changed)
        self.save(changed)
        for screens in (DUAL, changed):
            self.assertEqual(profiles.find_profile(self.root, screens)[0], folder)

    def test_alias_repair_is_backed_up_and_idempotent(self):
        folder = self.save(DUAL)
        changed = copy.deepcopy(DUAL)
        changed[1]["uuid"] = "new-identifier"
        before = (folder / "profile.json").read_bytes()
        profiles.register_equivalent(self.root, folder, changed)
        profiles.register_equivalent(self.root, folder, changed)
        backups = list((self.root / "backups/profile_identity_repairs").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / "profile.json").read_bytes(), before)

    def test_reconnect_uuid_changes_match_known_hardware_and_geometry(self):
        screens = copy.deepcopy(DUAL)
        for d in screens:
            d.update(vendor_id=13351, model_id=2452, serial_number=0)
        folder = self.save(screens)
        reconnected = copy.deepcopy(screens)
        for d in reconnected:
            d["uuid"] = "reconnected-" + d["uuid"]
        selected, *_ = profiles.select_profile(self.root, "Restore", reconnected)
        self.assertEqual(selected, folder)
        profiles.finish_profile(self.root, folder, "Restore", reconnected)

    def test_hardware_matching_still_rejects_model_serial_and_geometry_changes(self):
        screens = copy.deepcopy(DUAL)
        for d in screens:
            d.update(vendor_id=13351, model_id=2452, serial_number=10)
        self.save(screens)
        for field, value in [("vendor_id", 200), ("model_id", 900), ("serial_number", 20),
                             ("x", 2000), ("main", True), ("width", 1680)]:
            changed = copy.deepcopy(screens)
            changed[1][field] = value
            self.assertIsNone(profiles.find_profile(self.root, changed), field)

    def test_new_hardware_fields_preserve_existing_uuid_fingerprint(self):
        enriched = copy.deepcopy(DUAL)
        for d in enriched:
            d.update(vendor_id=13351, model_id=2452, serial_number=0)
        self.assertEqual(profiles.fingerprint(DUAL), profiles.fingerprint(enriched))

    def test_explicit_hardware_binding_preserves_window_files(self):
        folder = self.save(DUAL)
        before = self.files(folder)
        enriched = copy.deepcopy(DUAL)
        for d in enriched:
            d.update(vendor_id=13351, model_id=2452, serial_number=0)
            d["uuid"] = "reconnected-" + d["uuid"]
        profiles.bind_hardware(self.root, folder, enriched)
        self.assertEqual(profiles.find_profile(self.root, enriched)[0], folder)
        self.assertEqual(self.files(folder), before)

    def test_successful_legacy_restore_learns_hardware_for_next_reconnect(self):
        folder, *_ = profiles.select_profile(self.root, "Restore", DUAL)
        enriched = copy.deepcopy(DUAL)
        for d in enriched:
            d.update(vendor_id=13351, model_id=2452, serial_number=0)
        profiles.finish_profile(self.root, folder, "Restore", enriched)
        enriched[1]["uuid"] = "new-reconnect-id"
        self.assertEqual(profiles.find_profile(self.root, enriched)[0], folder)


if __name__ == "__main__":
    unittest.main()
