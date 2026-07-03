"""
技术指标计算层 — 从 K 线 + 资金流向数据中提取信号
不依赖任何外部 API，纯本地计算
"""
import math
import sys
from typing import Optional

# Windows 终端 UTF-8 编码修复
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def ema(data: list[float], period: int) -> list[float]:
    """指数移动平均"""
    if len(data) < period:
        return [None] * len(data)
    result = [None] * (period - 1)
    k = 2 / (period + 1)
    # 第一日用 SMA 做种子
    seed = sum(data[:period]) / period
    result.append(seed)
    for i in range(period, len(data)):
        result.append(data[i] * k + result[-1] * (1 - k))
    return result


def sma(data: list[float], period: int) -> list[float]:
    """简单移动平均"""
    result = []
    for i in range(len(data)):
        if i < period - 1:
            result.append(None)
        else:
            result.append(sum(data[i - period + 1:i + 1]) / period)
    return result


def std(data: list[float], period: int) -> list[float]:
    """滚动标准差"""
    result = []
    for i in range(len(data)):
        if i < period - 1:
            result.append(None)
        else:
            window = data[i - period + 1:i + 1]
            mean = sum(window) / period
            variance = sum((x - mean) ** 2 for x in window) / period
            result.append(math.sqrt(variance))
    return result


# ============================================================
#  技术指标
# ============================================================

def calc_bollinger(closes: list[float], period: int = 20, nbdev: float = 2.0) -> dict:
    """
    布林带 (Bollinger Bands)
    返回: {上轨, 中轨, 下轨, 带宽%, %B}
    %B = (收盘 - 下轨) / (上轨 - 下轨)  → 0 贴近下轨, 1 贴上轨
    带宽% = (上轨 - 下轨) / 中轨 * 100  → 越小越收窄
    """
    ma = sma(closes, period)
    stdev = std(closes, period)
    upper = [ma[i] + nbdev * stdev[i] if ma[i] is not None else None for i in range(len(closes))]
    lower = [ma[i] - nbdev * stdev[i] if ma[i] is not None else None for i in range(len(closes))]
    bandwidth = [(upper[i] - lower[i]) / ma[i] * 100 if ma[i] is not None else None for i in range(len(closes))]
    pct_b = [(closes[i] - lower[i]) / (upper[i] - lower[i]) if ma[i] is not None and upper[i] != lower[i] else None for i in range(len(closes))]
    return {
        "upper": upper, "middle": ma, "lower": lower,
        "bandwidth": bandwidth, "pct_b": pct_b,
    }


def calc_macd(closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
    """
    MACD
    返回: {DIF, DEA, MACD柱, 金叉/死叉位置}
    """
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)
    dif = [ema_fast[i] - ema_slow[i] if ema_fast[i] is not None and ema_slow[i] is not None else None for i in range(len(closes))]
    # DEA = EMA of DIF
    valid_dif = [d for d in dif if d is not None]
    start = dif.index(valid_dif[0]) if valid_dif else 0
    dea_vals = [None] * start
    dea_vals.extend(ema(valid_dif, signal))
    dea = dea_vals + [None] * (len(closes) - len(dea_vals))

    # MACD 柱 = (DIF - DEA) * 2
    macd_bar = [(dif[i] - dea[i]) * 2 if dif[i] is not None and dea[i] is not None else None for i in range(len(closes))]

    # 金叉/死叉检测
    cross = [None] * len(closes)
    for i in range(1, len(closes)):
        if dif[i] is not None and dea[i] is not None and dif[i-1] is not None and dea[i-1] is not None:
            if dif[i-1] <= dea[i-1] and dif[i] > dea[i]:
                cross[i] = "golden"   # 金叉
            elif dif[i-1] >= dea[i-1] and dif[i] < dea[i]:
                cross[i] = "dead"     # 死叉

    return {"DIF": dif, "DEA": dea, "MACD": macd_bar, "cross": cross}


