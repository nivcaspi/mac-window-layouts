#!/usr/bin/python3
"""Display detection and isolated, transactional layout profiles (stdlib only)."""
import argparse
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent
DESKTOP_FILES = tuple("desktop%d_positions.scpt" % i for i in range(1, 4))


class Point(C.Structure):
    _fields_ = [("x", C.c_double), ("y", C.c_double)]


class Size(C.Structure):
    _fields_ = [("width", C.c_double), ("height", C.c_double)]


class Rect(C.Structure):
    _fields_ = [("origin", Point), ("size", Size)]


def detect_displays():
    cg = C.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cs = C.CDLL("/System/Library/Frameworks/ColorSync.framework/ColorSync")
    cg.CGGetActiveDisplayList.argtypes = [C.c_uint32, C.POINTER(C.c_uint32), C.POINTER(C.c_uint32)]
    cg.CGGetActiveDisplayList.restype = C.c_int32
    cg.CGDisplayBounds.argtypes = [C.c_uint32]
    cg.CGDisplayBounds.restype = Rect
    cg.CGMainDisplayID.restype = C.c_uint32
    for name in ("CGDisplayIsBuiltin", "CGDisplayPixelsWide", "CGDisplayPixelsHigh", "CGDisplayMirrorsDisplay", "CGDisplayVendorNumber", "CGDisplayModelNumber", "CGDisplaySerialNumber"):
        function = getattr(cg, name)
        function.argtypes = [C.c_uint32]
        function.restype = C.c_size_t if name in ("CGDisplayPixelsWide", "CGDisplayPixelsHigh") else C.c_uint32
    cg.CGDisplayRotation.argtypes = [C.c_uint32]
    cg.CGDisplayRotation.restype = C.c_double
    cs.CGDisplayCreateUUIDFromDisplayID.argtypes = [C.c_uint32]
    cs.CGDisplayCreateUUIDFromDisplayID.restype = C.c_void_p
    cf.CFUUIDCreateString.argtypes = [C.c_void_p, C.c_void_p]
    cf.CFUUIDCreateString.restype = C.c_void_p
    cf.CFStringGetCString.argtypes = [C.c_void_p, C.c_char_p, C.c_long, C.c_uint32]
    cf.CFStringGetCString.restype = C.c_bool
    cf.CFRelease.argtypes = [C.c_void_p]
    ids = (C.c_uint32 * 32)()
    count = C.c_uint32()
    if cg.CGGetActiveDisplayList(32, ids, C.byref(count)) or not count.value:
        raise ValueError("Could not read active displays; no layout was selected.")
    main_id = cg.CGMainDisplayID()
    displays = []
    for display_id in ids[:count.value]:
        bounds = cg.CGDisplayBounds(display_id)
        display_uuid = cs.CGDisplayCreateUUIDFromDisplayID(display_id)
        if not display_uuid:
            raise ValueError("Could not identify a display; no layout was selected.")
        text = None
        try:
            text = cf.CFUUIDCreateString(None, display_uuid)
            buffer = C.create_string_buffer(128)
            if not text or not cf.CFStringGetCString(text, buffer, len(buffer), 0x08000100):
                raise ValueError("Could not read a display identity.")
            identity = buffer.value.decode("utf-8")
        finally:
            if text:
                cf.CFRelease(text)
            cf.CFRelease(display_uuid)
        displays.append({
            "uuid": identity, "built_in": bool(cg.CGDisplayIsBuiltin(display_id)),
            "main": display_id == main_id,
            "x": round(bounds.origin.x), "y": round(bounds.origin.y),
            "width": round(bounds.size.width), "height": round(bounds.size.height),
            "pixels_wide": int(cg.CGDisplayPixelsWide(display_id)),
            "pixels_high": int(cg.CGDisplayPixelsHigh(display_id)),
            "rotation": round(cg.CGDisplayRotation(display_id)),
            "mirrored": bool(cg.CGDisplayMirrorsDisplay(display_id)),
            "vendor_id": int(cg.CGDisplayVendorNumber(display_id)),
            "model_id": int(cg.CGDisplayModelNumber(display_id)),
            "serial_number": int(cg.CGDisplaySerialNumber(display_id)),
        })
    return sorted(displays, key=lambda d: (d["uuid"], d["x"], d["y"]))


