"""Stock Hunter 调度守护 — 开机自启，自动盯盘"""
import time
import subprocess
import sys
import os
import json
from datetime import datetime, time as dtime

# Windows 终端 UTF-8 编码修复
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.join(ROOT, ".venv", "Scripts", "python.exe")

# 读取配置文件
with open(os.path.join(ROOT, "config.json"), "r", encoding="utf-8") as f:
    config = json.load(f)
STOCK_CODE = config["stock_code"]
STOCK_NAME = config.get("stock_name", "")


def run(mode: str):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [PYTHON, "hunter.py", STOCK_CODE, STOCK_NAME, mode],
        cwd=ROOT, env=env,
        capture_output=True,
        encoding="utf-8", errors="replace",
    )
    # 输出日志
    if result.stdout:
        for line in result.stdout.strip().split("\n"):
            print(f"  {line}")
    if result.returncode != 0 and result.stderr:
        print(f"  [错误] {result.stderr[:200]}")


def main():
    FIXED = [
        ("pre",     9, 25),
        ("midday", 11, 30),
        ("close",  15,  5),
    ]
    INTRADAY_INTERVAL = 300
    INTRADAY_START = dtime(9, 30)
    INTRADAY_END   = dtime(15, 0)

    triggered = set()
    last_intraday = 0

    print(f"Stock Hunter 守护已启动  {datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"监控标的: {STOCK_CODE} {STOCK_NAME}")
    print("盘前9:25 | 午盘11:30 | 收盘15:05 | 盘中每5分钟预警")
    print("按 Ctrl+C 退出\n")

    while True:
        now = datetime.now()
        today = now.strftime("%Y%m%d")

        # 新的一天
        if not hasattr(main, "_date") or getattr(main, "_date") != today:
            setattr(main, "_date", today)
            triggered.clear()
            last_intraday = 0

        # 周末跳过
        if now.weekday() >= 5:
            time.sleep(60)
            continue

        t = now.time()

        # 固定时点
        for mode, h, m in FIXED:
            key = f"{today}_{mode}"
            if key not in triggered and t.hour == h and t.minute == m and t.second < 45:
                print(f"[{now:%H:%M:%S}] {mode}")
                run(mode)
                triggered.add(key)

        # 盘中预警
        if INTRADAY_START <= t <= INTRADAY_END:
            if now.timestamp() - last_intraday >= INTRADAY_INTERVAL:
                print(f"[{now:%H:%M:%S}] 盘中扫描")
                run("intraday")
                last_intraday = now.timestamp()

        time.sleep(45)


if __name__ == "__main__":
    main()
