"""
data_manager.py — 多频率数据管理器

负责：
  1. 按更新频率拉取数据（2秒价格 / 10分钟情绪 / 5分钟K线指标 / 日级资金流）
  2. 写入 RuntimeState
  3. 通知 EventBus 数据变化

不负责：
  - 策略计算（那是 strategy_engine.py 的事）
  - 推送（那是 notify 的事）
"""
import sys, os, time
from datetime import datetime
from typing import Optional

# 确保能找到项目根目录的模块（data_fetcher, indicators 等）
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from state import RuntimeState, TradingSession
from event_bus import EventBus, EVENT_PRICE_CHANGE


class DataManager:
    """
    多频率数据管理器。

    用法：
        dm = DataManager(state, bus)
        dm.update_price()   # 2秒级：只更新价格
        dm.full_analysis()  # 5分钟级：全量指标
        dm.update_fund()    # 日级：资金流
    """

    def __init__(self, state: RuntimeState, bus: EventBus):
        self.state = state
        self.bus = bus
        self._last_price_update: Optional[datetime] = None
        self._last_sentiment_update: Optional[datetime] = None
        self._last_fund_update: Optional[datetime] = None
        self._last_kline_update: Optional[datetime] = None
        self._last_full_analysis: Optional[datetime] = None
        self._prev_price: float = 0.0
        self._fetcher = None
        self._indicators = None

    # ── 数据源导入（延迟导入，避免首次加载过慢）──

    def _import_fetcher(self):
        if self._fetcher is None:
            import data_fetcher as df
            self._fetcher = df
            import indicators as ind
            self._indicators = ind

    # ── 2 秒级：价格轮询 ──

    def update_price(self) -> bool:
        self._import_fetcher()
        try:
            rt = self._fetcher.get_realtime(self.state.stock_code)
        except Exception:
            return False

        old_price = self.state.price.price
        self.state.update_price(
            price=rt["\u73b0\u4ef7"],
            change_pct=rt["\u6da8\u8dcc\u5e45"],
            open_p=rt["\u4eca\u5f00"],
            high=rt["\u6700\u9ad8"],
            low=rt["\u6700\u4f4e"],
            volume=rt["\u6210\u4ea4\u91cf"],
            turnover=rt["\u6362\u624b\u7387"],
        )
        self._last_price_update = datetime.now()

        if old_price and old_price > 0:
            pct_change = abs((rt["\u73b0\u4ef7"] - old_price) / old_price * 100)
            if pct_change > 0.3:
                self.bus.emit(EVENT_PRICE_CHANGE, old=old_price, new=rt["\u73b0\u4ef7"], pct=rt["\u73b0\u4ef7"] - old_price)
        self._prev_price = rt["\u73b0\u4ef7"]
        return old_price != rt["\u73b0\u4ef7"]

    # ── 10 分钟级：情绪 ──

    def update_sentiment(self) -> bool:
        self._import_fetcher()
        now = datetime.now()
        if self._last_sentiment_update:
            minutes = (now - self._last_sentiment_update).total_seconds() / 60
            if minutes < 10:
                return False
        try:
            sentiment = self._fetcher.get_sentiment(self.state.stock_code)
            if "error" not in sentiment:
                self.state.update_sentiment(sentiment)
                self._last_sentiment_update = now
                return True
        except Exception:
            pass
        return False

    # ── 日级：资金流 ──

    def update_fund_flow(self) -> bool:
        self._import_fetcher()
        now = datetime.now()
        if self._last_fund_update:
            hours = (now - self._last_fund_update).total_seconds() / 3600
            if hours < 4:
                return False
        try:
            fund = self._fetcher.get_fund_flow(self.state.stock_code, 1)
            self.state.update_fund_flow(fund)
            self._last_fund_update = now
            return True
        except Exception:
            return False

    # ── 日级：K线 ──

    def update_kline(self) -> bool:
        self._import_fetcher()
        now = datetime.now()
        if self._last_kline_update and self.state.kline.is_today:
            return False
        try:
            kline = self._fetcher.get_kline(self.state.stock_code, 1, 120)
            self.state.update_kline(kline)
            self._last_kline_update = now
            return True
        except Exception:
            return False

    # ── 5 分钟级：全量指标计算 ──

    def full_analysis(self) -> bool:
        self._import_fetcher()
        now = datetime.now()
        if self._last_full_analysis:
            seconds = (now - self._last_full_analysis).total_seconds()
            if seconds < 120:
                return False

        if not self.state.kline.data:
            self.update_kline()
        if not self.state.kline.data:
            return False
        if not self.state.fund_flow.data:
            self.update_fund_flow()

        ind = self._indicators.generate_indicators(
            self.state.kline.data,
            self.state.fund_flow.data,
        )
        if self.state.price.price > 0:
            ind["\u7b79\u7801"]["_current_price"] = self.state.price.price
        ind["\u60c5\u7eea"] = self.state.sentiment.data

        checklist = self._indicators.score_checklist(ind)
        self.state.update_indicators(ind, checklist)
        self._last_full_analysis = now
        return True

    # ── 便捷方法 ──

    def update_all_by_frequency(self):
        session = self.state.trading_session
        self.update_price()
        if session == TradingSession.WEEKEND:
            return
        self.update_sentiment()
        if self.state.kline.data:
            self.full_analysis()
        else:
            self.update_kline()
            self.update_fund_flow()
            self.full_analysis()
        if session == TradingSession.CLOSED:
            self.update_fund_flow()
