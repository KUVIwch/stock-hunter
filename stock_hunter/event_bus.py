"""
event_bus.py — 简单事件总线

解耦模块通信：Data Manager / Strategy / Notify 之间不直接调用，
通过发布/订阅事件协作。

用法：
    bus = EventBus()
    bus.on("score_changed", my_handler)
    bus.emit("score_changed", old_score=3, new_score=6)
"""
from typing import Callable, Any
from datetime import datetime


class EventBus:
    def __init__(self):
        self._handlers: dict[str, list[Callable]] = {}
        self._history: list[dict] = []  # 最近事件记录（调试用）

    def on(self, event: str, handler: Callable):
        """订阅事件"""
        if event not in self._handlers:
            self._handlers[event] = []
        self._handlers[event].append(handler)

    def off(self, event: str, handler: Callable):
        """取消订阅"""
        if event in self._handlers:
            self._handlers[event] = [h for h in self._handlers[event] if h is not handler]

    def emit(self, event: str, **kwargs):
        """发布事件"""
        if event not in self._handlers:
            return
        record = {"event": event, "time": datetime.now(), "data": kwargs}
        self._history.append(record)
        if len(self._history) > 100:
            self._history.pop(0)
        for handler in self._handlers[event]:
            try:
                handler(**kwargs)
            except Exception as e:
                print("[EventBus] handler error: %s — %s" % (event, e))

    def clear(self):
        """清空所有订阅（用于测试）"""
        self._handlers.clear()
        self._history.clear()


# 预定义事件名（供 IDE 补全）
EVENT_PRICE_CHANGE = "price_change"        # 价格变化  kwargs: old, new, pct
EVENT_SCORE_CHANGE = "score_change"        # 评分变化  kwargs: old, new, checklist
EVENT_TRADING_SESSION = "trading_session"  # 交易时段变化 kwargs: session
EVENT_HEALTH_ALERT = "health_alert"        # 数据源异常 kwargs: source, error
EVENT_SCHEDULED = "scheduled"              # 定时推送  kwargs: mode (pre/midday/close)