def calc_atr(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> list[float]:
    """ATR 平均真实波幅"""
    tr = []
    for i in range(len(closes)):
        if i == 0:
            tr.append(highs[i] - lows[i])
        else:
            tr.append(max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i-1]),
                abs(lows[i] - closes[i-1])
            ))
    # EMA of TR
    result = [None] * (period - 1)
    atr_val = sum(tr[:period]) / period
    result.append(atr_val)
    k = 2 / (period + 1)
    for i in range(period, len(tr)):
        atr_val = tr[i] * k + atr_val * (1 - k)
        result.append(atr_val)
    return result


# ============================================================
#  筹码分布估算 (基于日K线，无逐笔数据)
# ============================================================

def calc_chip_indicators(kline: list[dict]) -> dict:
    """
    从日K线估算筹码指标。
    简化模型：用近 N 日的成交量分布估算筹码分布。
    """
    closes = [d["收盘"] for d in kline]
    highs = [d["最高"] for d in kline]
    lows = [d["最低"] for d in kline]
    vols = [d["成交量"] for d in kline]

    if len(closes) < 60:
        return {}

    current = closes[-1]

    # --- 获利盘比例估算 ---
    # 用 60 日价格分位数近似：当前价在 60 日区间中的位置
    high_60 = max(highs[-60:])
    low_60 = min(lows[-60:])
    if high_60 == low_60:
        profit_ratio = 50.0
    else:
        profit_ratio = (current - low_60) / (high_60 - low_60) * 100

    # 更精确：逐日估算每日成交在当前价之上的比例
    total_vol = 0
    above_vol = 0
    for i in range(-60, 0):
        day_range = highs[i] - lows[i]
        if day_range == 0:
            above_pct = 1.0 if lows[i] > current else 0.0
        else:
            above_pct = max(0, min(1, (highs[i] - current) / day_range))
        above_vol += vols[i] * above_pct
        total_vol += vols[i]
    profit_ratio_v2 = 100 - (above_vol / total_vol * 100) if total_vol > 0 else 50

    # --- 筹码集中度 ---
    # 用价格区间收窄程度近似，结合换手率判断
    mid_price_60 = (high_60 + low_60) / 2
    range_ratio = (high_60 - low_60) / mid_price_60 * 100 if mid_price_60 > 0 else 100

    # 近期（10日）波动区间 / 60日波动区间 → 越小越集中
    high_10 = max(highs[-10:])
    low_10 = min(lows[-10:])
    range_10 = (high_10 - low_10) / current * 100 if current > 0 else 100
    range_60 = (high_60 - low_60) / current * 100 if current > 0 else 100

    if range_60 > 0:
        concentration = (1 - range_10 / range_60) * 100  # 0~100, 越高越集中
    else:
        concentration = 0

    # --- 密集成交区 (成交量加权价格中枢) ---
    vwap_60 = sum(vols[i] * closes[i] for i in range(-60, 0)) / sum(vols[-60:]) if sum(vols[-60:]) > 0 else current

    return {
        "获利盘比例": round(profit_ratio_v2, 1),
        "60日区间位置": round(profit_ratio, 1),
        "筹码集中度": round(concentration, 1),
        "密集成交中枢": round(vwap_60, 2),
        "价格偏离中枢": round((current - vwap_60) / vwap_60 * 100, 1),
        "60日波动区间%": round(range_60, 1),
        "10日波动区间%": round(range_10, 1),
    }


# ============================================================
#  综合指标汇总
# ============================================================

