# 全域跨资产投资决策总控看板（CIO Investment Command Deck）

一个**零外部 CDN 依赖、深浅双主题、跨资产定价锚全域联动**的个人投资决策工作站，系统整合 10 份专项投研看板，通过 **GitHub Pages + GitHub Actions** 实现免费在线托管与每个交易日自动定时更新。

- **在线看板地址**：https://ppqaf.github.io/cio-investment-command-deck/
- **最新快照数据**：[`data/snapshot.json`](./data/snapshot.json)

---

## 六大跨资产业务域

1. **① 全局总览与信号雷达（CIO 驾驶舱）**：中美双核宏观定价锚条、六大资产域红黄绿灯状态卡、全市场「左侧击球机会 vs 紧缩红警风险」速览榜。
2. **② 全球宏观与美股流动性**：美股 11 项估值分位双红线图、DLI 美元流动性指数、日本央行 1.50% 前瞻与 USD/JPY 152/163 双阈值、Cboe VIX 走势、美联储 12 票委鹰鸽光谱、Polymarket 2027 四次 FOMC 议息全览与 18 项分级预警全景表。
3. **③ 中国股债与市场温度**：中债 1Y–30Y 收益率曲线与 3Y AA 城投 / 5Y 大行二永双轨信用利差（含 4 情景推演与日报复制）；A 股综合情绪温度计、五重底部共振清单、12 项指标全景与小白金字塔加仓计算器。
4. **④ A+H 红利收息底仓**：A+H 36 只高股息核心池（支持港股通扣 20% 税 / 境外账户视角一键切换与国债 30Y 联动利差）；`513530` 港股通红利 ETF 双周期斐波那契走势、含息净值对比、前十大重仓与 2026 全年 12 次月月分红台账。
5. **⑤ 核心科技 7 龙头斐波那契择时**：横向对比 `NVDA`、`00700.HK`、`MSFT`、`AMZN`、`GOOGL`、`TSM`、`INTC` 的回撤深度与 PE 十年分位；保留 NVDA 双模式、腾讯多波段切换、三大技术共振矩阵与 20/30/50% 阶梯挂单器。
6. **⑥ 黄金全周期 v3.0 与数字货币拐点**：黄金 L1–L5 四维拐点评分、实际利率三层驱动、1983–2025 加息周期胜率复盘与 10 参数推演器；BTC/ETH 13 项加权指标实时打分矩阵与大周期斐波那契规则测试器。

---

## GitHub Actions 定时更新与手动校准

工作流 [`.github/workflows/update-data.yml`](./.github/workflows/update-data.yml) 会在每个交易日自动运行纯标准库 Python 脚本 [`scripts/update_data.py`](./scripts/update_data.py)，抓取最新公开数据写入 `data/snapshot.json` 并自动重新部署 GitHub Pages：

- **美股/宏观早盘更新**：周二至周六北京时间 `08:30`（`UTC 00:30`）
- **A股/港股/中债收盘更新**：周一至周五北京时间 `18:30`（`UTC 10:30`）
- **自动覆盖数据源**：
  - 中国货币网（CFETS）：中债 1Y / 3Y / 5Y / 10Y / 30Y 国债官方收益率曲线
  - 东方财富公开盘口：A 股四大宽基指数、两市成交额与涨跌家数、恒生 AH 溢价（`HSAHP`）、10Y/2Y 美债、标普 500、纳指、DXY、USD/JPY、USD/CNH、WTI 原油、GLD、513530 及核心科技 7 龙头
  - Cboe 官方 CSV：VIX 最新收盘与近期日度轨迹
  - Coinbase：BTC / ETH / PAXG（黄金现货代理）实时价格
  - 宏观边际（OCMacro）：美联储最新鹰鸽指数与票委分歧度
  - Polymarket Gamma API：2027 年 1 月 / 3 月 / 4 月 / 6 月四次 FOMC 议息会议概率与成交量

### 手动触发更新与覆盖非公开参数
前往仓库 **Actions → Scheduled Cross-Asset Data Update → Run workflow**：
- 留空 `override_json` 直接点击运行：立即在线刷新全部公开数据源并部署；
- 填入 JSON（例如 `{"dli": 65, "lgfv3yAA": 2.02, "bankPerp5y": 1.84, "t10yie": 2.18, "spread1Y1Y": 20}`）：同步覆盖中债城投/二永、DLI、两融余额、OIS 利差等非公开研报口径指标。
