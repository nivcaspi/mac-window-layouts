# Window Position Manager

<img src="assets/window-position-manager.png" width="128" alt="Window Position Manager icon">

Save and restore macOS application window positions across three desktops, with separate layouts for different monitor arrangements.

Restore runs without asking questions. Hold Option while opening the app to save a layout or view the last log. Missing profiles, permission problems, and failed window operations produce visible error dialogs.

**Status: experimental personal utility.** Tested on Apple Silicon with macOS 27.2. Other macOS versions and hardware have not been verified. The current version assumes exactly three desktops and a fixed installation folder.

## Features

- Save multiple windows from each application, including their titles, positions, and sizes.
- Match windows by title first and saved order second; never reuse the same window for two saved entries.
- Automatically choose a profile using display hardware details, arrangement, resolution, rotation, and the main-display role.
- Survive changing macOS display UUIDs after reconnecting known monitors.
- Start from any of the three desktops and finish on desktop 1.
- Skip closed apps without slow per-app existence queries.
- Stage all three desktop captures before committing a saved profile, with backups of previous saves.
- Keep timestamped logs and show failures even when macOS notification banners are disabled.

## Requirements

- macOS, with three desktops and functioning **Control–Left Arrow / Control–Right Arrow** desktop shortcuts.
- Python 3.9 or later at `/usr/bin/python3`. No third-party Python packages are needed. Check this path before installation; the app currently invokes it explicitly.
- Apple's command line tools for building from source (`osacompile` and `codesign`). If needed, install the tools with `xcode-select --install`.
- Permission for the app to control windows, and Automation access to **Finder** and **System Events**.

This app does not need a server, an API key, administrator privileges, or network access for normal operation.

## Install from source

The repository contains source and icon assets. Generated `.app` bundles and personal profiles are excluded from Git.

### 1. Put the project in its expected folder

Clone or copy the repository to:

```text
~/scripts/window_position_manager
```

For example, after replacing the GitHub username and repository name as appropriate:

```sh
mkdir -p "$HOME/scripts"
git clone https://github.com/YOUR-USERNAME/mac-window-layouts.git "$HOME/scripts/window_position_manager"
cd "$HOME/scripts/window_position_manager"
```

The folder name is significant: the AppleScript currently locates its helper and log through this path. Renaming the GitHub repository does not require renaming this local folder.

### 2. Build the app

Run these commands from the project folder. Quit an existing copy of the app before rebuilding it.

```sh
osacompile -o save_restore_screens.app save_restore.applescript
cp assets/Info.plist save_restore_screens.app/Contents/Info.plist
cp assets/WindowPositionManager.icns save_restore_screens.app/Contents/Resources/WindowPositionManager.icns
codesign --force --sign - --identifier local.window-position-manager save_restore_screens.app
codesign --verify --strict save_restore_screens.app
```

This creates a locally signed app. It is not a notarized downloadable release. The public build template uses `local.window-position-manager` as its bundle identifier.

### 3. Grant macOS permissions

Add `save_restore_screens.app` to the setting that allows apps to control your Mac. Depending on macOS version, this appears under **Privacy & Security → Accessibility** or **Device Control and Data Access**. The entry may be displayed as **applet**.

When requested, allow the app to automate **Finder** and **System Events**. Those permissions can also be checked under **Privacy & Security → Automation**.

Rebuilding, moving, or re-signing the app can require renewing permissions. If an enabled entry still fails, quit the app, remove its old entry, add the current app again, enable it, and relaunch.

### 4. Save the first layout

1. Configure your displays and arrange your open application windows across all three desktops.
2. Hold **Option** while opening `save_restore_screens.app` in Finder. Keep Option held until the menu appears.
3. Choose **Save window positions**.
4. Wait for the app to capture all three desktops and return to desktop 1.

A clean checkout has no saved profiles. Save each arrangement once before restoring it. An unknown arrangement produces an error instead of applying another profile's positions.

## Everyday use

| Action | How |
| --- | --- |
| Restore the current arrangement | Open the app normally, or use your assigned service shortcut |
| Save or update a layout | Hold Option while opening the app in Finder; choose **Save window positions** |
| Read the last run's log | Hold Option while opening the app; choose **View last log** |
| Read details after a failure | Choose **View Log** in the error dialog |

Successful Restore has no start prompt or final confirmation. Genuine window-operation errors produce a summary dialog. Closed apps and windows that are no longer available are recorded as skips or warnings.

