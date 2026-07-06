"""
strategy_engine.py — 策略引擎

职责：
  1. 监控 RuntimeState 的变化
  2. 当评分跨阈值时，通过 EventBus 发出 SCORE_CHANGE 事件
  3. 提供价格异动检测

不负责：
  - 指标计算（那是 indicators.py 的事）
  - 数据获取（那是 data_manager.py 的事）
  - 推送（那是 notify 的事）
"""
from datetime import datetime
from typing import Optional

from state import RuntimeState, TradingSession
from event_bus import EventBus, EVENT_SCORE_CHANGE, EVENT_SCHEDULED


class StrategyEngine:
    """
    策略引擎：读取 state，判断变化，发出事件。

    用法：
        engine = StrategyEngine(state, bus)
        engine.check()  # 每秒调用一次
        engine.on_scheduled("midday")  # 定时调用
    """

    # 评分阈值定义
    THRESHOLD_BUY = 6.8     # >= 6.8 买入区间
    THRESHOLD_WATCH = 5.5   # >= 5.5 观察区间
    THRESHOLD_INTEREST = 4.0  # >= 4.0 开始关注

    def __init__(self, state: RuntimeState, bus: EventBus):
        self.state = state
        self.bus = bus
        self._last_session: Optional[str] = None
        self._last_score_check: Optional[datetime] = None

    def check(self):
        """每秒调用：检测变化"""
        now = datetime.now()

        # 1. 交易时段变化检测
        session = self.state.trading_session
        if session != self._last_session:
            self._last_session = session
            # 交易时段切换时做一次全量检查
            if session == TradingSession.MORNING:
                self.bus.emit("trading_session", session="morning_start")
                self.bus.emit(EVENT_SCHEDULED, mode="pre")
            elif session == TradingSession.LUNCH:
                self.bus.emit("trading_session", session="lunch")
                self.bus.emit(EVENT_SCHEDULED, mode="midday")
            elif session == TradingSession.CLOSED:
                self.bus.emit("trading_session", session="closed")
                self.bus.emit(EVENT_SCHEDULED, mode="close")

        # 2. 评分变化检测
        if self.state.score_changed:
            self.bus.emit(EVENT_SCORE_CHANGE,
                         old=self.state.indicators.prev_score,
                         new=self.state.indicators.score,
                         checklist=self.state.indicators.checklist)

    def on_scheduled(self, mode: str):
        """定时推送触发"""
        self.bus.emit(EVENT_SCHEDULED, mode=mode)
