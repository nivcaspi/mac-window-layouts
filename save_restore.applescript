property logPath : ""
property warningCount : 0
property failureCount : 0
property activeDesktop : 0
property windowCount : 0
property selectedProfileFolder : ""
property selectedProfileMode : ""
property selectedProfileFingerprint : ""

on run
    set logPath to POSIX path of (path to home folder) & "scripts/window_position_manager/save_restore_screens.log"
    set warningCount to 0
    set failureCount to 0
    set activeDesktop to 0
    set windowCount to 0
    try
        set command to "Restore"
        if optionIsHeld() then
            set command to chooseOperation()
            if command is "Cancel" then return
            if command is "View Log" then
                showLog()
                return
            end if
        end if
        -- Select the action before clearing the previous log so View Log preserves it.
        set logFile to open for access (POSIX file logPath) with write permission
        set eof logFile to 0
        close access logFile
        set progress total steps to 3
        set progress completed steps to 0
        set progress description to command & " window settings"
        recordLog("Starting " & command)
        selectDisplayProfile(command)
        recordLog("Checking permission to read application windows")
        try
            tell application "System Events" to tell application process "Finder" to count windows
        on error permissionMessage number permissionNumber
            if permissionNumber is -25211 then
                error "Window access is denied. In System Settings > Privacy & Security > Device Control and Data Access, remove and re-add Save Restore Screens (it may appear as applet), then enable it and reopen this app. App location: ~/scripts/window_position_manager/save_restore_screens.app" number permissionNumber
            else
                error permissionMessage number permissionNumber
            end if
        end try
        recordLog("Window access check passed")
        validateSelectedProfile(command)
        recordLog("Moving to desktop 1 before " & command)
        moveToFirstDesktop()
        repeat with i from 1 to 3
            set activeDesktop to i as integer
            recordLog("Desktop " & i & ": starting")
            checkDisplayProfile()
            saveRestore(i, command)
            set progress completed steps to i
            recordLog("Desktop " & i & ": finished")
            if i < 3 then
                recordLog("Switching to the next desktop")
                tell application "System Events" to key code 124 using {control down}
                delay 1.0
            end if
        end repeat
        recordLog("Returning to desktop 1")
        moveToFirstDesktop()
        finishDisplayProfile(command)
        recordLog(command & " complete: " & windowCount & " windows; " & warningCount & " warnings")
        set progress total steps to 0
        if failureCount > 0 then
            showFailureDialog(command & " completed with errors", (windowCount as string) & " windows processed, but " & failureCount & " window or application operations failed. Open the log for the specific errors.", -2700)
        else if command is "Save" then
            -- A disabled notification banner must not turn a successful Save into a failure.
            try
                display notification (windowCount as string) & " windows saved. " & warningCount & " warnings; see the log for details." with title "Save Restore Screens"
            end try
        end if
    on error errorMessage number errorNumber
        set progress total steps to 0
        if errorNumber is not -128 then
            recordLog("ERROR on desktop " & activeDesktop & ": " & errorMessage & " (" & errorNumber & ")")
            -- Failures always require visible acknowledgement, including automatic Restore.
            -- Native dialogs work even when notification banners or assistive access are disabled.
            showFailureDialog(command & " failed", errorMessage, errorNumber)
        end if
    end try
end run

-- The helper reads native display UUIDs, resolutions, primary display and origins.
-- Save uses a staging folder; three desktop captures commit as a single profile.
to profileTool(argumentsText)
    set helperPath to POSIX path of (path to home folder) & "scripts/window_position_manager/display_profiles.py"
    return do shell script "/usr/bin/python3 " & quoted form of helperPath & " " & argumentsText
end profileTool

to selectDisplayProfile(command)
    set profileInfo to paragraphs of profileTool("select --operation " & quoted form of command)
    if (count of profileInfo) is not 4 then error "Could not select a display profile."
    set selectedProfileFolder to item 1 of profileInfo
    set selectedProfileMode to item 3 of profileInfo
    set selectedProfileFingerprint to item 4 of profileInfo
    recordLog("Display profile: " & item 2 of profileInfo)
    recordLog("Profile folder: " & selectedProfileFolder)
end selectDisplayProfile

to checkDisplayProfile()
    profileTool("check --fingerprint " & quoted form of selectedProfileFingerprint)
end checkDisplayProfile

