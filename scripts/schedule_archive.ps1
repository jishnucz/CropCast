# Registers a Windows scheduled task that archives every new GFS / ECMWF / ICON run as issued
# (python -m research.archive_raw) at 14:30 and 02:30 local time (IST), about 9 h after the 00 and 12 UTC runs start,
# when Open-Meteo has all three complete. Each run also fetches any run of the last 3 days that is missing, so a day
# with the PC off is recovered from Open-Meteo's run archive. Then the verification database is updated with the
# latest SYNOP reports (python -m research.verify --fetch-obs). Missed runs start as soon as the machine is available.
#   Register:  powershell -ExecutionPolicy Bypass -File scripts\schedule_archive.ps1
#   Remove:    Unregister-ScheduledTask -TaskName "CropCast raw archive" -Confirm:$false
#   Run now:   Start-ScheduledTask -TaskName "CropCast raw archive"
#   Archive:   archive\raw\ (manifest.jsonl + objects\); gitignored, back it up separately
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Python venv not found at $py" }

$action   = @((New-ScheduledTaskAction -Execute $py -Argument "-m research.archive_raw" -WorkingDirectory $repo),
              (New-ScheduledTaskAction -Execute $py -Argument "-m research.verify --fetch-obs" -WorkingDirectory $repo))
$triggers = @((New-ScheduledTaskTrigger -Daily -At 2:30pm), (New-ScheduledTaskTrigger -Daily -At 2:30am))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "CropCast raw archive" -Action $action -Trigger $triggers -Settings $settings `
    -Description "Archive each new NWP run as issued (append-only, research/archive_raw.py)" -Force
Write-Output "Registered 'CropCast raw archive' (daily 14:30 and 02:30) using $py"
