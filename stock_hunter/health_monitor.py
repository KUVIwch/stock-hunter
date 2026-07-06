"""
health_monitor.py — 健康监控

每 30 秒检查一次各数据源状态：
  - 价格更新时间是否在 30 秒内
  - 资金流数据是否过老（> 48 小时无更新发出警告）
  - 各数据源是否有错误

检测到异常时通过 EventBus 发出 HEALTH_ALERT 事件。
"""
from datetime import datetime
from typing import Optional

from state import RuntimeState, TradingSession
from event_bus import EventBus, EVENT_HEALTH_ALERT


class HealthMonitor:
    """
    健康监控。

    用法：
        hm = HealthMonitor(state, bus)
        hm.check()  # 每 30 秒调用一次
    """

    PRICE_MAX_AGE = 30          # 价格最大允许间隔（秒）
    FUND_MAX_AGE_HOURS = 48     # 资金流最大允许间隔（小时）
    KLINE_MAX_AGE_HOURS = 26    # K线最大允许间隔（小时）

    def __init__(self, state: RuntimeState, bus: EventBus):
        self.state = state
        self.bus = bus
        self._last_check: Optional[datetime] = None
        self._consecutive_errors: dict[str, int] = {
            "price": 0,
            "kline": 0,
            "fund": 0,
            "sentiment": 0,
        }

    def check(self):
        """执行一次健康检查"""
        now = datetime.now()
        self._last_check = now

        self._check_price(now)
        self._check_fund(now)
        self._check_kline(now)

    def _check_price(self, now: datetime):
        """检查价格更新是否正常"""
        if self.state.trading_session in (TradingSession.WEEKEND, TradingSession.PRE, TradingSession.CLOSED):
            return  # 非交易时段不检查价格

        if self.state.price.updated_at:
            age = (now - self.state.price.updated_at).total_seconds()
            if age > self.PRICE_MAX_AGE:
                self._consecutive_errors["price"] += 1
                if self._consecutive_errors["price"] >= 3:
                    self.bus.emit(EVENT_HEALTH_ALERT,
                                 source="price",
                                 severity="warning",
                                 message="价格数据 %d 秒未更新" % int(age))
            else:
                self._consecutive_errors["price"] = 0

    def _check_fund(self, now: datetime):
        """检查资金流数据时效"""
        if self.state.fund_flow.updated_at:
            age_hours = (now - self.state.fund_flow.updated_at).total_seconds() / 3600
            if age_hours > self.FUND_MAX_AGE_HOURS:
                self.bus.emit(EVENT_HEALTH_ALERT,
                             source="fund_flow",
                             severity="warning",
                             message="资金流数据 %.0f 小时未更新" % age_hours)

    def _check_kline(self, now: datetime):
        """检查K线数据时效"""
        if self.state.kline.updated_at:
            age_hours = (now - self.state.kline.updated_at).total_seconds() / 3600
            if age_hours > self.KLINE_MAX_AGE_HOURS:
                self.bus.emit(EVENT_HEALTH_ALERT,
                             source="kline",
                             severity="info",
                             message="K线数据 %.0f 小时未更新（非交易日？）" % age_hours)
