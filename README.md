# Stock Hunter — A股智能盯盘机器人

单标的深度监控 + 多维度八信号打分 + 钉钉自动推送。

专为个人投资者设计，聚焦 1-2 只标的的深度分析，不做全市场扫描。

## 功能

- **数据采集**：腾讯行情（实时+K线）+ 东方财富资金流向 + 百度情绪投票
- **技术指标**：布林带、MACD、ATR、均线系统、筹码分布估算
- **八信号打分**：缩量止跌 / MACD金叉 / 布林下轨 / 主力衰竭 / 散户割肉 / 情绪冰点 / 获利盘极低 / 低于成本线
- **钉钉推送**：盘前扫描 / 午盘简报 / 收盘日报 / 盘中预警
- **零 token 消耗**：自动化部分不经过 LLM，只有手动深度分析时才调用 AI

## 快速开始

```bash
# 1. 安装依赖
python -m venv .venv
source .venv/Scripts/activate  # Windows
pip install -r requirements.txt

# 2. 获取钉钉 Webhook
# 钉钉建群 → 群设置 → 智能群助手 → 自定义机器人 → 复制 Webhook
# 创建 .dingtalk 文件，贴入 Webhook 地址

# 3. 测试推送
python notify.py

# 4. 手动跑一次
python hunter.py 601126 "标的名称" close

# 5. 启动守护进程（开机自启）
# 右键 setup_daemon.ps1 → 使用 PowerShell 运行
```

## 项目结构

```
├── data_fetcher.py    # 数据采集 + 指标计算 + 打分引擎
├── indicators.py      # 技术指标（布林带/MACD/ATR/筹码）
├── notify.py          # 钉钉推送模块
├── hunter.py          # 自动化总控（供定时任务调用）
├── daemon.py          # 调度守护进程（开机自启）
├── setup_daemon.ps1   # 一键安装守护进程
└── requirements.txt
```

## 使用方式

| 命令 | 说明 |
|------|------|
| `python data_fetcher.py 601126` | 终端查看体检报告 |
| `python data_fetcher.py 601126 "" --json` | 输出 JSON（供 LLM 解读） |
| `python hunter.py 601126 "" close` | 收盘日报（自动推送钉钉） |
| `python hunter.py 601126 "" intraday` | 盘中扫描（≥5分才推送） |
| `python daemon.py` | 启动守护进程（前台运行） |

## 通知模式

| 模式 | 触发条件 | 说明 |
|------|---------|------|
| pre | 工作日 9:25 | 盘前扫描 |
| midday | 工作日 11:30 | 午盘简报 |
| close | 工作日 15:05 | 收盘日报 |
| intraday | 工作日 9:30-15:00 每5分钟 | 仅当 ≥5/8 分时推送 |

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
- `.dingtalk` 文件包含 Webhook 密钥，已加入 .gitignore

## License

MIT
