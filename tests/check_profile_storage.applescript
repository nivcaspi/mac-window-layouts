-- Uses temporary profiles only; never reads or moves live application windows.
on run argv
    set targetScript to load script (POSIX file (item 1 of argv))
    set testFolder to item 2 of argv
    script fixture
        property allSettings : {}
    end script
    set sampleLayout to {w:0, h:0, apps:{{name:"Example", savedWindows:{{position:{10, 20}, size:{800, 600}, savedTitle:"First", savedIndex:1}, {position:{30, 40}, size:{900, 700}, savedTitle:"Second", savedIndex:2}}}}}
    set allSettings of fixture to {sampleLayout}
    repeat with i from 1 to 3
        set settingsPath to POSIX file (testFolder & "/desktop" & i & "_positions.scpt")
        targetScript's persistSettings(fixture, settingsPath)
    end repeat
    set selectedProfileFolder of targetScript to testFolder
    set selectedProfileMode of targetScript to "exact"
    targetScript's validateSelectedProfile("Restore")
    -- Make the third desktop empty: validation must reject the entire profile.
    set allSettings of fixture to {}
    targetScript's persistSettings(fixture, POSIX file (testFolder & "/desktop3_positions.scpt"))
    set rejected to false
    try
        targetScript's validateSelectedProfile("Restore")
    on error
        set rejected to true
    end try
    if not rejected then error "An incomplete profile was accepted"
    return "Profile files persisted, reloaded, and validated; incomplete desktop 3 rejected."
end run
