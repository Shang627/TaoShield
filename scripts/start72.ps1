$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root ".venv\Scripts\python.exe"
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$plan = Join-Path $root "output\watch72\plan.json"
if (Test-Path -LiteralPath $plan) { throw "Plan already exists. Run watch72.py report to inspect progress." }
$name = "TaoShield-72h-" + (Get-Date -Format "yyyyMMdd-HHmmss")
# Preserve a runnable collector if the working branch changes during the campaign.
$copy = Join-Path $root "output\watch72-runtime"
New-Item -ItemType Directory -Path "$copy\scripts","$copy\taoshield\data" -Force | Out-Null
Copy-Item -LiteralPath "$PSScriptRoot\watch72.py" -Destination "$copy\scripts\watch72.py"
Copy-Item -Path "$root\taoshield\*.py" -Destination "$copy\taoshield"
Copy-Item -LiteralPath "$root\taoshield\data\sample.json" -Destination "$copy\taoshield\data"
$script = Join-Path $copy "scripts\watch72.py"
$begin = [DateTimeOffset]::FromUnixTimeSeconds([DateTimeOffset]::Now.ToUnixTimeSeconds()+25)
$trigger = New-ScheduledTaskTrigger -Once -At $begin.LocalDateTime -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Minutes 4325)
$trigger.EndBoundary = $begin.AddMinutes(4330).LocalDateTime.ToString('yyyy-MM-ddTHH:mm:ss')
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('"'+$script+'" tick') -WorkingDirectory $copy
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 8) -DeleteExpiredTaskAfter (New-TimeSpan -Hours 1) -StartWhenAvailable
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Trigger $trigger -Action $action -Settings $settings -Principal $principal -Description '72h public Chutes metadata only. No inference. Auto expires.' | Out-Null
& $python $script init $begin.ToUnixTimeSeconds()
if ($LASTEXITCODE) {throw 'Cannot initialize the monitoring window.'}
Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName,NextRunTime,LastTaskResult
