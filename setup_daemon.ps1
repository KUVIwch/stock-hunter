# 创建守护进程开机启动任务
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$daemon = Join-Path $root "daemon.py"

# 清理旧任务
Get-ScheduledTask -TaskName "StockHunter*" -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false

# 创建新任务：用户登录时启动守护进程
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$daemon`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "StockHunter-Daemon" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "守护进程任务已创建 — 下次登录自动启动" -ForegroundColor Green

# 立刻启动守护进程
Write-Host "正在启动守护进程..."
Start-Process -FilePath $pythonw -ArgumentList "`"$daemon`"" -WindowStyle Hidden
Write-Host "守护进程已在后台运行" -ForegroundColor Green
Write-Host ""
Write-Host "查看状态: 任务管理器 → 后台进程 → pythonw.exe"
Read-Host "按 Enter 退出"