to finishDisplayProfile(command)
    profileTool("finish --operation " & quoted form of command & " --folder " & quoted form of selectedProfileFolder & " --fingerprint " & quoted form of selectedProfileFingerprint)
    recordLog("Display profile " & command & " finished")
end finishDisplayProfile

-- Check all three files before navigation so unknown/incomplete layouts never
-- move windows or accidentally fall back to another screen arrangement.
to validateSelectedProfile(command)
    if command is "Save" then return
    if selectedProfileMode is "legacy" then
        tell application "Finder" to set desktopBounds to bounds of window of desktop
        set desktopWidth to item 3 of desktopBounds
        set desktopHeight to item 4 of desktopBounds
    end if
    repeat with desktopNumber from 1 to 3
        set settingsPath to (POSIX file (selectedProfileFolder & "/desktop" & desktopNumber & "_positions.scpt")) as alias
        set settingsScript to load script settingsPath
        set layouts to allSettings of settingsScript
        set foundLayout to false
        repeat with layout in layouts
            if selectedProfileMode is "exact" then
                set foundLayout to (count of apps of layout) > 0
                exit repeat
            else if (w of layout is desktopWidth) and (h of layout is desktopHeight) then
                set foundLayout to (count of apps of layout) > 0
                exit repeat
            end if
        end repeat
        if not foundLayout then error "No complete saved layout for desktop " & desktopNumber & " in this display profile. Use Option-launch and Save window positions first."
    end repeat
end validateSelectedProfile

-- Hold Option until the menu appears to access deliberate Save and log actions.
to optionIsHeld()
    -- Keep the Cocoa modifier query isolated from System Events terminology.
    set modifierQuery to "ObjC.import('AppKit'); ($.NSEvent.modifierFlags & $.NSEventModifierFlagOption) !== 0;"
    return (do shell script "/usr/bin/osascript -l JavaScript -e " & quoted form of modifierQuery) is "true"
end optionIsHeld

to chooseOperation()
    set selectedAction to choose from list {"Save window positions", "View last log", "Restore windows"} with title "Save Restore Screens" with prompt "Choose an action. Normal launches restore automatically." default items {"Save window positions"}
    if selectedAction is false then return "Cancel"
    set selectedAction to item 1 of selectedAction
    if selectedAction is "Save window positions" then return "Save"
    if selectedAction is "View last log" then return "View Log"
    return "Restore"
end chooseOperation

-- With the supported three-desktop layout, two left moves reach desktop 1
-- from any starting desktop. macOS stops at the leftmost desktop.
-- Wait after each move so settings are never applied mid-transition.
to moveToFirstDesktop()
    repeat 2 times
        tell application "System Events" to key code 123 using {control down}
        delay 1.0
    end repeat
end moveToFirstDesktop

to saveRestore(desktopNumber, command)
    recordLog("Loading settings for desktop " & desktopNumber)
    -- put the following line in each space (desktop) positons file:
    -- property allSettings: {}
    set positionsFileName to selectedProfileFolder & "/desktop" & desktopNumber & "_positions.scpt"
    set thePropertyScriptPath to (POSIX file positionsFileName) as alias
    set thePropertyScript to load script file thePropertyScriptPath
    set allSettings to (allSettings of thePropertyScript)

    set currentSettings to {}

    if selectedProfileMode is "exact" then
        if (count of allSettings) is 0 then
            if command is "Restore" then error "This display profile has no saved layout."
            set currentSettings to {w:0, h:0, apps:{}}
            set allSettings to {currentSettings}
        else
            set currentSettings to item 1 of allSettings
        end if
    else
        tell application "Finder"
            set desktopBounds to bounds of window of desktop
            set desktopWidth to item 3 of desktopBounds
            set desktopHeight to item 4 of desktopBounds
            set desktopResolution to desktopWidth & "x" & desktopHeight
        
            repeat with i from 1 to (count of allSettings)
                if (w of item i of allSettings is desktopWidth) and (h of item i of allSettings is desktopHeight) then
                    my recordLog("Found saved layout for " & desktopResolution)
                    set currentSettings to item i of allSettings
                end if
            end repeat
            if (count of currentSettings) is 0 then
                if command is "Restore" then error "No saved window settings for this profile and resolution."
                my recordLog("Creating a layout for " & desktopResolution)
                set currentSettings to {w:desktopWidth, h:desktopHeight, apps:{}}
                set end of allSettings to currentSettings
            end if
       end tell

    end if

    if (command is "Save") then
        set allSettings of thePropertyScript to allSettings
        saveSettings(currentSettings, thePropertyScript, thePropertyScriptPath)
    end if
    
    if (command is "Restore") then
        restoreSettings(currentSettings)
    end if

