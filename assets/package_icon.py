#!/usr/bin/python3
"""Package the rendered PNG as a macOS icon. Run after render_icon.swift."""
from pathlib import Path
import subprocess
import tempfile

assets = Path(__file__).resolve().parent
source = assets / "window-position-manager.png"
output = assets / "WindowPositionManager.icns"
with tempfile.TemporaryDirectory(prefix="window-position-icon-") as temporary:
    iconset = Path(temporary) / "WindowPositionManager.iconset"
    iconset.mkdir()
    for points in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            pixels = points * scale
            suffix = "@2x" if scale == 2 else ""
            target = iconset / ("icon_%dx%d%s.png" % (points, points, suffix))
            subprocess.run(["/usr/bin/sips", "-z", str(pixels), str(pixels),
                            str(source), "--out", str(target)], check=True,
                           stdout=subprocess.DEVNULL)
    subprocess.run(["/usr/bin/iconutil", "-c", "icns", str(iconset),
                    "-o", str(output)], check=True)
print(output)
