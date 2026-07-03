"""
数据获取层 — 腾讯行情 (主力) + 东方财富资金流向 (辅助)
纯 curl 管道，零代理依赖
"""
import subprocess
import json
import sys
import time
from datetime import datetime

# Windows 终端 UTF-8 编码修复
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ============================================================
#  底层 HTTP 工具
# ============================================================

def _curl(url: str, timeout: int = 10, retries: int = 2) -> str:
    """curl GET，自动重试 + 代理绕过"""
    for attempt in range(retries + 1):
        cmd = f'curl -s -L --noproxy "*" --connect-timeout {timeout} "{url}"'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
        if attempt < retries:
            time.sleep(1.5 ** attempt)
    raise RuntimeError(f"curl 重试 {retries} 次均失败: rc={result.returncode}")


def _curl_json(url: str, timeout: int = 10, retries: int = 2) -> dict:
    text = _curl(url, timeout, retries)
    return json.loads(text)


# ============================================================
#  腾讯行情 API (实时 + K线历史)
#  无需 Key，无频率限制，国内直连
# ============================================================

TENCENT_QT = "http://qt.gtimg.cn/q={prefix}{code}"
TENCENT_KLINE = "http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={prefix}{code},day,,,{count},qfq"


def _market_prefix(market: int) -> str:
    return "sh" if market == 1 else "sz"


def get_realtime(code: str, market: int = 1) -> dict:
    """
    腾讯实时行情 (盘中 3-5 秒刷新)
    返回: {名称, 现价, 昨收, 今开, 最高, 最低, 成交量, 成交额, 换手率, 涨跌幅, 涨跌额, 振幅, 市盈率, 时间}
    """
    prefix = _market_prefix(market)
    raw = _curl(TENCENT_QT.format(prefix=prefix, code=code))
    # 格式: v_sh601126="1~四方股份~601126~59.03~..."
    start = raw.find('"') + 1
    end = raw.rfind('"')
    parts = raw[start:end].split("~")
    return {
        "名称": parts[1],
        "代码": parts[2],
        "现价": float(parts[3]),
        "昨收": float(parts[4]),
        "今开": float(parts[5]),
        "成交量": int(parts[6]),          # 手
        "外盘": int(parts[7]),
        "内盘": int(parts[8]),
        "最高": float(parts[33]),
        "最低": float(parts[34]),
        "成交额": float(parts[37]) * 10000, # 万元 → 元
        "换手率": float(parts[38]),
        "涨跌幅": float(parts[31]),
        "涨跌额": float(parts[32]),
        "振幅": float(parts[43]),
        "市盈率": float(parts[39]) if parts[39] else 0,
        "时间": parts[30],
    }


def get_kline(code: str, market: int = 1, count: int = 120) -> list[dict]:
    """
    腾讯日 K 线 (前复权)
    返回最多 count 条
    """
    prefix = _market_prefix(market)
    url = TENCENT_KLINE.format(prefix=prefix, code=code, count=count)
    raw = _curl_json(url)
    klines = raw["data"][f"{prefix}{code}"]["qfqday"]
    result = []
    for row in klines[-count:]:
        result.append({
            "日期": row[0],
            "开盘": float(row[1]),
            "收盘": float(row[2]),
            "最高": float(row[3]),
            "最低": float(row[4]),
            "成交量": int(float(row[5])),  # 手
        })
    # 计算成交额 (收盘价 * 成交量 * 100 估算，腾讯 K 线不含成交额)
    for d in result:
        d["成交额"] = d["收盘"] * d["成交量"] * 100
    return result


# ============================================================
#  东方财富资金流向 (个股日级)
#  已适配主力/超大单/大单/中单/小单
# ============================================================

EASTMONEY_FUND = (
    "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get"
    "?lmt=0&klt=101"
    "&fields1=f1,f2,f3,f7"
    "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64,f65"
    "&ut=7eea3edcaed734bea9cbfc24409ed989"
)


