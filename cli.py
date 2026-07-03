"""
交互式配置模块 — 股票切换 / 时间设定 / 计划任务同步
"""
import json
import os
import sys
import subprocess
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT, "config.json")

# 默认盯盘时间
DEFAULT_SCHEDULE = {
    "pre": "09:25",
    "midday": "11:30",
    "close": "15:05",
    "intraday_am_start": "09:30",
    "intraday_am_end": "11:30",
    "intraday_pm_start": "13:00",
    "intraday_pm_end": "15:00",
    "intraday_interval": 5,
}


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("schedule", DEFAULT_SCHEDULE)
    return cfg


def save_config(cfg: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)
    print(f"  配置已保存 → {CONFIG_PATH}")


# ══════════════════════════════════════════════════════
#  switch — 切换盯盘股票
# ══════════════════════════════════════════════════════

def do_switch(code: str = None, name: str = None):
    cfg = load_config()
    old_code = cfg.get("stock_code", "")
    old_name = cfg.get("stock_name", "")

    print(f"  当前盯盘：{old_name} ({old_code})")
    print()

    if code and name:
        # 命令行直接传入
        new_code, new_name = code.strip(), name.strip()
    else:
        # 交互式输入
        new_code = input("  输入股票代码: ").strip()
        if not new_code:
            print("  未输入代码，取消切换")
            return
        new_name = input("  输入股票名称: ").strip()
        if not new_name:
            print("  未输入名称，取消切换")
            return

    # 输入的合法性检查
    if not new_code.isdigit() or len(new_code) != 6:
        print(f"  ⚠ 代码 '{new_code}' 格式不太对（A股应为6位数字），已保存但请留意")

    cfg["stock_code"] = new_code
    cfg["stock_name"] = new_name
    save_config(cfg)

    print()
    print(f"  已切换至 {new_name} ({new_code})")
    print(f"  下次盯盘自动生效，无需其他操作")


# ══════════════════════════════════════════════════════
#  config — 交互式修改配置
# ══════════════════════════════════════════════════════

def do_config():
    cfg = load_config()
    sched = cfg.get("schedule", DEFAULT_SCHEDULE)

    print(f"  股票: {cfg['stock_name']} ({cfg['stock_code']})")
    print(f"  盘前扫描: {sched['pre']}    午盘简报: {sched['midday']}")
    print(f"  盘中预警: {sched['intraday_am_start']}-{sched['intraday_am_end']}, {sched['intraday_pm_start']}-{sched['intraday_pm_end']}  间隔: {sched['intraday_interval']}分钟")
    print(f"  收盘日报: {sched['close']}")
    print()
    choice = input("  修改？ [1] 股票 [2] 时间 [3] 全部 [其他] 取消: ").strip()

    if choice == "1":
        do_switch()
    elif choice == "2":
        do_time_config(cfg)
    elif choice == "3":
        do_switch()
        print()
        do_time_config(cfg)
    else:
        print("  取消")
        return

    do_resync()


def do_time_config(cfg: dict = None):
    if cfg is None:
        cfg = load_config()
    sched = cfg.get("schedule", DEFAULT_SCHEDULE)

    print("  逐项设置盯盘时间（回车保持当前值）:")
    print()

    def ask(key: str, label: str):
        nonlocal sched
        cur = sched.get(key, DEFAULT_SCHEDULE.get(key, ""))
        val = input(f"  {label} [{cur}]: ").strip()
        if val:
            sched[key] = val

    ask("pre", "盘前扫描")
    ask("midday", "午盘简报")
    ask("close", "收盘日报")
    ask("intraday_am_start", "盘中上午开始")
    ask("intraday_am_end", "盘中上午结束 (午休前)")
    ask("intraday_pm_start", "盘中下午开始 (午休后)")
    ask("intraday_pm_end", "盘中下午结束")
    interval = input(f"  盘中扫描间隔（分钟） [{sched.get('intraday_interval', 5)}]: ").strip()
    if interval and interval.isdigit():
        sched["intraday_interval"] = int(interval)

    cfg["schedule"] = sched
    save_config(cfg)