end saveRestore

-- Each app now stores all of its windows; old single-window records still restore.
to saveSettings(currentSettings, thePropertyScript, thePropertyScriptPath)
    set savedApps to {}
    tell application "System Events"
        my recordLog("Reading application windows")
        repeat with p in every process
            try
                if background only of p is false then
                    set appName to name of p as string
                    my recordLog("Reading " & appName)
                    set savedWindows to {}
                    tell p
                        set appWindows to every window
                        repeat with windowIndex from 1 to count of appWindows
                            try
                                set appWindow to item windowIndex of appWindows
                                set appSize to size of appWindow
                                set appPosition to position of appWindow
                                set windowTitle to ""
                                try
                                    set windowTitle to name of appWindow as string
                                end try
                                set end of savedWindows to {position:appPosition, size:appSize, savedTitle:windowTitle, savedIndex:windowIndex}
                            on error errorMessage number errorNumber
                                my recordFailure("Could not save " & appName & " window " & windowIndex & ": " & errorMessage & " (" & errorNumber & ")")
                            end try
                        end repeat
                    end tell
                    if (count of savedWindows) > 0 then
                        set end of savedApps to {name:appName, savedWindows:savedWindows}
                    end if
                end if
            on error errorMessage number errorNumber
                my recordFailure("Could not inspect an app: " & errorMessage & " (" & errorNumber & ")")
            end try
        end repeat
    end tell
    -- Replace the layout only after collecting its windows.
    if (count of savedApps) is 0 then error "No application windows were captured. Existing settings were kept."
    set apps of currentSettings to savedApps
    recordLog("Writing " & (POSIX path of thePropertyScriptPath))
    persistSettings(thePropertyScript, thePropertyScriptPath)
    repeat with savedApp in savedApps
        set windowCount to windowCount + (count of savedWindows of savedApp)
    end repeat
    recordLog("Settings written and verified")
end saveSettings

to restoreSettings(currentSettings)
    if (count of apps of currentSettings) is 0 then
        recordWarning("No window settings were found")
        return
    end if
    recordLog("Restoring application windows")
    -- Fetch process names in one operation. Resolving a missing process by name
    -- (even with 'exists') can stall System Events for several seconds.
    set discoveryStartedAt to current date
    tell application "System Events" to set runningAppNames to name of every application process
    recordLog("Read running app names in " & ((current date) - discoveryStartedAt) & " seconds")
    restoreSettingsForRunningApps(currentSettings, runningAppNames)
end restoreSettings

-- Separate local membership checks from process discovery for verification.
to restoreSettingsForRunningApps(currentSettings, runningAppNames)
    repeat with appSettings in apps of currentSettings
        set appName to name of appSettings as string
        set appStartedAt to current date
        recordLog("Checking " & appName)
        try
            -- Membership is checked locally; absent apps never reach System Events.
            set appIsRunning to runningAppNames contains appName
            if appIsRunning then
                try
                    set savedWindows to savedWindows of appSettings
                on error
                    -- Compatibility with layouts saved by the original script.
                    set savedWindows to {{position:position of appSettings, size:size of appSettings, savedTitle:"", savedIndex:1}}
                end try
                set savedTitles to {}
                set savedIndexes to {}
                repeat with savedWindow in savedWindows
                    set end of savedTitles to savedTitle of savedWindow
                    set end of savedIndexes to savedIndex of savedWindow
                end repeat
                tell application "System Events"
                    tell application process appName
                        -- Capture window references before moving anything: window order can change.
                        set appWindows to every window
                        set currentTitles to {}
                        repeat with appWindow in appWindows
                            set windowTitle to ""
                            try
                                set windowTitle to name of appWindow as string
                            end try
                            set end of currentTitles to windowTitle
                        end repeat
                    end tell
                end tell
                set matchedIndexes to matchWindows(savedTitles, savedIndexes, currentTitles)
                repeat with i from 1 to count of savedWindows
                    set matchedIndex to item i of matchedIndexes
                    if matchedIndex > 0 then
                        set savedWindow to item i of savedWindows
                        set appWindow to item matchedIndex of appWindows
                        try
                            tell application "System Events"
                                set position of appWindow to position of savedWindow
                                set size of appWindow to size of savedWindow
                                set my windowCount to my windowCount + 1
                            end tell
                        on error errorMessage number errorNumber
                            my recordFailure("Could not restore " & appName & " window " & i & ": " & errorMessage & " (" & errorNumber & ")")
                        end try
                    else
                        my recordWarning("No matching window for " & appName & " window " & i)
                    end if
                end repeat
            else
                recordLog("Skipping " & appName & ": application is not running")
            end if
        on error errorMessage number errorNumber
            my recordFailure("Could not restore " & appName & ": " & errorMessage & " (" & errorNumber & ")")
        end try
        recordLog("Finished " & appName & " in " & ((current date) - appStartedAt) & " seconds")
    end repeat
