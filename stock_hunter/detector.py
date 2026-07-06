"""
detector.py — Runtime 检测规则引擎

每条检测规则 = 一个函数，读取 RuntimeState，返回检测结果。
检测结果通过 EventBus 发出 alert 事件，由 Notify 处理推送。
"""
from datetime import datetime, time as dtime
from typing import Optional

from state import RuntimeState, TradingSession
from event_bus import EventBus


def run_detection(state: RuntimeState, bus: EventBus):
    """运行所有已注册的检测规则"""
    detect_tail_pick(state, bus)


# ══════════════════════════════════════════════════════
#  检测 001：尾盘偷袭（抢筹）
# ══════════════════════════════════════════════════════

def detect_tail_pick(state: RuntimeState, bus: EventBus):
    """
    检测尾盘偷袭（抢筹/做K线/诱多）。

    原理：
      收盘前 15 分钟内价格被快速拉升，成交量异常放大。
      结合全日走势判断意图。

    数据源：
      当前用腾讯实时行情（5秒刷新）的价格快照。
      未来升级到 Level-2 后可用逐笔成交精确识别。
    """
    now = datetime.now()
    t = now.time()

    # 只在收盘前后执行（15:00 - 15:10）
    if not (dtime(15, 0) <= t <= dtime(15, 10)):
        return

    # 需要历史价格快照——当前 state 只有最新价
    # 临时方案：利用 price 的 updated_at 判断价格是否在尾盘变化
    # 完整方案需要分时数据缓存

    price = state.price
    if price.price <= 0 or not price.updated_at:
        return

    # 检查价格更新时间是否在尾盘（14:45 之后）
    if price.updated_at.hour < 14 or (price.updated_at.hour == 14 and price.updated_at.minute < 45):
        return  # 价格没在尾盘更新过，无法检测

    # 简易检测：对比现价与今日均价（如果有）
    # 这里用收盘价与开盘价粗略估算尾盘拉升幅度
    indicators = state.indicators.indicators
    trend = indicators.get("\u8d8b\u52bf", {})
    chg_5d = trend.get("5日涨跌", 0)

    # 检测条件简化版：
    # 1. 今天涨幅 > 2%
    # 2. 价格在尾盘有更新
    # 3. 今日换手 > 2%
    change_pct = price.change_pct
    turnover = price.turnover

    if change_pct > 2.0 and turnover > 2.0:
        # 尾盘拉升幅度无法精确判断（无限时数据）
        # 直接生成提醒
        score = state.indicators.checklist.get("\u52a0\u6743\u603b\u5206", 0)
        max_score = state.indicators.checklist.get("\u6700\u5927\u52a0\u6743\u5206", 9.0)
        rate = state.indicators.checklist.get("\u5f97\u5206\u7387", 0)

        msg = (
            "\u68c0\u6d4b 001: \u5c3e\u76d8\u5077\u88ad\u7591\u4f3c\n"
            "\u6536\u76d8\u4ef7 %.2f (\u6da8 %.2f%%)\n"
            "\u6362\u624b %.2f%%\n"
            "\u5f97\u5206 %.1f/%.0f (%.0f%%)\n"
            "\u6301\u53e0: \u660e\u65e5\u786e\u8ba4\u540e\u518d\u884c\u52a8\n"
            "\u6b62\u635f\u53c2\u8003: \u4eca\u65e5\u6700\u4f4e\u4ef7 %.2f"
        ) % (
            price.price, change_pct,
            turnover,
            score, max_score, rate,
            price.low,
        )

        bus.emit("alert", source="detector_001", message=msg)
        print("[Detector] 001 \u5c3e\u76d8\u5077\u88ad: \u4ef7=%.2f \u6da8=%.2f%%" % (price.price, change_pct))