def fingerprint(displays):
    # Include primary display and global origins: changing either changes AX coordinates.
    # Preserve existing UUID fingerprints when richer hardware data is introduced.
    canonical = sorted(({k: v for k, v in d.items() if k not in HARDWARE_FIELDS} for d in displays), key=lambda d: (d["uuid"], d["x"], d["y"]))
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def arrangement(displays):
    if len(displays) != 2 or any(d["mirrored"] for d in displays):
        return "other"
    internal = [d for d in displays if d["built_in"]]
    external = [d for d in displays if not d["built_in"]]
    if len(external) == 2:
        left, right = sorted(external, key=lambda d: d["x"])
        vertical_overlap = min(left["y"] + left["height"], right["y"] + right["height"]) - max(left["y"], right["y"])
        if left["x"] + left["width"] <= right["x"] and vertical_overlap > 0:
            return "two_external_side_by_side"
    if len(internal) == len(external) == 1:
        laptop, monitor = internal[0], external[0]
        horizontal_overlap = min(laptop["x"] + laptop["width"], monitor["x"] + monitor["width"]) - max(laptop["x"], monitor["x"])
        if monitor["y"] + monitor["height"] <= laptop["y"] and horizontal_overlap > 0:
            return "external_above_laptop"
    return "other"


def profile_name(displays):
    return {
        "two_external_side_by_side": "Two external screens - laptop closed",
        "external_above_laptop": "External screen above open laptop",
    }.get(arrangement(displays), "Display setup " + fingerprint(displays)[:8])


def write_json(path, value):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, path)


def complete_files(folder):
    return all((folder / name).is_file() and (folder / name).stat().st_size > 0 for name in DESKTOP_FILES)


def accepted_fingerprints(metadata):
    return {metadata.get("fingerprint"), *metadata.get("fingerprint_aliases", [])} - {None}


HARDWARE_FIELDS = ("vendor_id", "model_id", "serial_number")


def hardware_fingerprint(displays):
    # Serial zero is common: identical models in identical roles are interchangeable.
    # In that case geometry and the primary-display role still have to match exactly.
    if not displays or any(not d.get("vendor_id") or not d.get("model_id")
                           or "serial_number" not in d for d in displays):
        return None
    canonical = sorted(json.dumps({k: v for k, v in d.items() if k != "uuid"}, sort_keys=True)
                       for d in displays)
    return hashlib.sha256(json.dumps(canonical).encode()).hexdigest()


def matches_profile(metadata, displays):
    known_hardware = metadata.get("hardware_fingerprint")
    actual_hardware = hardware_fingerprint(displays)
    if known_hardware and known_hardware != actual_hardware:
        return False
    return (fingerprint(displays) in accepted_fingerprints(metadata)
            or bool(known_hardware and known_hardware == actual_hardware))


def geometry_signature(displays):
    """All coordinate-affecting fields, excluding monitor identity only."""
    return sorted(json.dumps({k: v for k, v in d.items() if k not in ("uuid",) + HARDWARE_FIELDS}, sort_keys=True)
                  for d in displays)


def bind_hardware(root, folder, displays):
    """Explicitly initialize reliable matching for a confirmed existing profile."""
    folder = folder.resolve()
    if folder.parent != (root / "profiles").resolve() or not complete_files(folder):
        raise ValueError("Select a complete profile in this project.")
    path = folder / "profile.json"
    metadata = json.loads(path.read_text())
    if geometry_signature(metadata.get("displays") or []) != geometry_signature(displays):
        raise ValueError("Display geometry differs; the existing profile was not changed.")
    key = hardware_fingerprint(displays)
    if not key:
        raise ValueError("Reliable hardware model information is unavailable.")
    metadata.update(hardware_fingerprint=key, hardware_displays=displays)
    write_json(path, metadata)


