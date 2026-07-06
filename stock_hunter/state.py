"""
state.py — 运行时统一状态管理器（RuntimeState）

所有模块从此处读取市场数据，Data Manager 负责写入。
任何模块都不要直接调用数据源 API，永远读 state。
"""
from datetime import datetime, time as dtime
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PriceSnapshot:
    """实时价格快照"""
    price: float = 0.0
    change_pct: float = 0.0
    open: float = 0.0
    high: float = 0.0
    low: float = 0.0
    volume: int = 0  # 手
    turnover: float = 0.0  # 换手率 %
    updated_at: Optional[datetime] = None

    @property
    def is_fresh(self, max_age_seconds: int = 10) -> bool:
        """判断价格是否新鲜（默认 10 秒内）"""
        if self.updated_at is None:
            return False
        return (datetime.now() - self.updated_at).total_seconds() < max_age_seconds


@dataclass
class KlineSnapshot:
    """K线数据快照"""
    data: list = field(default_factory=list)  # list[dict]
    updated_at: Optional[datetime] = None

    @property
    def is_today(self) -> bool:
        if self.updated_at is None:
            return False
        return self.updated_at.date() == datetime.now().date()


@dataclass
class FundFlowSnapshot:
    """资金流向快照（日级数据，T+1）"""
    data: list = field(default_factory=list)  # list[dict]
    updated_at: Optional[datetime] = None

    @property
    def age_hours(self) -> float:
        if self.updated_at is None:
            return 999
        return (datetime.now() - self.updated_at).total_seconds() / 3600


@dataclass
class SentimentSnapshot:
    """情绪数据快照"""
    data: dict = field(default_factory=dict)
    updated_at: Optional[datetime] = None


@dataclass
class IndicatorsSnapshot:
    """指标缓存"""
    indicators: dict = field(default_factory=dict)  # generate_indicators() 输出
    checklist: dict = field(default_factory=dict)    # score_checklist() 输出
    score: float = 0.0
    prev_score: float = 0.0  # 上一轮评分，用于检测变化
    updated_at: Optional[datetime] = None


class TradingSession:
    """交易时段状态"""
    PRE = "pre"            # 盘前
    MORNING = "morning"    # 上午盘中
    LUNCH = "lunch"        # 午休
    AFTERNOON = "afternoon" # 下午盘中
    CLOSED = "closed"       # 收盘后
    WEEKEND = "weekend"     # 周末

    @staticmethod
    def current() -> str:
        now = datetime.now()
        if now.weekday() >= 5:
            return TradingSession.WEEKEND
        t = now.time()
        if t < dtime(9, 25):
            return TradingSession.PRE
        if dtime(9, 25) <= t < dtime(11, 30):
            return TradingSession.MORNING
        if dtime(11, 30) <= t < dtime(13, 0):
            return TradingSession.LUNCH
        if dtime(13, 0) <= t < dtime(15, 0):
            return TradingSession.AFTERNOON
        return TradingSession.CLOSED


class RuntimeState:
    """
    运行时状态：全局唯一，所有模块共享。
    用法：
        state = RuntimeState("601126", "四方股份")
        state.price.price        # 最新价格
        state.trading_session    # 当前交易时段
    """

    def __init__(self, stock_code: str = "601126", stock_name: str = ""):
        self.stock_code = stock_code
        self.stock_name = stock_name

        # 数据层
        self.price = PriceSnapshot()
        self.kline = KlineSnapshot()
        self.fund_flow = FundFlowSnapshot()
        self.sentiment = SentimentSnapshot()
        self.indicators = IndicatorsSnapshot()

        # 运行时控制
        self.running = True
        self.last_notify_time: Optional[datetime] = None  # 上次推送时间
        self.last_notify_reason: str = ""

    @property
    def trading_session(self) -> str:
        return TradingSession.current()

    @property
    def is_trading_time(self) -> bool:
        """是否在交易时段（盘中）"""
        s = self.trading_session
        return s in (TradingSession.MORNING, TradingSession.AFTERNOON)

    @property
    def score_str(self) -> str:
        """显示用评分字符串"""
        return "%.1f/%.0f (%.0f%%)" % (
            self.indicators.score,
            self.indicators.checklist.get("最大加权分", 9.0),
            self.indicators.checklist.get("得分率", 0),
        )

    def update_price(self, price: float, change_pct: float = 0,
                     open_p: float = 0, high: float = 0, low: float = 0,
                     volume: int = 0, turnover: float = 0):
        self.price.price = price
        self.price.change_pct = change_pct
        self.price.open = open_p
        self.price.high = high
        self.price.low = low
        self.price.volume = volume
        self.price.turnover = turnover
        self.price.updated_at = datetime.now()

    def update_kline(self, kline_data: list):
        self.kline.data = kline_data
        self.kline.updated_at = datetime.now()

    def update_fund_flow(self, fund_data: list):
        self.fund_flow.data = fund_data
        self.fund_flow.updated_at = datetime.now()

    def update_sentiment(self, sentiment_data: dict):
        self.sentiment.data = sentiment_data
        self.sentiment.updated_at = datetime.now()

    def update_indicators(self, indicators: dict, checklist: dict):
        self.indicators.prev_score = self.indicators.score
        self.indicators.indicators = indicators
        self.indicators.checklist = checklist
        self.indicators.score = checklist.get("加权总分", 0)
        self.indicators.updated_at = datetime.now()

    @property
    def score_changed(self) -> bool:
        """评分是否发生变化"""
        return abs(self.indicators.score - self.indicators.prev_score) > 0.5

    def get_data_freshness(self) -> dict:
        """获取各数据源的时效标注（用于推送）"""
        now = datetime.now()
        labels = {}
        if self.price.updated_at:
            age = (now - self.price.updated_at).total_seconds()
            if age < 30:
                labels["价格"] = "实时"
            elif age < 300:
                labels["价格"] = "%d秒前" % int(age)
            else:
                labels["价格"] = self.price.updated_at.strftime("%H:%M")
        else:
            labels["价格"] = "无数据"

        if self.fund_flow.updated_at:
            age_h = (now - self.fund_flow.updated_at).total_seconds() / 3600
            if age_h < 24:
                labels["资金流"] = "今日"
            else:
                labels["资金流"] = self.fund_flow.updated_at.strftime("%m-%d")
        else:
            labels["资金流"] = "无数据"

        return labels
