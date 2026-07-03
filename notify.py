"""
通知推送模块 — 钉钉群机器人 Webhook
"""
import json
import urllib.request
import os
import sys
from datetime import datetime

# Windows 终端 UTF-8 编码修复
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def send_dingtalk(webhook_url: str, title: str, content: str) -> bool:
    """通过钉钉群机器人发送 Markdown 消息"""
    payload = json.dumps({
        "msgtype": "markdown",
        "markdown": {"title": title, "text": content}
    }, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    # 强制 IPv4，避免 IPv6 超时
    import socket
    old_getaddrinfo = socket.getaddrinfo
    def ipv4_getaddrinfo(host, port, family=0, *args, **kwargs):
        return old_getaddrinfo(host, port, socket.AF_INET, *args, **kwargs)
    socket.getaddrinfo = ipv4_getaddrinfo
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
        socket.getaddrinfo = old_getaddrinfo
        return result.get("errcode") == 0
    except Exception as e:
        print(f"  [钉钉错误] {e}")
        return False


def build_report_md(report: dict, mode: str) -> str:
    """生成钉钉 Markdown 格式报告 — 口语化风格"""
    rt = report.get("实时", {})
    ind = report.get("指标", {})
    cl = report.get("Checklist", {})
    sentiment = report.get("情绪", {})
    fund_data = ind.get("资金", {})
    chip = ind.get("筹码", {})
    boll = ind.get("布林带", {})
    macd = ind.get("MACD", {})
    trend = ind.get("趋势", {})

    mode_names = {
        "pre": "盘前瞄一眼", "midday": "午间播报",
        "close": "收盘交作业", "intraday": "盘中弹窗", "manual": "手动查岗"
    }
    mode_name = mode_names.get(mode, mode)

    # 按状态给信号分组
    passed, warning, failed = [], [], []
    for sig in cl.get("信号", []):
        s = sig["状态"]
        item = f"  {sig['名称']}：{sig['说明']}"
        if s == "✅":
            passed.append(item)
        elif s == "⚠️":
            warning.append(item)
        else:
            failed.append(item)

    # ── 拼接 ──
    lines = []

    # 头部
    lines.append(f"## {mode_name} · {report['标的']}")
    lines.append(f"> {report['时间']}")

    # 盘面快照
    if rt:
        chg = rt["涨跌幅"]
        dir_word = "📉 跌了" if chg < 0 else "📈 涨了"
        lines.append("")
        lines.append(
            f"现在 **{rt['现价']:.2f}**，{dir_word} {abs(chg):.2f}%，"
            f"换手 {rt['换手率']:.2f}%  "
        )
        # 量比
        vol_ratio = ind.get("量价", {}).get("量比", 0)
        shrink_desc = _shrink_talk(vol_ratio)
        if shrink_desc:
            lines.append(f"今天量{shrink_desc}  ")

    # 评分
    lines.append("")
    lines.append(f"### {cl.get('总分', '?')}  {cl.get('建议', '?')}")

    # 好消息
    if passed:
        lines.append("")
        lines.append("**拿到分的 👇**")
        lines.extend(passed)

    # 差口气
    if warning:
        lines.append("")
        lines.append("**差一点就触发的 👇**")
        lines.extend(warning)

    # 还不够
    if failed:
        names = [sig["名称"] for sig in cl.get("信号", []) if sig["状态"] == "❌"]
        if names:
            lines.append("")
            lines.append(f"还没到的：{' · '.join(names)}  ")

    # 底部速览
    lines.append("")
    lines.append("---")

    parts = []
    if fund_data:
        main5 = fund_data.get("近5日主力净流入", 0)
        parts.append(f"主力5日 {'流入' if main5 >= 0 else '流出'} {abs(main5):.2f} 亿")

    if chip:
        profit = chip.get("获利盘比例", 50)
        parts.append(f"获利盘 {profit}%")

    if boll:
        pct_b = boll.get("位置%B")
        if pct_b is not None:
            parts.append(f"布林位置 {pct_b}%")

    if macd:
        parts.append(f"MACD {macd.get('柱向', '?')}")

    if sentiment and "error" not in sentiment:
        bull_pct = sentiment.get("看涨比例", 50)
        if bull_pct > 50:
            parts.append(f"散户偏乐观 {bull_pct:.0f}%")
        else:
            parts.append(f"散户偏悲观 {100 - sentiment.get('看跌比例', 50):.0f}%")

    if trend:
        chg5 = trend.get("5日涨跌", 0)
        if chg5 != 0:
            parts.append(f"5日 {'涨' if chg5 >= 0 else '跌'} {abs(chg5):.1f}%")

    lines.append("  ".join(parts))

    if report.get("错误"):
        lines.append(f"\n⚠ 部分数据获取失败：{', '.join(report['错误'])}  ")

    lines.append("")
    lines.append("> 🤖 自动盯盘，不构成投资建议")

    return "\n".join(lines)


def _shrink_talk(ratio: float) -> str:
    """把量比转成口语描述"""
    if ratio <= 0:
        return ""
    if ratio < 0.3:
        return "极度萎缩，只有平时的三成都不到"
    if ratio < 0.5:
        return f"很小（量比 {ratio:.2f}），连平时一半都不到"
    if ratio < 0.7:
        return f"偏小（量比 {ratio:.2f}）"
    if ratio < 1.3:
        return ""  # 正常不说
    if ratio < 2.0:
        return f"偏大（量比 {ratio:.2f}）"
    return f"很大（量比 {ratio:.2f}），成交异常活跃"


def get_webhook_url() -> str:
    url = os.environ.get("DINGTALK_WEBHOOK", "")
    if url:
        return url
    config_file = os.path.join(os.path.dirname(__file__), ".dingtalk")
    if os.path.exists(config_file):
        with open(config_file, "r") as f:
            return f.read().strip()
    return ""


if __name__ == "__main__":
    webhook = get_webhook_url()
    if not webhook:
        print("请先获取钉钉 Webhook 地址：")
        print("  1. 钉钉建群 → 群设置 → 智能群助手 → 添加机器人 → 自定义")
        print("  2. 复制 Webhook 地址")
        import sys
        sys.exit(1)

    ok = send_dingtalk(
        webhook,
        "Stock Hunter 测试",
        "## Stock Hunter 测试\n\n通知模块配置成功！\n\n如果你看到这条消息，说明推送链路已打通。  \n\n> Stock Hunter 自动发送"
    )
    print(f"测试发送: {'已发送 ✅' if ok else '失败 ❌'}")
    if ok:
        print("请查看钉钉「股票盯盘」群")