Viewing the log or canceling the action menu preserves the previous log. Save and Restore replace it with the current run's log.

### Optional keyboard shortcut

Create a macOS Automator **Quick Action** that receives **no input** in **any application**, then add a **Run AppleScript** action containing:

```applescript
on run {input, parameters}
    set appPath to POSIX path of (path to home folder) & "scripts/window_position_manager/save_restore_screens.app"
    do shell script "/usr/bin/open " & quoted form of appPath
    return input
end run
```

Save it with a recognizable name, then assign a shortcut in **System Settings → Keyboard → Keyboard Shortcuts → Services**. **Command–Control–S** is one possible choice; check for conflicts with your applications.

Adding Option to a registered shortcut makes it a different, unassigned shortcut. Use Finder for the Option-launch menu.

## Display profiles

Each saved setup has its own directory:

```text
profiles/<profile-id>/
  profile.json
  desktop1_positions.scpt
  desktop2_positions.scpt
  desktop3_positions.scpt
```

The matcher considers monitor vendor, model, and serial number where available, together with screen coordinates, sizes, rotation, mirroring, built-in status, and main-display role. It also retains compatibility with older UUID-based profiles.

Some monitors report no serial number. Identical models with no serial number are treated as interchangeable in identical layout roles; the app cannot reliably distinguish those physical units. A different monitor model, resolution, main display, or arrangement normally needs its own saved profile.

Changing displays during a run stops the operation. An interrupted Save does not activate its partially captured profile. Earlier desktop operations may already have run before a mid-run display change is detected.

## Limitations

- Exactly **three desktops** are assumed. Full-screen application Spaces interleaved with those desktops are not supported by the current navigation logic.
- The app navigates using desktop-switching shortcuts. It does not create desktops or manage Mission Control ordering.
- Applications and their windows must already be open on the intended desktops. Restore does not reopen documents, launch closed apps, or explicitly move windows between Spaces.
- Window-title changes, duplicate titles, and reordered windows can make matching ambiguous. Saved order is the fallback.
- Some applications, dialogs, minimized windows, or full-screen windows may reject positioning or resizing through Accessibility.
- Display switching still includes fixed one-second transition waits.
- The installation directory and Python path are currently fixed.
- Broader macOS, Intel, multi-monitor Spaces, and application compatibility need more testing.

## Privacy and publication

Runtime settings stay in local files. The source does not contain an upload or telemetry feature.

Profiles and logs can contain application names, document/window titles, paths visible in titles, and monitor identifiers. They are excluded from Git, along with backups, archives, generated app bundles, caches, and local working notes. **Do not attach real profiles or unredacted logs to public issues.**

`.gitignore` does not remove data that was already committed. Before publishing, inspect the files selected for the first commit and any existing Git history. GitHub provides guidance on [removing sensitive data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

This app uses powerful macOS window-control permissions. Build it from source you trust and review changes before granting access.

## Development and checks

Run the profile tests without accessing or moving live windows:

```sh
/usr/bin/python3 -B -m unittest discover -s tests -v
```

To check AppleScript layout persistence using temporary sample files:

```sh
osacompile -o /tmp/window-position-storage-check.scpt save_restore.applescript
TEST_DIR=$(mktemp -d)
osascript tests/check_profile_storage.applescript /tmp/window-position-storage-check.scpt "$TEST_DIR"
```

The storage check writes only to the supplied temporary directory. It does not restore live windows.

For a manual regression check, save a test layout, move a few windows, and Restore from desktop 2 or 3. Then disconnect and reconnect the same displays, try another saved arrangement, and confirm that an unsaved arrangement produces a visible error without moving windows. Use **Restore only** when checking that an existing saved layout remains correct.

### Icon assets

The app icon is drawn locally from the native vector source in `assets/render_icon.swift`. Rebuilding it is optional; the rendered PNG and `.icns` file are included.

```sh
swift assets/render_icon.swift assets/window-position-manager.png
/usr/bin/python3 assets/package_icon.py
```

The `.icns` is copied into the app's `Contents/Resources` directory and selected by `CFBundleIconFile` in `assets/Info.plist`. Rebuild/re-sign the app after changing bundled assets.

## License

A project license has not been selected yet. Add a `LICENSE` file before describing this project as open source or inviting reuse. A public GitHub repository alone does not grant general permission to reuse, modify, and redistribute the code; see [GitHub's licensing guide](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).
