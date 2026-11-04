# Registers a Windows scheduled task that runs `python -m research.update` every day at 07:00.
# Missed runs (laptop asleep/off) start as soon as the machine is available again.
#   Register:  powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_update.ps1
#   Remove:    Unregister-ScheduledTask -TaskName "CropCast daily update" -Confirm:$false
#   Run now:   Start-ScheduledTask -TaskName "CropCast daily update"
#   Log:       research\results\update_log.txt
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Python venv not found at $py" }

$action   = New-ScheduledTaskAction -Execute $py -Argument "-m research.update" -WorkingDirectory $repo
$trigger  = New-ScheduledTaskTrigger -Daily -At 7:00am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit (New-TimeSpan -Hours 8) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "CropCast daily update" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Fetch new NWP/ERA5/NASA POWER/IMD data, rebuild pairs, refit weekly, re-evaluate monthly" -Force
Write-Output "Registered 'CropCast daily update' (daily 07:00) using $py"