def register_equivalent(root, folder, displays):
    """Explicit repair only: never guess new monitor identities during Restore."""
    folder = folder.resolve()
    if folder.parent != (root / "profiles").resolve():
        raise ValueError("Select a profile directly within this project's profiles folder.")
    path = folder / "profile.json"
    metadata = json.loads(path.read_text())
    if metadata.get("status") != "complete" or not complete_files(folder):
        raise ValueError("Cannot register an incomplete profile.")
    known_displays = metadata.get("displays")
    if not known_displays or geometry_signature(known_displays) != geometry_signature(displays):
        raise ValueError("Screen geometry, resolution, primary display or built-in screen differs. Saved settings were left untouched.")
    key = fingerprint(displays)
    if key in accepted_fingerprints(metadata):
        return
    backup = root / "backups" / "profile_identity_repairs" / (folder.name + "-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    backup.mkdir(parents=True)
    shutil.copy2(path, backup / "profile.json")
    metadata["fingerprint_aliases"] = sorted(set(metadata.get("fingerprint_aliases", [])) | {key})
    observations = metadata.setdefault("identity_observations", [])
    observations.append({"fingerprint": key, "displays": displays,
                         "registered_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    write_json(path, metadata)


def migrate_legacy(root):
    """Copy, never move or rewrite, the original three layout files."""
    profiles = root / "profiles"
    profiles.mkdir(exist_ok=True)
    target = profiles / "two_external_side_by_side"
    if target.exists():
        return
    source = root / "windows_position"
    # A fresh public checkout has no personal or legacy layouts to migrate.
    # Save creates its first profile from the empty template instead.
    if not source.exists():
        return
    if not complete_files(source):
        raise ValueError("The original three desktop files are incomplete; migration stopped.")
    temporary = profiles / (".migration-" + uuid.uuid4().hex)
    temporary.mkdir()
    for name in DESKTOP_FILES:
        shutil.copy2(source / name, temporary / name)
    write_json(temporary / "profile.json", {
        "version": 1, "name": "Two external screens - laptop closed",
        "mode": "legacy", "status": "complete", "fingerprint": None,
        "displays": None, "legacy_arrangement": "two_external_side_by_side",
        "note": "Original settings preserved byte-for-byte. Display identities bind on first successful use of this arrangement.",
    })
    temporary.rename(target)


def find_profile(root, displays):
    key = fingerprint(displays)
    fallback = None
    for folder in sorted((root / "profiles").iterdir()):
        if folder.name.startswith(".") or not (folder / "profile.json").is_file():
            continue
        metadata = json.loads((folder / "profile.json").read_text())
        if metadata.get("status") != "complete" or not complete_files(folder):
            continue
        if matches_profile(metadata, displays):
            return folder, metadata
        if (metadata.get("mode") == "legacy" and metadata.get("fingerprint") is None
                and arrangement(displays) == metadata.get("legacy_arrangement")):
            fallback = folder, metadata
    return fallback


def select_profile(root, operation, displays):
    migrate_legacy(root)
    match = find_profile(root, displays)
    key = fingerprint(displays)
    if operation == "Restore":
        if match is None:
            raise ValueError("No saved layout for %s. Arrange your windows, then hold Option while opening the app and choose Save window positions. Windows were left untouched." % profile_name(displays))
        folder, metadata = match
        return folder, metadata["name"], metadata["mode"], key
    if operation != "Save":
        raise ValueError("Invalid operation.")
    target_id = match[0].name if match else "setup_" + key[:24]
    stage = root / "profiles" / ".staging" / uuid.uuid4().hex
    stage.mkdir(parents=True)
    metadata = dict(match[1]) if match else {"version": 1, "name": profile_name(displays), "mode": "exact"}
    for name in DESKTOP_FILES:
        source = match[0] / name if match else root / "desktop1_positions_empty.scpt"
        shutil.copy2(source, stage / name)
    previous_keys = accepted_fingerprints(metadata)
    metadata.update(status="pending", fingerprint=key, displays=displays, target_id=target_id)
    if hardware_fingerprint(displays):
        metadata.update(hardware_fingerprint=hardware_fingerprint(displays), hardware_displays=displays)
    if previous_keys:
        metadata["fingerprint_aliases"] = sorted(previous_keys - {key})
    write_json(stage / "profile.json", metadata)
    return stage, metadata["name"], metadata["mode"], key


def verify_fingerprint(expected, displays):
    if fingerprint(displays) != expected:
        raise ValueError("Display arrangement changed during the operation. Stopped to protect saved layouts; retry with a stable display setup.")


def finish_profile(root, folder, operation, displays):
    folder = folder.resolve()
    profiles = (root / "profiles").resolve()
    if profiles not in folder.parents:
        raise ValueError("Profile folder is outside this project.")
    metadata = json.loads((folder / "profile.json").read_text())
    if not complete_files(folder):
        raise ValueError("Not all three desktop settings files are present.")
    if operation == "Restore":
        if metadata.get("fingerprint") is not None and not matches_profile(metadata, displays):
            raise ValueError("The selected profile belongs to a different display arrangement.")
        # Bind the migrated profile only after the complete restore succeeded.
        if metadata.get("mode") == "legacy" and metadata.get("fingerprint") is None:
            if arrangement(displays) != metadata["legacy_arrangement"]:
                raise ValueError("Cannot bind the original profile to a different arrangement.")
            metadata.update(fingerprint=fingerprint(displays), displays=displays)
            write_json(folder / "profile.json", metadata)
        if not metadata.get("hardware_fingerprint") and hardware_fingerprint(displays):
            metadata.update(hardware_fingerprint=hardware_fingerprint(displays), hardware_displays=displays)
            write_json(folder / "profile.json", metadata)
        return
    if operation != "Save" or folder.parent != profiles / ".staging" or metadata.get("status") != "pending":
        raise ValueError("Invalid pending save.")
    verify_fingerprint(metadata["fingerprint"], displays)
    target_id = metadata.pop("target_id")
    if Path(target_id).name != target_id or target_id.startswith("."):
        raise ValueError("Invalid profile ID.")
    target = profiles / target_id
    metadata.update(status="complete", saved_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    write_json(folder / "profile.json", metadata)
    backup = None
    if target.exists():
        backup = root / "backups" / "profile_saves" / (target_id + "-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        backup.parent.mkdir(parents=True, exist_ok=True)
        target.rename(backup)
    try:
        folder.rename(target)
    except BaseException:
        if backup:
            backup.rename(target)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "select", "check", "finish", "migrate", "register-equivalent", "bind-hardware"])
    parser.add_argument("--operation", choices=["Save", "Restore"])
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--fingerprint")
    args = parser.parse_args()
    if args.action == "migrate":
        migrate_legacy(ROOT)
        return
    displays = detect_displays()
    if args.action == "inspect":
        print(json.dumps({"name": profile_name(displays), "arrangement": arrangement(displays), "fingerprint": fingerprint(displays), "displays": displays}, indent=2))
    elif args.action == "register-equivalent":
        if not args.folder:
            parser.error("register-equivalent requires --folder")
        register_equivalent(ROOT, args.folder, displays)
    elif args.action == "bind-hardware":
        if not args.folder:
            parser.error("bind-hardware requires --folder")
        bind_hardware(ROOT, args.folder, displays)
    elif args.action == "select":
        if not args.operation:
            parser.error("select requires --operation")
        for value in select_profile(ROOT, args.operation, displays):
            print(value)
    elif args.action == "check":
        if not args.fingerprint:
            parser.error("check requires --fingerprint")
        verify_fingerprint(args.fingerprint, displays)
    elif args.action == "finish":
        if not args.folder or not args.operation or not args.fingerprint:
            parser.error("finish requires --folder, --operation, and --fingerprint")
        verify_fingerprint(args.fingerprint, displays)
        finish_profile(ROOT, args.folder, args.operation, displays)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
