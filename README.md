# Stock Hunter — A股智能盯盘机器人

单标的深度监控 + 多维度八信号打分 + 钉钉自动推送。

专为个人投资者设计，聚焦 1-2 只标的的深度分析，不做全市场扫描。

## 功能

- **数据采集**：腾讯行情（实时+K线）+ 东方财富资金流向 + 百度情绪投票
- **技术指标**：布林带、MACD、ATR、均线系统、筹码分布估算
- **八信号打分**：缩量止跌 / MACD金叉 / 布林下轨 / 主力衰竭 / 散户割肉 / 情绪冰点 / 获利盘极低 / 低于成本线
- **钉钉推送**：盘前扫描 / 午盘简报 / 收盘日报 / 盘中预警
- **交互式配置**：终端切换股票、自定义盯盘时间，无需编辑配置文件
- **口语化报告**：推送消息说人话，拿到分的信号醒目展示
- **零 token 消耗**：自动化部分不经过 LLM，只有手动深度分析时才调用 AI

## 快速开始

```bash
# 1. 安装依赖
python -m venv .venv
.venv\Scripts\activate  # Windows 管理员 PowerShell
pip install -r requirements.txt

# 2. 设置钉钉推送
# 钉钉建群 → 群设置 → 智能群助手 → 自定义机器人 → 添加关键词: "四方股份 盯盘 601126"
# 复制 Webhook 地址，创建 .dingtalk 文件贴进去

# 3. 验证推送链路
python notify.py

# 4. 配置盯盘标的
python hunter.py config
# 或快速切换:
python hunter.py switch 601126 "四方股份"

# 5. 注册 Windows 计划任务（需管理员权限）
python hunter.py resync
# 或: 右键 setup_daemon.ps1 → 使用 PowerShell 运行

# 6. 手动盯一次试试
python hunter.py manual
```

## 使用方式

### 盯盘命令

| 命令 | 说明 |
|------|------|
| `python hunter.py pre` | 盘前扫描（计划任务用） |
| `python hunter.py midday` | 午盘简报 |
| `python hunter.py close` | 收盘日报 |
| `python hunter.py intraday` | 盘中预警（≥5分才推送） |
| `python hunter.py manual` | 手动检查（始终推送） |
| `python hunter.py 601126 "四方股份" pre` | 传统写法，向后兼容 |

### 配置命令

| 命令 | 说明 |
|------|------|
| `python hunter.py switch` | 交互式切换盯盘股票 |
| `python hunter.py switch 000001 "平安银行"` | 直接切换（非交互式） |
| `python hunter.py config` | 交互式修改股票 + 盯盘时间 |
| `python hunter.py resync` | 同步配置到 Windows 计划任务（需管理员） |

> **切换股票后无需重新注册计划任务** — 计划任务只传 mode，每次执行时自动从 `config.json` 读取最新标的。
> **改了盯盘时间才需要** `python hunter.py resync` 重新注册计划任务。

### 通知模式

| 模式 | 时间 | 说明 |
|------|------|------|
| pre | 9:25 | 盘前扫描，总览一天开端 |
| intraday (上午) | 9:30-11:30 每5分钟 | 盘中预警（午休自动跳过） |
| midday | 11:30 | 午盘简报 |
| intraday (下午) | 13:00-15:00 每5分钟 | 盘中预警 |
| close | 15:05 | 收盘日报 |

周末自动跳过，盯盘时间可在 `python hunter.py config` 中自定义。

## 项目结构

```
├── hunter.py          # 总控入口（分析 + 配置命令分发）
├── cli.py             # 交互式配置（switch / config / resync）
├── data_fetcher.py    # 数据采集（腾讯行情 + 东方财富 + 百度情绪）
├── indicators.py      # 技术指标 + 八信号打分
├── notify.py          # 钉钉推送（口语化报告生成）
├── daemon.py          # 调度守护（已废弃，改用 Win 计划任务）
├── setup_daemon.ps1   # 计划任务注册脚本
├── config.json        # 标的 + 盯盘时间配置
└── requirements.txt
```

## 推送消息示例

```
## 手动查岗 · 四方股份(601126)
> 2026-07-03 13:28

现在 59.03，📉 跌了 0.52%，换手 1.23%
今天量很小（量比 0.45），连平时一半都不到

### 4/8  ⏳ 部分信号满足，继续等待

拿到分的 👇
  缩量止跌：量比 0.45，显著缩量
  主力流出衰竭：近5日仅流出 0.12 亿

差一点就触发的 👇
  布林下轨：位置 15%，接近下轨

还没到的：MACD金叉 · 散户割肉 · 获利盘极低 · 低于成本线

---
主力5日 流出 0.12 亿  获利盘 22%  布林位置 15%  MACD 绿柱  散户偏乐观 52%

> 🤖 自动盯盘，不构成投资建议
```

## 数据源

| 数据 | 来源 | 可靠性 |
|------|------|:---:|
| 实时行情 | 腾讯 qt.gtimg.cn | 稳 |
| K线历史 | 腾讯 web.ifzq.gtimg.cn | 稳 |
| 资金流向 | 东方财富 push2his | 偶发限流，重试自恢复 |
| 情绪投票 | 百度股市通 | 稳 |

## 注意事项

- 东方财富接口对 Python requests 有 TLS 指纹检测，本项目用 urllib + curl 绕过
- 资金流向数据为 T+1 日级汇总，非实时逐笔
- 百度情绪投票需要 Python akshare 库（requests 直连百度无 TLS 拦截）
- `.dingtalk` 和 `.pushplus` 文件包含推送密钥，已加入 .gitignore
- 盯盘时间配置在 `config.json` 的 `schedule` 段，支持自定义
- ~~daemon.py 已废弃~~，推荐使用 `python hunter.py resync` 注册 Windows 计划任务

## License

MIT