def generate_indicators(kline: list[dict], fund_flow: Optional[list[dict]] = None) -> dict:
    """
    输入: K线列表 + 资金流向列表(可选)
    输出: 所有技术指标的汇总字典
    """

    closes = [d["收盘"] for d in kline]
    highs = [d["最高"] for d in kline]
    lows = [d["最低"] for d in kline]
    vols = [d["成交量"] for d in kline]

    n = len(closes)
    result = {"_meta": {"数据天数": n, "最新日期": kline[-1]["日期"]}}

    # --- 量价基础 ---
    ma5 = sma(closes, 5)
    ma20 = sma(closes, 20)
    ma60 = sma(closes, 60)
    vol_ma5 = sma(vols, 5)
    vol_ma30 = sma(vols, 30)

    result["均线"] = {
        "MA5": round(ma5[-1], 2) if ma5[-1] else None,
        "MA20": round(ma20[-1], 2) if ma20[-1] else None,
        "MA60": round(ma60[-1], 2) if ma60[-1] else None,
        "多头排列": ma5[-1] and ma20[-1] and ma60[-1] and ma5[-1] > ma20[-1] > ma60[-1],
    }

    result["量价"] = {
        "最新量": vols[-1],
        "5日均量": round(vol_ma5[-1], 0) if vol_ma5[-1] else 0,
        "30日均量": round(vol_ma30[-1], 0) if vol_ma30[-1] else 0,
        "量比": round(vols[-1] / vol_ma30[-1], 2) if vol_ma30[-1] and vol_ma30[-1] > 0 else 0,
        "缩量程度": _describe_shrink(vols[-1] / vol_ma30[-1]) if vol_ma30[-1] and vol_ma30[-1] > 0 else "数据不足",
    }

    # --- 布林带 ---
    boll = calc_bollinger(closes)
    result["布林带"] = {
        "上轨": round(boll["upper"][-1], 2) if boll["upper"][-1] else None,
        "中轨": round(boll["middle"][-1], 2) if boll["middle"][-1] else None,
        "下轨": round(boll["lower"][-1], 2) if boll["lower"][-1] else None,
        "带宽": round(boll["bandwidth"][-1], 1) if boll["bandwidth"][-1] else None,
        "位置%B": round(boll["pct_b"][-1] * 100, 1) if boll["pct_b"][-1] else None,
        "贴下轨": boll["pct_b"][-1] is not None and boll["pct_b"][-1] < 0.05,
        "贴上轨": boll["pct_b"][-1] is not None and boll["pct_b"][-1] > 0.95,
    }

    # --- MACD ---
    macd = calc_macd(closes)
    last_cross = None
    cross_days = 0
    for i in range(len(closes) - 1, -1, -1):
        if macd["cross"][i]:
            last_cross = macd["cross"][i]
            cross_days = len(closes) - 1 - i
            break
    result["MACD"] = {
        "DIF": round(macd["DIF"][-1], 3) if macd["DIF"][-1] else None,
        "DEA": round(macd["DEA"][-1], 3) if macd["DEA"][-1] else None,
        "柱值": round(macd["MACD"][-1], 3) if macd["MACD"][-1] else None,
        "柱向": "红柱" if macd["MACD"][-1] and macd["MACD"][-1] > 0 else "绿柱",
        "最近信号": last_cross,
        "信号天数": cross_days,
    }

    # --- ATR ---
    atr = calc_atr(highs, lows, closes)
    result["ATR"] = {
        "ATR14": round(atr[-1], 2) if atr[-1] else None,
        "ATR占比": round(atr[-1] / closes[-1] * 100, 1) if atr[-1] and closes[-1] else None,
    }

    # --- 趋势强度 ---
    # 近5日涨跌幅
    chg_5d = (closes[-1] / closes[-6] - 1) * 100 if len(closes) >= 6 else 0
    chg_20d = (closes[-1] / closes[-21] - 1) * 100 if len(closes) >= 21 else 0
    # 连涨/连跌天数
    streak = 0
    direction = "涨" if closes[-1] >= closes[-2] else "跌"
    for i in range(2, min(30, len(closes)) + 1):
        if direction == "涨" and closes[-i+1] >= closes[-i]:
            streak += 1
        elif direction == "跌" and closes[-i+1] <= closes[-i]:
            streak += 1
        else:
            break
    result["趋势"] = {
        "5日涨跌": round(chg_5d, 1),
        "20日涨跌": round(chg_20d, 1),
        "连板方向": direction,
        "连板天数": streak,
    }

    # --- 筹码 ---
    result["筹码"] = calc_chip_indicators(kline)

    # --- 资金面 ---
    if fund_flow:
        recent = fund_flow[-5:]
        main_5d = sum(f["主力净流入"] for f in recent)
        retail_5d = sum(f["小单净流入"] for f in recent)
        super_big_5d = sum(f["超大单净流入"] for f in recent)
        big_5d = sum(f["大单净流入"] for f in recent)
        result["资金"] = {
            "近5日主力净流入": round(main_5d / 1e8, 2),
            "近5日超大单净流入": round(super_big_5d / 1e8, 2),
            "近5日大单净流入": round(big_5d / 1e8, 2),
            "近5日小单净流入": round(retail_5d / 1e8, 2),
            "主力流出衰竭": main_5d < 0 and abs(main_5d) < 5000_0000,
            "散户割肉中": retail_5d < 0,
        }
        # 近3日趋势对比
        if len(fund_flow) >= 8:
            main_3d_recent = sum(f["主力净流入"] for f in recent[-3:])
            main_3d_prior = sum(f["主力净流入"] for f in fund_flow[-8:-3])
            result["资金"]["主力流出趋势"] = _describe_trend(main_3d_recent, main_3d_prior)

    return result