def get_fund_flow(code: str, market: int = 1) -> list[dict]:
    """
    东方财富个股资金流向 (日级, T+1更新)。
    东财 WAF 会检测 TLS 指纹，Python requests 直接被 RST，必须用 curl。
    fields2 字段顺序 (来自 AkShare 源码):
      f51=日期, f52=主力净流入, f53=小单净流入, f54=中单净流入,
      f55=大单净流入, f56=超大单净流入
    """
    url = f"{EASTMONEY_FUND}&secid={market}.{code}"
    # 东财需要浏览器伪装 headers，否则 WAF 随机拒绝
    last_error = None
    for attempt in range(4):
        if attempt > 0:
            time.sleep(2 ** attempt)  # 指数退避
        curl_cmd = (
            f'curl -s -L --noproxy "*" --connect-timeout 15 '
            f'-H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36" '
            f'-H "Referer: https://data.eastmoney.com/" '
            f'"{url}"'
        )
        result = subprocess.run(curl_cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            try:
                data = json.loads(result.stdout)
                if data.get("data") and data["data"].get("klines"):
                    klines = data["data"]["klines"]
                    result_list = []
                    for line in klines[-60:]:
                        parts = line.split(",")
                        result_list.append({
                            "日期": parts[0],
                            "主力净流入": float(parts[1]) if parts[1] != "-" else 0,
                            "小单净流入": float(parts[2]) if parts[2] != "-" else 0,
                            "中单净流入": float(parts[3]) if parts[3] != "-" else 0,
                            "大单净流入": float(parts[4]) if parts[4] != "-" else 0,
                            "超大单净流入": float(parts[5]) if parts[5] != "-" else 0,
                        })
                    return result_list
            except (json.JSONDecodeError, KeyError) as e:
                last_error = f"JSON解析失败: {e}"
                continue
        last_error = f"rc={result.returncode}"
    raise RuntimeError(f"东财资金流向请求失败 (重试4次): {last_error}")


# ============================================================
#  百度股市通 — 个股看涨/看跌投票
#  普通 HTTP，Python requests 直连即可，不受东财 WAF 影响
# ============================================================

def get_sentiment(code: str) -> dict:
    """
    百度个股看涨/看跌投票。
    返回: {看涨, 看跌, 看涨比例, 看跌比例, 看跌过半}
    注意: code 用纯数字，如 '601126'
    """
    try:
        import akshare as ak
        vote = ak.stock_zh_vote_baidu(symbol=code, indicator="股票")
        # 用位置索引避免 Windows 编码问题: col0=周期, col1=看涨, col2=看跌, col3=看涨%, col4=看跌%
        today = vote.iloc[0]
        bull_votes = int(today.iloc[1])
        bear_votes = int(today.iloc[2])
        bear_pct = float(str(today.iloc[4]).replace("%", ""))
        bull_pct = float(str(today.iloc[3]).replace("%", ""))
        return {
            "看涨": bull_votes,
            "看跌": bear_votes,
            "看涨比例": bull_pct,
            "看跌比例": bear_pct,
            "看跌过半": bear_pct > 50,
            "情绪描述": "看跌占优，散户悲观" if bear_pct > 50 else (
                "看涨占优，散户乐观" if bull_pct > 50 else "多空均衡"
            )
        }
    except Exception as e:
        # 百度接口偶发不可用，不影响主流程
        return {"error": str(e)}


# ============================================================
#  综合报告生成 (数据 + 指标 + Checklist)
# ============================================================

def full_report(code: str, name: str = "", market: int = 1) -> dict:
    """
    拉取全量数据 + 计算指标 + 打分，返回结构化字典。
    这个字典可以直接喂给 LLM 做白话解读。
    """
    from indicators import generate_indicators, score_checklist

    errors = []
    kline = fund = realtime = None

    try:
        kline = get_kline(code, market, count=120)
    except Exception as e:
        errors.append(f"K线: {e}")

    try:
        fund = get_fund_flow(code, market)
    except Exception as e:
        errors.append(f"资金流向: {e}")

    try:
        realtime = get_realtime(code, market)
    except Exception as e:
        errors.append(f"实时行情: {e}")

    try:
        sentiment = get_sentiment(code)
    except Exception as e:
        sentiment = {"error": str(e)}

    if not kline:
        return {"error": f"无K线数据: {'; '.join(errors)}"}

    stock_name = name or (realtime or {}).get("名称", code)
    result = {
        "标的": f"{stock_name}({code})",
        "时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "数据状态": {"K线": bool(kline), "资金流向": bool(fund), "实时行情": bool(realtime), "情绪投票": "error" not in sentiment},
        "错误": errors if errors else None,
        "情绪": sentiment,
    }

    # 实时行情摘要
    if realtime:
        result["实时"] = {
            "现价": realtime["现价"],
            "涨跌幅": realtime["涨跌幅"],
            "今开": realtime["今开"],
            "最高": realtime["最高"],
            "最低": realtime["最低"],
            "成交量手": realtime["成交量"],
            "换手率": realtime["换手率"],
            "市盈率": realtime["市盈率"],
            "外盘": realtime["外盘"],
            "内盘": realtime["内盘"],
            "主动买卖比": round(realtime["外盘"] / realtime["内盘"], 2) if realtime["内盘"] > 0 else 1,
        }

    # 指标计算
    ind = generate_indicators(kline, fund)

    # 注入现价 + 情绪到指标 (必须在打分之前)
    if realtime:
        ind["筹码"]["_current_price"] = realtime["现价"]
    ind["情绪"] = sentiment

    checklist = score_checklist(ind)

    result["指标"] = ind
    result["Checklist"] = checklist

    return result


def print_report(report: dict) -> str:
    """将结构化报告格式化为终端可读文本"""
    if "error" in report:
        return f"[ERROR] {report['error']}"

    lines = [
        f"\n{'='*55}",
        f"  {report['标的']}  分析报告  {report['时间']}",
        f"{'='*55}",
    ]

    rt = report.get("实时", {})
    if rt:
        lines.extend([
            f"  现价: {rt['现价']:.2f}  涨跌: {rt['涨跌幅']:+.2f}%",
            f"  成交: {rt['成交量手']:,}手  换手: {rt['换手率']:.2f}%",
            f"  外盘/内盘: {rt.get('主动买卖比', 'N/A')}",
        ])

    # 均线 + 量价
    ind = report.get("指标", {})
    ma = ind.get("均线", {})
    if ma.get("MA20"):
        lines.append(f"  MA5/20/60: {ma.get('MA5','?')}/{ma.get('MA20','?')}/{ma.get('MA60','?')}")
    vp = ind.get("量价", {})
    lines.append(f"  量比: {vp.get('量比','?')}  ({vp.get('缩量程度','?')})")

    # 技术指标
    boll = ind.get("布林带", {})
    if boll.get("下轨"):
        lines.append(f"  布林带: 上{boll.get('上轨','?')} 中{boll.get('中轨','?')} 下{boll.get('下轨','?')}  位置{boll.get('位置%B','?')}%")

    macd = ind.get("MACD", {})
    lines.append(f"  MACD: DIF{macd.get('DIF','?')} DEA{macd.get('DEA','?')} {macd.get('柱向','?')}  最近:{macd.get('最近信号','无')}({macd.get('信号天数','?')}天前)")

    atr = ind.get("ATR", {})
    lines.append(f"  ATR: {atr.get('ATR14','?')} (占股价 {atr.get('ATR占比','?')}%)")

    trend = ind.get("趋势", {})
    lines.append(f"  趋势: {trend.get('5日涨跌','?')}%(5日)  {trend.get('20日涨跌','?')}%(20日)  连{trend.get('连板方向','?')}{trend.get('连板天数','?')}天")

    # 筹码
    chip = ind.get("筹码", {})
    lines.extend([
        f"{'-'*55}",
        f"  获利盘: {chip.get('获利盘比例','?')}%  |  筹码集中度: {chip.get('筹码集中度','?')}%",
        f"  密集成交中枢: {chip.get('密集成交中枢','?')}  偏离: {chip.get('价格偏离中枢','?')}%",
    ])

    # 资金
    fund_data = ind.get("资金", {})
    if fund_data:
        lines.extend([
            f"{'-'*55}",
            f"  5日主力: {fund_data.get('近5日主力净流入','?'):+.2f}亿  |  5日小单: {fund_data.get('近5日小单净流入','?'):+.2f}亿",
            f"  主力趋势: {fund_data.get('主力流出趋势','?')}",
        ])

    # 情绪
    sentiment = report.get("情绪", {})
    if sentiment and "error" not in sentiment:
        lines.append(f"  情绪: 看涨{sentiment.get('看涨比例','?')}% vs 看跌{sentiment.get('看跌比例','?')}% ({sentiment.get('情绪描述','?')})")

    # Checklist
    cl = report.get("Checklist", {})
    lines.append(f"\n  === 八信号打分: {cl.get('总分','?')} ===")
    for sig in cl.get("信号", []):
        lines.append(f"    {sig['状态']} {sig['名称']}: {sig['说明']}")
    lines.append(f"\n  >>> {cl.get('建议','?')}")

    # 错误
    if report.get("错误"):
        lines.append(f"\n  ⚠ {', '.join(report['错误'])}")

    lines.append(f"{'='*55}\n")
    return "\n".join(lines)


if __name__ == "__main__":
    code = sys.argv[1] if len(sys.argv) > 1 else "601126"
    name = sys.argv[2] if len(sys.argv) > 2 else ""
    mode = sys.argv[3] if len(sys.argv) > 3 else ""

    report = full_report(code, name)
    if mode == "--json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(print_report(report))
