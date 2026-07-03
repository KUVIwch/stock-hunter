# Stock Hunter 定时盯盘 — Windows 任务计划注册
# 以管理员身份运行 PowerShell: .\setup_daemon.ps1
#
# 也可通过 Python 调用（推荐）: python hunter.py resync
$root = $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$hunter  = Join-Path $root "hunter.py"
$config  = Join-Path $root "config.json"

# 读配置（仅用于显示）
$stock_code = "601126"
$stock_name = "四方股份"
$schedule = @{pre="09:25";midday="11:30";close="15:05";intraday_am_start="09:30";intraday_am_end="11:30";intraday_pm_start="13:00";intraday_pm_end="15:00";intraday_interval=5}
if (Test-Path $config) {
    $cfg = Get-Content $config -Raw -Encoding UTF8 | ConvertFrom-Json
    $stock_code = $cfg.stock_code
    $stock_name = $cfg.stock_name
    if ($cfg.schedule) { $schedule = $cfg.schedule }
}

$interval = $schedule.intraday_interval
$am_start = $schedule.intraday_am_start
$am_end   = $schedule.intraday_am_end
$pm_start = $schedule.intraday_pm_start
$pm_end   = $schedule.intraday_pm_end

# 计算盘中扫描持续分钟数
function TimeDiffMin($s, $e) {
    $sh, $sm = $s.Split(":") | % { [int]$_ }
    $eh, $em = $e.Split(":") | % { [int]$_ }
    return ($eh * 60 + $em) - ($sh * 60 + $sm)
}
$am_dur = TimeDiffMin $am_start $am_end
$pm_dur = TimeDiffMin $pm_start $pm_end

Write-Host "Stock Hunter 定时任务注册" -ForegroundColor Cyan
Write-Host "标的: $stock_name ($stock_code)"
Write-Host "盘前: $($schedule.pre) | 午盘: $($schedule.midday) | 收盘: $($schedule.close)"
Write-Host "盘中: $am_start-$am_end, $pm_start-$pm_end  每$interval分钟`n"

# 清理旧任务（含旧版传参格式的残留）
schtasks /delete /tn "StockHunter-Pre" /f 2>$null
schtasks /delete /tn "StockHunter-Midday" /f 2>$null
schtasks /delete /tn "StockHunter-Close" /f 2>$null
schtasks /delete /tn "StockHunter-Intraday-AM" /f 2>$null
schtasks /delete /tn "StockHunter-Intraday-PM" /f 2>$null
schtasks /delete /tn "StockHunter-Daemon" /f 2>$null
Write-Host "  已清理旧任务`n"

# 只传 mode，股票从 config.json 读取
$arg_pre   = "`"$hunter`" pre"
$arg_mid   = "`"$hunter`" midday"
$arg_close = "`"$hunter`" close"
$arg_intra = "`"$hunter`" intraday"

# ── 盘前扫描 ──
schtasks /create /tn "StockHunter-Pre" /tr "$pythonw $arg_pre" /sc daily /st $($schedule.pre) /f /rl limited 2>&1 | Out-Null
Write-Host "  [+] 盘前扫描  $($schedule.pre)" -ForegroundColor Green

# ── 午盘简报 ──
schtasks /create /tn "StockHunter-Midday" /tr "$pythonw $arg_mid" /sc daily /st $($schedule.midday) /f /rl limited 2>&1 | Out-Null
Write-Host "  [+] 午盘简报  $($schedule.midday)" -ForegroundColor Green

# ── 收盘日报 ──
schtasks /create /tn "StockHunter-Close" /tr "$pythonw $arg_close" /sc daily /st $($schedule.close) /f /rl limited 2>&1 | Out-Null
Write-Host "  [+] 收盘日报  $($schedule.close)" -ForegroundColor Green

# ── 盘中上午 ──
schtasks /create /tn "StockHunter-Intraday-AM" /tr "$pythonw $arg_intra" /sc daily /st $am_start /ri $interval /du $am_dur /f /rl limited 2>&1 | Out-Null
Write-Host "  [+] 盘中预警  $am_start-$am_end 每$interval分钟" -ForegroundColor Green

# ── 盘中下午 ──
schtasks /create /tn "StockHunter-Intraday-PM" /tr "$pythonw $arg_intra" /sc daily /st $pm_start /ri $interval /du $pm_dur /f /rl limited 2>&1 | Out-Null
Write-Host "  [+] 盘中预警  $pm_start-$pm_end 每$interval分钟" -ForegroundColor Green

Write-Host ""
Write-Host "共 5 个任务已注册。周末/午休自动跳过。" -ForegroundColor Cyan
Write-Host ""
Write-Host "切换股票:  python hunter.py switch" -ForegroundColor Gray
Write-Host "修改时间:  python hunter.py config" -ForegroundColor Gray
Write-Host "手动测试:  python hunter.py manual" -ForegroundColor Gray
Write-Host "管理任务:  taskschd.msc -> 搜索 StockHunter" -ForegroundColor Gray
Write-Host ""
Read-Host "按 Enter 退出"