# ============================================================
#  Checklist 打分
# ============================================================

def score_checklist(ind: dict) -> dict:
    """
    七信号打分卡
    返回: {总分, 信号列表, 建议}
    """
    score = 0
    signals = []

    # 1. 缩量 (量比 < 0.6)
    if ind.get("量价", {}).get("量比", 1) < 0.6:
        score += 1
        signals.append({"名称": "缩量止跌", "状态": "✅", "说明": f"量比 {ind['量价']['量比']:.2f}"})
    else:
        signals.append({"名称": "缩量止跌", "状态": "❌", "说明": f"量比 {ind['量价']['量比']:.2f}，不够缩"})

    # 2. MACD 金叉或底背离
    macd = ind.get("MACD", {})
    if macd.get("最近信号") == "golden" and macd.get("信号天数", 99) <= 3:
        score += 1
        signals.append({"名称": "MACD金叉", "状态": "✅", "说明": f"{macd['信号天数']}天前金叉"})
    else:
        signals.append({"名称": "MACD金叉", "状态": "❌", "说明": f"最近无金叉" if macd.get("最近信号") != "golden" else f"金叉已{macd['信号天数']}天"})

    # 3. 布林下轨
    boll = ind.get("布林带", {})
    pct_b = boll.get("位置%B", 50)
    if pct_b is not None and pct_b < 10:
        score += 1
        signals.append({"名称": "布林下轨", "状态": "✅", "说明": f"位置 {pct_b}%，贴近下轨"})
    elif pct_b is not None and pct_b < 20:
        signals.append({"名称": "布林下轨", "状态": "⚠️", "说明": f"位置 {pct_b}%，接近下轨"})
    else:
        signals.append({"名称": "布林下轨", "状态": "❌", "说明": f"位置 {pct_b}%，远离下轨"})

    # 4. 主力流出衰竭
    fund = ind.get("资金", {})
    if fund.get("主力流出衰竭"):
        score += 1
        signals.append({"名称": "主力流出衰竭", "状态": "✅", "说明": f"近5日仅 {fund['近5日主力净流入']:.2f} 亿"})
    elif fund.get("近5日主力净流入", -99) > 0:
        score += 1
        signals.append({"名称": "主力态度", "状态": "✅", "说明": f"近5日净流入 {fund['近5日主力净流入']:.2f} 亿"})
    elif fund.get("近5日主力净流入", 0) < -2:
        signals.append({"名称": "主力流出衰竭", "状态": "❌", "说明": f"近5日净流出 {fund.get('近5日主力净流入', 0):.2f} 亿，仍在流出"})
    else:
        signals.append({"名称": "主力流出衰竭", "状态": "⚠️", "说明": f"近5日净流出 {fund.get('近5日主力净流入', 0):.2f} 亿"})

    # 5. 散户割肉
    if fund.get("散户割肉中"):
        score += 1
        signals.append({"名称": "散户割肉", "状态": "✅", "说明": f"近5日净卖出 {fund['近5日小单净流入']:.2f} 亿"})
    else:
        signals.append({"名称": "散户割肉", "状态": "❌", "说明": "散户尚未明显割肉"})

    # 6. 散户看跌过半 (情绪冰点)
    sentiment = ind.get("情绪", {})
    if sentiment.get("看跌过半"):
        score += 1
        signals.append({"名称": "情绪冰点", "状态": "✅", "说明": f"看跌占比 {sentiment.get('看跌比例', 0):.0f}%，散户极度悲观"})
    elif sentiment.get("看跌比例", 0) > 40:
        signals.append({"名称": "情绪冰点", "状态": "⚠️", "说明": f"看跌占比 {sentiment.get('看跌比例', 0):.0f}%，接近冰点"})
    elif "error" in sentiment:
        signals.append({"名称": "情绪冰点", "状态": "⚠️", "说明": f"数据不可用"})
    else:
        signals.append({"名称": "情绪冰点", "状态": "❌", "说明": f"看跌仅 {sentiment.get('看跌比例', 0):.0f}%，散户尚未恐慌"})

    # 7. 获利盘极低 (< 20%)
    chip = ind.get("筹码", {})
    profit = chip.get("获利盘比例", 50)
    if profit < 15:
        score += 1
        signals.append({"名称": "获利盘极低", "状态": "✅", "说明": f"仅 {profit}% 持仓者盈利"})
    elif profit < 25:
        signals.append({"名称": "获利盘极低", "状态": "⚠️", "说明": f"仅 {profit}% 持仓者盈利，接近阈值"})
    else:
        signals.append({"名称": "获利盘极低", "状态": "❌", "说明": f"{profit}% 持仓者盈利，套牢盘不够"})

    # 8. 价格低于密集成本线
    vwap = chip.get("密集成交中枢", 0)
    current_price = chip.get("_current_price", 0)
    if vwap and chip.get("价格偏离中枢", 0) < -10:
        score += 1
        signals.append({"名称": "低于成本线", "状态": "✅", "说明": f"偏离中枢 {chip['价格偏离中枢']}%，大幅低于均成本"})
    elif vwap and chip.get("价格偏离中枢", 0) < 0:
        signals.append({"名称": "低于成本线", "状态": "⚠️", "说明": f"偏离中枢 {chip['价格偏离中枢']}%"})
    else:
        signals.append({"名称": "低于成本线", "状态": "❌", "说明": "仍在均成本上方"})

    # --- 建议 (8信号) ---
    if score >= 6:
        suggestion = "🔫 猎物进入射程，可考虑 2 成观察底仓"
    elif score >= 5:
        suggestion = "👀 左侧观察区，多个信号接近触发，密切关注"
    elif score >= 4:
        suggestion = "⏳ 部分信号满足，继续等待"
    else:
        suggestion = "🛑 信号不足，继续观望"

    return {
        "总分": f"{score}/8",
        "信号": signals,
        "建议": suggestion,
    }


# ============================================================
#  工具函数
# ============================================================

def _describe_shrink(ratio: float) -> str:
    if ratio < 0.3:
        return "极度缩量（只有均量 3 成）"
    if ratio < 0.5:
        return "显著缩量（不到均量一半）"
    if ratio < 0.7:
        return "小幅缩量"
    if ratio < 1.3:
        return "量能正常"
    if ratio < 2.0:
        return "放量"
    return "巨量"


def _describe_trend(recent: float, prior: float) -> str:
    """描述资金流变化趋势"""
    if prior == 0:
        return "数据不足"
    if recent > 0 and prior < 0:
        return "由出转入（转向信号）"
    if recent > prior and prior < 0:
        return "流出减缓"
    if recent < prior and recent < 0:
        return "流出加速"
    if recent > prior and recent > 0:
        return "流入加速"
    if recent < prior and recent > 0:
        return "流入减缓"
    return "稳定"
