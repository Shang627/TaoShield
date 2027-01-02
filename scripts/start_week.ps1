param([switch]$Resume)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root ".venv\Scripts\python.exe"
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$out = Join-Path $root 'output\v10'
$plan = Join-Path $out 'plan.json'
$copy = Join-Path $out 'runtime'
$script = Join-Path $copy "scripts\tick_week.py"
if (!(Test-Path -LiteralPath $pythonw)) { throw "Missing pythonw in .venv" }
if (!$Resume) {
    if (Test-Path -LiteralPath $plan) { throw "Already frozen. Use -Resume for a missing task." }
    New-Item -ItemType Directory -Path "$copy\scripts","$copy\taoshield\data" -Force | Out-Null
    Copy-Item -LiteralPath "$PSScriptRoot\watch72.py","$PSScriptRoot\tick_week.py" -Destination "$copy\scripts"
    Copy-Item -Path "$root\taoshield\*.py" -Destination "$copy\taoshield"
    Copy-Item -LiteralPath "$root\taoshield\data\sample.json" -Destination "$copy\taoshield\data"
    $name = "TaoShield-7d-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    $begin = [DateTimeOffset]::FromUnixTimeSeconds([DateTimeOffset]::Now.ToUnixTimeSeconds()+35)
    & $python "$PSScriptRoot\freeze_week.py" $begin.ToUnixTimeSeconds() $name
    if ($LASTEXITCODE) { throw 'Cannot freeze the study' }
}
& $python -I -B $script report
if ($LASTEXITCODE) { throw 'Cannot validate the runtime or frozen study' }
$data = Get-Content -LiteralPath $plan -Raw -Encoding UTF8 | ConvertFrom-Json
$name = $data.task
$begin = [DateTimeOffset]::FromUnixTimeSeconds($data.start)
if ($name -notmatch '^TaoShield-7d-\d{8}-\d{6}$' -or $begin.AddDays(7) -le [DateTimeOffset]::Now) { throw 'Invalid or expired plan' }
if (!(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) {
    $trigger = New-ScheduledTaskTrigger -Once -At $begin.LocalDateTime -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Minutes 10085)
    $trigger.EndBoundary = $begin.AddMinutes(10090).LocalDateTime.ToString('yyyy-MM-ddTHH:mm:ss')
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument ('-I -B "'+$script+'" tick') -WorkingDirectory $copy
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 8) -DeleteExpiredTaskAfter (New-TimeSpan -Hours 1) -StartWhenAvailable
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Trigger $trigger -Action $action -Settings $settings -Principal $principal -Description 'Seven days of public Chutes metadata. No inference. Auto expires.' | Out-Null
    if ($begin -lt [DateTimeOffset]::Now) { Start-ScheduledTask -TaskName $name }
}
Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName,NextRunTime,LastTaskResult
& $python -m taoshield week --folder $out
if ($LASTEXITCODE) { Write-Warning 'Task registered. Run python -m taoshield week from this checkout to rebuild the dashboard.' }
