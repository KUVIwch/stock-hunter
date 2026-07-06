"""
runtime.py — Stock Hunter 运行时内核

检测规则列表：
  ✓ 001 尾盘偷袭 — 收盘后自动检测
"""
import asyncio, json, os, sys
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from state import RuntimeState, TradingSession
from event_bus import EventBus, EVENT_SCORE_CHANGE, EVENT_SCHEDULED, EVENT_HEALTH_ALERT
from data_manager import DataManager
from strategy_engine import StrategyEngine
from health_monitor import HealthMonitor
from detector import run_detection


def make_notify_handler(state: RuntimeState):
    """创建事件→推送处理器"""

    def on_score_change(old: float, new: float, checklist: dict, **kw):
        if abs(new - old) < 1.0:
            return
        old_pct = old / 9.0 * 100
        new_pct = new / 9.0 * 100
        title = ""
        if old_pct < 40 and new_pct >= 40:
            title = "评分突破观察线"
        elif old_pct < 60 and new_pct >= 60:
            title = "评分突破关注线"
        if title:
            _do_push(state, title, checklist)

    def on_scheduled(mode: str, **kw):
        from notify import get_webhook_url, send_dingtalk, build_report_md
        mode_names = {"pre": "盘前扫描", "midday": "午盘简报", "close": "收盘日报"}
        mode_name = mode_names.get(mode, mode)
        report = {
            "标的": "%s(%s)" % (state.stock_name, state.stock_code),
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "实时": {"现价": state.price.price, "涨跌幅": state.price.change_pct, "成交量手": state.price.volume, "换手率": state.price.turnover} if state.price.price > 0 else {},
            "指标": state.indicators.indicators,
            "Checklist": state.indicators.checklist,
            "情绪": state.sentiment.data,
            "数据时效": state.get_data_freshness(),
        }
        webhook = _get_webhook()
        if webhook:
            content = build_report_md(report, mode)
            ok = send_dingtalk(webhook, "%s — %s" % (mode_name, report["标的"]), content)
            print("[Notify] %s: %s" % (mode_name, "OK" if ok else "FAIL"))

    def on_health_alert(source: str, severity: str, message: str, **kw):
        if severity == "warning":
            _do_push_raw(state, "数据源告警: %s" % source, message)

    def on_alert(source: str, message: str, **kw):
        """检测规则触发的告警"""
        _do_push_raw(state, "检测告警: %s" % source, message)

    return on_score_change, on_scheduled, on_health_alert, on_alert


def _do_push(state: RuntimeState, title: str, checklist: dict):
    from notify import get_webhook_url, send_dingtalk
    webhook = _get_webhook()
    if not webhook:
        return
    detail = "## %s\n\n%s (%s)\n\n" % (title, state.score_str, checklist.get("建议", ""))
    for sig in checklist.get("信号", []):
        detail += "- %s %s\n" % (sig.get("状态", ""), sig.get("名称", ""))
    send_dingtalk(webhook, title, detail)


def _do_push_raw(state: RuntimeState, title: str, message: str):
    from notify import get_webhook_url, send_dingtalk
    webhook = _get_webhook()
    if webhook:
        send_dingtalk(webhook, title, "## %s\n\n%s" % (title, message))


def _get_webhook() -> str:
    from notify import get_webhook_url
    return get_webhook_url()


async def main_loop(state: RuntimeState):
    bus = EventBus()
    dm = DataManager(state, bus)
    se = StrategyEngine(state, bus)
    hm = HealthMonitor(state, bus)

    on_score, on_sched, on_health, on_alert = make_notify_handler(state)
    bus.on(EVENT_SCORE_CHANGE, on_score)
    bus.on(EVENT_SCHEDULED, on_sched)
    bus.on(EVENT_HEALTH_ALERT, on_health)
    bus.on("alert", on_alert)

    print("[Runtime] 启动: %s(%s)" % (state.stock_name, state.stock_code))
    print("[Runtime] 当前时段: %s" % state.trading_session)
    print("[Runtime] 钉钉: %s" % ("已配置" if _get_webhook() else "未配置"))

    try:
        dm.update_kline()
        dm.update_fund_flow()
        dm.update_sentiment()
        dm.full_analysis()
        print("[Runtime] 初始化完成, 得分: %s" % state.score_str)
    except Exception as e:
        print("[Runtime] 初始化出错: %s" % e)

    schedule_times = {"09:25:00": "pre", "11:30:00": "midday", "15:05:00": "close"}
    _last_scheduled = {}
    _detection_ran_today = False  # 每天只跑一次检测
    tick = 0

    while state.running:
        try:
            tick += 1
            dm.update_all_by_frequency()
            se.check()
            if tick % 15 == 0:
                hm.check()

            now_str = datetime.now().strftime("%H:%M:%S")
            today = datetime.now().strftime("%Y%m%d")

            # 定时任务
            for sched_time, mode in schedule_times.items():
                if now_str == sched_time:
                    if _last_scheduled.get(mode) != today:
                        _last_scheduled[mode] = today
                        print("[Scheduler] %s" % mode)
                        se.on_scheduled(mode)

            # 收盘后运行检测规则（15:05 后，每天一次）
            if now_str >= "15:05:00" and not _detection_ran_today:
                _detection_ran_today = True
                print("[Detector] 运行检测规则...")
                run_detection(state, bus)

            if tick % 150 == 0:
                print("[Heartbeat] %s | score=%s | session=%s" % (datetime.now().strftime("%H:%M:%S"), state.score_str, state.trading_session))
        except Exception as e:
            print("[Runtime] 循环出错: %s" % e)

        await asyncio.sleep(2)


def run(stock_code: str = "601126", stock_name: str = ""):
    print("[Runtime] 正在启动 Stock Hunter...")
    state = RuntimeState(stock_code, stock_name)
    asyncio.run(main_loop(state))