# ══════════════════════════════════════════════════════
#  resync — 重新注册 Windows 计划任务
# ══════════════════════════════════════════════════════

def do_resync():
    cfg = load_config()
    code = cfg["stock_code"]
    name = cfg["stock_name"]
    sched = cfg.get("schedule", DEFAULT_SCHEDULE)

    pythonw = os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe")
    hunter = os.path.join(ROOT, "hunter.py")
    interval = sched.get("intraday_interval", 5)
    am_dur = _time_diff_min(sched["intraday_am_start"], sched["intraday_am_end"])
    pm_dur = _time_diff_min(sched["intraday_pm_start"], sched["intraday_pm_end"])

    cmds = [
        f'schtasks /delete /tn "StockHunter-Pre" /f 2>nul',
        f'schtasks /delete /tn "StockHunter-Midday" /f 2>nul',
        f'schtasks /delete /tn "StockHunter-Close" /f 2>nul',
        f'schtasks /delete /tn "StockHunter-Intraday-AM" /f 2>nul',
        f'schtasks /delete /tn "StockHunter-Intraday-PM" /f 2>nul',
        f'schtasks /create /tn "StockHunter-Pre" /tr "{pythonw} {hunter} pre" /sc daily /st {sched["pre"]} /f /rl limited',
        f'schtasks /create /tn "StockHunter-Midday" /tr "{pythonw} {hunter} midday" /sc daily /st {sched["midday"]} /f /rl limited',
        f'schtasks /create /tn "StockHunter-Close" /tr "{pythonw} {hunter} close" /sc daily /st {sched["close"]} /f /rl limited',
        f'schtasks /create /tn "StockHunter-Intraday-AM" /tr "{pythonw} {hunter} intraday" /sc daily /st {sched["intraday_am_start"]} /ri {interval} /du {am_dur} /f /rl limited',
        f'schtasks /create /tn "StockHunter-Intraday-PM" /tr "{pythonw} {hunter} intraday" /sc daily /st {sched["intraday_pm_start"]} /ri {interval} /du {pm_dur} /f /rl limited',
    ]

    # 拼接成一条命令用 cmd 执行
    bat = " && ".join(cmds)
    print()
    print("  正在同步 Windows 计划任务...")
    result = subprocess.run(bat, shell=True, capture_output=True, text=True, cwd=ROOT)

    if "成功" in result.stdout or "成功" in result.stderr or result.returncode == 0:
        print("  同步完成 ✅")
        print()
        print(f"  盯盘标的: {name} ({code})")
        print(f"  盘前: {sched['pre']}  |  午盘: {sched['midday']}  |  收盘: {sched['close']}")
        print(f"  盘中: {sched['intraday_am_start']}-{sched['intraday_am_end']}, {sched['intraday_pm_start']}-{sched['intraday_pm_end']}  每{interval}分钟")
    else:
        print("  ⚠ 同步可能失败，请以管理员身份运行：")
        print("    python hunter.py resync")
        if result.stdout:
            print(f"  {result.stdout[:300]}")
        if result.stderr:
            print(f"  {result.stderr[:300]}")


def _time_diff_min(start: str, end: str) -> int:
    """计算 HH:MM 之间的分钟差"""
    try:
        sh, sm = map(int, start.split(":"))
        eh, em = map(int, end.split(":"))
        return (eh * 60 + em) - (sh * 60 + sm)
    except Exception:
        return 120


# ══════════════════════════════════════════════════════
#  CLI 入口
# ══════════════════════════════════════════════════════

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""

    if cmd == "switch":
        code = sys.argv[2] if len(sys.argv) > 2 else None
        name = sys.argv[3] if len(sys.argv) > 3 else None
        do_switch(code, name)
    elif cmd == "config":
        do_config()
    elif cmd == "resync":
        do_resync()
    else:
        print("用法: python hunter.py <switch|config|resync>")
        print()
        print("  switch [代码] [名称]   切换盯盘股票")
        print("  config                 交互式修改配置")
        print("  resync                 同步 Windows 计划任务")


if __name__ == "__main__":
    main()