end restoreSettingsForRunningApps

-- Reserve title matches first so index fallbacks cannot steal another window's match.
-- Blank or changed titles fall back to the saved order; each window is used once.
to matchWindows(savedTitles, savedIndexes, currentTitles)
    set matchedIndexes to {}
    set usedIndexes to {}
    repeat with i from 1 to count of savedTitles
        set end of matchedIndexes to 0
    end repeat
    considering case
        repeat with i from 1 to count of savedTitles
            set windowTitle to item i of savedTitles
            if windowTitle is not "" then
                repeat with j from 1 to count of currentTitles
                    if (item j of currentTitles is windowTitle) and (usedIndexes does not contain j) then
                        set item i of matchedIndexes to j
                        set end of usedIndexes to j
                        exit repeat
                    end if
                end repeat
            end if
        end repeat
    end considering
    repeat with i from 1 to count of savedTitles
        if item i of matchedIndexes is 0 then
            set fallbackIndex to item i of savedIndexes
            if (fallbackIndex > 0) and (fallbackIndex <= count of currentTitles) and (usedIndexes does not contain fallbackIndex) then
                set item i of matchedIndexes to fallbackIndex
                set end of usedIndexes to fallbackIndex
            end if
        end if
    end repeat
    return matchedIndexes
end matchWindows

-- An explicit overwrite avoids the Save As / Replace dialog.
-- Reloading verifies that the serialized layout contains the intended properties.
to persistSettings(settingsScript, settingsPath)
    store script settingsScript in settingsPath replacing yes
    set verifiedScript to load script settingsPath
    if (allSettings of verifiedScript) is not (allSettings of settingsScript) then error "Saved settings did not match the captured layout."
end persistSettings

to recordLog(messageText)
    set progress additional description to messageText
    log messageText
    if logPath is "" then return
    set logFile to missing value
    try
        set logFile to open for access (POSIX file logPath) with write permission
        write ((current date as string) & " | " & messageText & linefeed) to logFile starting at eof as «class utf8»
        close access logFile
    on error
        if logFile is not missing value then
            try
                close access logFile
            end try
        end if
    end try
end recordLog

to recordWarning(messageText)
    set warningCount to warningCount + 1
    recordLog("WARNING: " & messageText)
end recordWarning

-- Unlike an absent/closed window warning, a failed operation is surfaced at the end.
to recordFailure(messageText)
    set failureCount to failureCount + 1
    set warningCount to warningCount + 1
    recordLog("ERROR: " & messageText)
end recordFailure

to showFailureDialog(failureTitle, errorMessage, errorNumber)
    if errorMessage contains "No saved layout for " then
        set failureTitle to "No saved display setup"
    end if
    if activeDesktop is 0 then
        set failureContext to "Stopped before processing any desktops."
    else
        set failureContext to "Desktop " & activeDesktop & "."
    end if
    set details to failureContext & return & return & errorMessage & return & return & "Error " & errorNumber & ". Log: " & logPath
    activate
    display dialog details with title ("Save Restore Screens - " & failureTitle) buttons {"View Log", "Close"} default button "Close" with icon stop
    if button returned of result is "View Log" then
        try
            showLog()
        on error logError
            display dialog "The log could not be opened: " & logError & return & "Log file: " & logPath with title "Save Restore Screens" buttons {"Close"} default button "Close" with icon stop
        end try
    end if
end showFailureDialog

to showLog()
    do shell script "/usr/bin/open -a TextEdit " & quoted form of logPath
end showLog
