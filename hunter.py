"""
Stock Hunter — 盯盘脚本，供 Windows 任务计划/手动调用
"""
import subprocess
import json
import sys
import os
from datetime import datetime, time as dtime

# Windows 终端 UTF-8 编码修复
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.abspath(__file__))

# 读取配置文件
_config_path = os.path.join(ROOT, "config.json")
if os.path.exists(_config_path):
    with open(_config_path, "r", encoding="utf-8") as f:
        _config = json.load(f)
    DEFAULT_CODE = _config.get("stock_code", "601126")
    DEFAULT_NAME = _config.get("stock_name", "")
else:
    DEFAULT_CODE = "601126"
    DEFAULT_NAME = ""


def run_analysis(code: str, name: str) -> dict:
    """运行 data_fetcher.py 获取 JSON 报告"""
    script = os.path.join(ROOT, "data_fetcher.py")
    # 用 venv Python，设置 UTF-8 编码避免 Windows GBK 问题
    python_exe = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.exists(python_exe):
        python_exe = "python"  # fallback
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = f'"{python_exe}" "{script}" {code} "{name}" --json'
    result = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, cwd=ROOT,
        encoding="utf-8", errors="replace", env=env,
    )
    if result.returncode != 0:
        return {"error": f"脚本执行失败 (rc={result.returncode}): {result.stderr[:500]}"}
    if not result.stdout.strip():
        return {"error": "脚本无输出"}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        return {"error": f"JSON 解析失败: {e}"}


def get_score(report: dict) -> int:
    """从报告中提取分数（优先加权总分）"""
    cl = report.get("Checklist", {})
    # 优先读加权总分
    weighted = cl.get("加权总分")
    if weighted is not None:
        return int(weighted)
    # 兼容旧格式
    score_str = cl.get("总分", "0/8")
    try:
        return int(score_str.split("/")[0])
    except (ValueError, IndexError):
        return 0


def should_notify(mode: str, score: int) -> bool:
    """判断是否需要推送"""
    thresholds = {
        "pre": 0,       # 盘前：总是推送
        "midday": 0,    # 午盘：总是推送
        "close": 0,     # 收盘：总是推送
        "intraday": 5,  # 盘中：≥5分才推送（避免骚扰）
        "manual": 0,    # 手动：总是推送
    }
    return score >= thresholds.get(mode, 5)


def main():
    # ── 命令分发 ──
    CLI_COMMANDS = ("switch", "config", "resync")
    MODES = ("pre", "midday", "close", "intraday", "manual")

    if len(sys.argv) > 1 and sys.argv[1] in CLI_COMMANDS:
        from cli import main as cli_main
        cli_main()
        return

    # ── 参数解析 ──
    if len(sys.argv) == 2 and sys.argv[1] in MODES:
        # 计划任务风格: python hunter.py pre
        mode = sys.argv[1]
        code = DEFAULT_CODE
        name = DEFAULT_NAME
    elif len(sys.argv) > 1:
        # 手动风格: python hunter.py 601126 "四方股份" [mode]
        code = sys.argv[1]
        name = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_NAME
        mode = sys.argv[3] if len(sys.argv) > 3 else "manual"
    else:
        # 无参数，全部从 config 取
        code = DEFAULT_CODE
        name = DEFAULT_NAME
        mode = "manual"

    # 周末跳过
    now = datetime.now()
    if now.weekday() >= 5:
        return

    # 午休跳过 (11:30-13:00 休市)
    t = now.time()
    if mode == "intraday" and dtime(11, 30) < t < dtime(13, 0):
        return

    mode_names = {
        "pre": "盘前扫描", "midday": "午盘简报",
        "close": "收盘日报", "intraday": "盘中预警", "manual": "手动检查"
    }
    mode_name = mode_names.get(mode, mode)

    print(f"[{now:%H:%M:%S}] {mode_name} — {name}({code})")

    # 第一步：跑分析
    report = run_analysis(code, name)
    if "error" in report:
        print(f"  ❌ {report['error']}")
        return

    score = get_score(report)
    suggestion = report.get("Checklist", {}).get("建议", "")

    print(f"  打分: {report['Checklist']['总分']}  →  {suggestion}")

    # 第二步：判断是否推送
    if not should_notify(mode, score):
        print(f"  跳过推送（{mode} 模式阈值未达，当前 {score}/8）")
        return

    # 第三步：发送通知
    from notify import get_webhook_url, send_dingtalk, build_report_md

    webhook = get_webhook_url()
    if not webhook:
        print("  ⚠️ 未配置钉钉 Webhook，跳过推送")
        print("  获取方式: 钉钉建群 → 群设置 → 智能群助手 → 添加机器人 → 自定义")
        print(f"  然后创建 {os.path.join(ROOT, '.dingtalk')} 文件，把 Webhook 地址贴进去")
        return

    title = f"{mode_name} — {name} {report['Checklist']['总分']}"
    content = build_report_md(report, mode)
    ok = send_dingtalk(webhook, title, content)
    print(f"  推送: {'已发送 ✅' if ok else '失败 ❌'}")


if __name__ == "__main__":
    main()

