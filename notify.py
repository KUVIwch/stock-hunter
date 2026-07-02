"""
通知推送模块 — 钉钉群机器人 Webhook
"""
import json
import urllib.request
import os
from datetime import datetime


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
    """生成钉钉 Markdown 格式报告"""
    rt = report.get("实时", {})
    ind = report.get("指标", {})
    cl = report.get("Checklist", {})
    sentiment = report.get("情绪", {})

    mode_names = {
        "pre": "盘前扫描", "midday": "午盘简报",
        "close": "收盘日报", "intraday": "盘中预警", "manual": "手动检查"
    }

    lines = [
        f"## {mode_names.get(mode, mode)} — {report['标的']}",
        f"###### {report['时间']}  ",
    ]

    if rt:
        direction = "跌" if rt["涨跌幅"] < 0 else "涨"
        lines.append(f"**现价: {rt['现价']:.2f}**（{direction}{rt['涨跌幅']:+.2f}%）  ")
        lines.append(f"成交: {rt['成交量手']:,}手 | 换手: {rt['换手率']:.2f}%  ")

    lines.append("")
    lines.append(f"### {cl.get('总分', '?')} → {cl.get('建议', '?')}")
    lines.append("")

    for sig in cl.get("信号", []):
        icon = {"✅": "✓", "❌": "✗", "⚠️": "△"}.get(sig["状态"], sig["状态"])
        lines.append(f"- {icon} **{sig['名称']}**: {sig['说明']}  ")

    lines.append("")
    lines.append("---")
    lines.append("")

    boll = ind.get("布林带", {})
    macd = ind.get("MACD", {})
    chip = ind.get("筹码", {})
    fund_data = ind.get("资金", {})

    lines.append(f"布林: {boll.get('位置%B', '?')}% | MACD: {macd.get('柱向', '?')}({macd.get('信号天数', '?')}天前)  ")
    lines.append(f"获利盘: {chip.get('获利盘比例', '?')}% | 偏离中枢: {chip.get('价格偏离中枢', '?')}%  ")

    if sentiment and "error" not in sentiment:
        lines.append(f"情绪: 看涨{sentiment.get('看涨比例', '?')}% vs 看跌{sentiment.get('看跌比例', '?')}%  ")

    if fund_data:
        lines.append(f"5日主力: {fund_data.get('近5日主力净流入', 0):+.2f}亿 | 5日小单: {fund_data.get('近5日小单净流入', 0):+.2f}亿  ")

    if report.get("错误"):
        lines.append(f"\n⚠ {', '.join(report['错误'])}  ")

    lines.append("")
    lines.append("> Stock Hunter 自动发送")

    return "\n".join(lines)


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
