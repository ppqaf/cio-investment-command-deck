#!/usr/bin/env python3
"""
全域跨资产投资决策总控看板 · GitHub Actions 自动数据抓取与快照生成脚本
- 纯 Python 3.12 标准库，零第三方依赖
- 7 组官方/高可靠公开源：
  1. CFETS 中国货币网官方中债国债收益率曲线 (1Y/3Y/5Y/10Y/30Y)
  2. 东方财富 A股四大宽基 + 两市成交额 + 涨跌家数 + 恒生AH溢价 (100.HSAHP)
  3. 东方财富全球宏观批量盘口 (标普/纳指/10Y&2Y美债/DXY/USDJPY/USDCNH/WTI/GLD)
  4. 东方财富核心科技 7 龙头 + 513530 港股通红利 ETF 批量盘口
  5. Cboe 官方 VIX 每日收盘与近期轨迹 CSV
  6. Coinbase BTC / ETH / PAXG 现货价格
  7. 宏观边际 OCMacro 鹰鸽指数 + Polymarket 4次 FOMC 议息概率
- 任一接口超时或异常自动保留上次有效值，支持 --override-json 手动覆盖非公开宏观参数
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOT_PATH = DATA_DIR / "snapshot.json"

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

# 48-month HK Monthly Unlock Schedule (2023-07 to 2027-06, unit: 亿港元, Source: Wind 解禁市值口径)
HK_UNLOCK_48M: list[dict[str, Any]] = [
    # 2023-07 ~ 2024-06 (avg 58.42)
    {"ym": "2023-07", "amt": 121.5}, {"ym": "2023-08", "amt": 6.0}, {"ym": "2023-09", "amt": 9.7},
    {"ym": "2023-10", "amt": 46.2}, {"ym": "2023-11", "amt": 16.1}, {"ym": "2023-12", "amt": 18.5},
    {"ym": "2024-01", "amt": 10.0}, {"ym": "2024-02", "amt": 34.9}, {"ym": "2024-03", "amt": 26.9},
    {"ym": "2024-04", "amt": 275.1}, {"ym": "2024-05", "amt": 39.1}, {"ym": "2024-06", "amt": 97.1},
    # 2024-07 ~ 2025-06 (avg 272.84)
    {"ym": "2024-07", "amt": 16.7}, {"ym": "2024-08", "amt": 13.7}, {"ym": "2024-09", "amt": 24.3},
    {"ym": "2024-10", "amt": 10.3}, {"ym": "2024-11", "amt": 196.8}, {"ym": "2024-12", "amt": 300.1},
    {"ym": "2025-01", "amt": 142.4}, {"ym": "2025-02", "amt": 118.7}, {"ym": "2025-03", "amt": 244.0},
    {"ym": "2025-04", "amt": 684.9}, {"ym": "2025-05", "amt": 287.2}, {"ym": "2025-06", "amt": 1234.9},
    # 2025-07 ~ 2026-06 (avg 575.06)
    {"ym": "2025-07", "amt": 535.2}, {"ym": "2025-08", "amt": 176.2}, {"ym": "2025-09", "amt": 120.6},
    {"ym": "2025-10", "amt": 621.5}, {"ym": "2025-11", "amt": 668.4}, {"ym": "2025-12", "amt": 1135.6},
    {"ym": "2026-01", "amt": 493.7}, {"ym": "2026-02", "amt": 757.4}, {"ym": "2026-03", "amt": 1207.0},
    {"ym": "2026-04", "amt": 289.2}, {"ym": "2026-05", "amt": 260.2}, {"ym": "2026-06", "amt": 635.7},
    # 2026-07 ~ 2027-06 (avg 1698.43)
    {"ym": "2026-07", "amt": 1784.0}, {"ym": "2026-08", "amt": 535.0}, {"ym": "2026-09", "amt": 4296.8},
    {"ym": "2026-10", "amt": 1091.8}, {"ym": "2026-11", "amt": 469.4}, {"ym": "2026-12", "amt": 1591.5},
    {"ym": "2027-01", "amt": 4916.0}, {"ym": "2027-02", "amt": 371.0}, {"ym": "2027-03", "amt": 1738.8},
    {"ym": "2027-04", "amt": 833.1}, {"ym": "2027-05", "amt": 1423.2}, {"ym": "2027-06", "amt": 1330.6},
]

DEFAULT_SNAPSHOT: dict[str, Any] = {
    "meta": {
        "updatedAtUtc": "2026-12-21T08:02:00Z",
        "updatedAtCst": "2026-12-21 16:02 CST",
        "tradeDate": "2026-12-21",
        "sourcesOk": [],
        "sourcesFailed": [],
        "runner": "baseline"
    },
    "macro": {
        "timestampLabel": "统一宏观基准：2026-12-21（整合 10 份专项投研看板）",
        "cgb1y": 1.060,
        "cgb3y": 1.120,
        "cgb5y": 1.277,
        "cgb10y": 1.510,
        "cgb30y": 1.953,
        "cdb10y": 1.637,
        "lgfv3yAA": 2.050,
        "bankPerp5y": 1.860,
        "omoRate": 1.250,
        "dr007": 1.330,
        "ncd1y": 1.403,
        "usdcnh": 6.7159,
        "ahPremium": 135.40,
        "usdhkd": 7.8369,
        "usdhkdPrev": 7.8350,
        "usdhkdChgPips": 19,
        "southboundNet": -19.23,
        "southbound5d": -123.94,
        "southbound10d": 106.42,
        "southboundDate": "2026-12-23",
        "hsiSpot": 22656.30,
        "hsiSpotChgPct": 0.28,
        "hsiFuture": 22710.30,
        "hsiBasis": 54.0,
        "hsiBasisPct": 0.24,
        "hsiFutOi": 14018,
        "hkShortRatio": 17.22,
        "hkShortDate": "2026-12-23",
        "hkTurnoverYi": 1825.9,
        "tencentShortRatio": 14.29,
        "tencentShortAmtYi": 20.49,
        "dgs10": 4.99,
        "ust2y": 4.81,
        "t10yie": 2.14,
        "dxy": 106.41,
        "vix": 17.39,
        "dli": 68,
        "fedHawk": 3.10,
        "fedDelta": -0.08,
        "fedDate": "2026-12-17",
        "fedDispersion": 1.59,
        "usdjpy": 161.69,
        "bojRate": 1.50,
        "sp500": 7301.33,
        "sp500FwdPe": 17.25,
        "nasdaq": 24888.18,
        "ndq100FwdPe": 18.49,
        "wti": 81.07,
        "goldPrice": 3656.90,
        "gldPrice": 333.99,
        "spread1Y1Y": 30,
        "spread2Y1Y": -30,
        "cutMonths": 15,
        "levPct": 5,
        "goldEtf2W": 24,
        "btcEtf5D": -9.02,
        "btcPrice": 46324,
        "ethPrice": 1536
    },
    "hkFlow": {
        "southboundSeries": [
            {"d": "12-10", "v": -76.36}, {"d": "12-11", "v": 88.19}, {"d": "12-14", "v": 50.69},
            {"d": "12-15", "v": 102.77}, {"d": "12-16", "v": 65.07}, {"d": "12-17", "v": 22.35},
            {"d": "12-18", "v": -126.49}, {"d": "12-21", "v": 13.51}, {"d": "12-22", "v": -14.08},
            {"d": "12-23", "v": -19.23}
        ],
        "unlockMonthly": HK_UNLOCK_48M
    },
    "ashare": {
        "indices": {
            "sh": {"code": "000001", "name": "上证指数", "price": 3624.26, "chgPct": 0.12},
            "sz": {"code": "399001", "name": "深证成指", "price": 10833.03, "chgPct": 1.03},
            "cyb": {"code": "399006", "name": "创业板指", "price": 2365.32, "chgPct": 1.15},
            "hs300": {"code": "000300", "name": "沪深300", "price": 3988.84, "chgPct": -0.05},
            "totalAmtYi": 13685
        },
        "metrics": {
            "advCount": 4714,
            "decCount": 776,
            "advPct": 84.56,
            "turnoverTrillion": 1.37,
            "turnoverIsIntraday": False
        },
        "groundVol": {
            "asOfDate": "2026-12-28",
            "shClose": 3553.67,
            "shMa250": 3928.72,
            "aboveMa250": False,
            "ma250DiffPct": -9.55,
            "avg250AmtTril": 2.30,
            "p05AmtTril": 1.38,
            "groundVolThresholdTril": 1.33,
            "latestCompletedAmtTril": 1.135,
            "amtPercentile250": 0.4,
            "intradaySkipped": False,
            "recent20": []
        }
    },
    "polyMeetings": [
        {
            "id": "jan27",
            "slug": "fed-decision-in-january-20260729233815502",
            "label": "2027年1月会议",
            "date": "2027-01-27",
            "url": "https://polymarket.com/zh/event/fed-decision-in-january-20260729233815502",
            "vol": "$21,528,595",
            "cut50": 1, "cut25": 0.5, "hold": 16, "hike25": 83, "hike50": 1,
            "cut25Label": "<1%",
            "lead": "加息 25bp (83%)",
            "leadCls": "badge-red"
        },
        {
            "id": "mar27",
            "slug": "fed-decision-in-march-2027",
            "label": "2027年3月会议",
            "date": "2027-03-17",
            "url": "https://polymarket.com/zh/event/fed-decision-in-march-2027",
            "vol": "$1,333,240",
            "cut50": 1, "cut25": 4, "hold": 36, "hike25": 59, "hike50": 1,
            "cut25Label": "4%",
            "lead": "加息 25bp (59%)",
            "leadCls": "badge-red"
        },
        {
            "id": "apr27",
            "slug": "fed-decision-in-april-2027",
            "label": "2027年4月会议",
            "date": "2027-04-28",
            "url": "https://polymarket.com/zh/event/fed-decision-in-april-2027",
            "vol": "$378,389",
            "cut50": 2, "cut25": 9, "hold": 65, "hike25": 25, "hike50": 2,
            "cut25Label": "9%",
            "lead": "维持不变 (65%)",
            "leadCls": "badge-amber"
        },
        {
            "id": "jun27",
            "slug": "fed-decision-in-june-2027",
            "label": "2027年6月会议",
            "date": "2027-06-09",
            "url": "https://polymarket.com/zh/event/fed-decision-in-june-2027",
            "vol": "$45,205",
            "cut50": 3, "cut25": 12, "hold": 67, "hike25": 20, "hike50": 2,
            "cut25Label": "12%",
            "lead": "维持不变 (67%)",
            "leadCls": "badge-amber"
        }
    ],
    "etf513530": {
        "price": 1.461,
        "prevClose": 1.464,
        "tradeDate": "2026-12-18"
    },
    "vixSeries": [],
    "techUpdates": {}
}


def http_get_text(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> str:
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> Any:
    return json.loads(http_get_text(url, headers=headers, timeout=timeout))


def fetch_cfets_cgb(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    start = (today - dt.timedelta(days=10)).isoformat()
    end = today.isoformat()
    headers = {"Referer": "https://www.chinamoney.com.cn/chinese/bkcurvrty/"}
    tenors = [("1", "cgb1y"), ("3", "cgb3y"), ("5", "cgb5y"), ("10", "cgb10y"), ("30", "cgb30y")]
    updated = 0
    latest_dt = ""
    for term_id, field in tenors:
        try:
            u = (
                "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/ClsYldCurvHis"
                f"?lang=CN&reference=1&bondType=CYCC000&termId={term_id}"
                f"&startDate={start}&endDate={end}&pageNum=1&pageSize=15"
            )
            payload = http_get_json(u, headers=headers, timeout=10)
            recs = payload.get("records") or []
            matches = [x for x in recs if abs(float(x.get("yearTermStr", -1)) - float(term_id)) < 0.05]
            if matches:
                matches.sort(key=lambda x: x.get("newDateValueCN", ""), reverse=True)
                yld = float(matches[0]["maturityYieldStr"])
                if 0.2 < yld < 10.0:
                    snap["macro"][field] = round(yld, 4)
                    latest_dt = max(latest_dt, matches[0].get("newDateValueCN", ""))
                    updated += 1
        except Exception:
            pass
        time.sleep(0.25)

    if updated >= 3:
        ok.append(f"CFETS中债曲线({latest_dt or 'latest'})")
    else:
        failed.append("CFETS中债曲线")


def fetch_eastmoney_ashare_and_ah(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    try:
        u = (
            "https://push2.eastmoney.com/api/qt/ulist.np/get"
            "?fltt=2&invt=2&fields=f12,f14,f2,f3,f6,f104,f105"
            "&secids=1.000001,0.399001,0.399006,1.000300,100.HSAHP"
        )
        data = http_get_json(u, timeout=10)
        diff = (data.get("data") or {}).get("diff") or []
        if not diff:
            raise ValueError("empty diff")
        sh_amt = sz_amt = 0.0
        adv = dec = 0
        hits = 0
        idx_map = snap["ashare"]["indices"]
        for item in diff:
            code = str(item.get("f12", ""))
            price = item.get("f2")
            chg = item.get("f3")
            amt = item.get("f6")
            if not isinstance(price, (int, float)) or price <= 0:
                continue
            chg_f = round(float(chg), 2) if isinstance(chg, (int, float)) else 0.0
            amt_yi = float(amt) / 1e8 if isinstance(amt, (int, float)) else 0.0
            if code == "000001":
                idx_map["sh"]["price"] = round(float(price), 2)
                idx_map["sh"]["chgPct"] = chg_f
                sh_amt = amt_yi
                adv += int(item.get("f104") or 0)
                dec += int(item.get("f105") or 0)
                hits += 1
            elif code == "399001":
                idx_map["sz"]["price"] = round(float(price), 2)
                idx_map["sz"]["chgPct"] = chg_f
                sz_amt = amt_yi
                adv += int(item.get("f104") or 0)
                dec += int(item.get("f105") or 0)
                hits += 1
            elif code == "399006":
                idx_map["cyb"]["price"] = round(float(price), 2)
                idx_map["cyb"]["chgPct"] = chg_f
                hits += 1
            elif code == "000300":
                idx_map["hs300"]["price"] = round(float(price), 2)
                idx_map["hs300"]["chgPct"] = chg_f
                hits += 1
            elif code == "HSAHP":
                snap["macro"]["ahPremium"] = round(float(price), 2)
        if hits >= 3:
            tot_yi = sh_amt + sz_amt
            if tot_yi > 500:
                idx_map["totalAmtYi"] = round(tot_yi, 1)
                snap["ashare"]["metrics"]["turnoverTrillion"] = round(tot_yi / 10000.0, 2)
            if adv + dec > 500:
                snap["ashare"]["metrics"]["advCount"] = adv
                snap["ashare"]["metrics"]["decCount"] = dec
                snap["ashare"]["metrics"]["advPct"] = round((adv / (adv + dec)) * 100.0, 2)
            ok.append("东财A股+AH溢价")
        else:
            failed.append("东财A股+AH溢价")
    except Exception:
        failed.append("东财A股+AH溢价")


def fetch_ashare_ma250_and_ground_vol(
    snap: dict[str, Any], ok: list[str], failed: list[str], now_cst: dt.datetime
) -> None:
    """腾讯财经280日日K线：自动计算上证指数MA250(年线)、两市完整日成交额、250日自适应地量阈值与近20日放量暴涨确认"""
    try:
        def _fetch_kline(sym: str, count: int = 285) -> list[list[Any]]:
            url = (
                "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
                f"?param={sym},day,,,{count},qfq"
            )
            payload = http_get_json(url, timeout=14)
            node = (payload.get("data") or {}).get(sym) or {}
            return node.get("day") or node.get("qfqday") or []

        sh_raw = _fetch_kline("sh000001", 285)
        sz_raw = _fetch_kline("sz399001", 285)
        if len(sh_raw) < 252 or len(sz_raw) < 252:
            raise ValueError(f"insufficient kline rows: sh={len(sh_raw)}, sz={len(sz_raw)}")

        sz_map = {str(r[0]): r for r in sz_raw if len(r) >= 9}
        rows: list[dict[str, Any]] = []
        for r in sh_raw:
            if len(r) < 9:
                continue
            d = str(r[0])
            sz_r = sz_map.get(d)
            if not sz_r:
                continue
            try:
                sh_c = float(r[2])
                sh_amt_wan = float(r[8])
                sz_amt_wan = float(sz_r[8])
                sh_turn = float(r[7]) if r[7] not in ("", None) else 0.0
            except (TypeError, ValueError):
                continue
            if sh_c <= 0 or sh_amt_wan <= 0 or sz_amt_wan <= 0:
                continue
            rows.append({
                "d": d,
                "sh": sh_c,
                "amt": (sh_amt_wan + sz_amt_wan) / 1e8,  # 万元 -> 万亿元
                "turn": sh_turn,
            })

        if len(rows) < 252:
            raise ValueError(f"insufficient aligned rows: {len(rows)}")

        # 自动防护：A股交易时段(工作日 09:00-15:05 CST)剔除当日未收盘半日量，杜绝午盘误报地量
        today_str = now_cst.strftime("%Y-%m-%d")
        is_intraday = (now_cst.weekday() < 5) and (
            (9 <= now_cst.hour < 15) or (now_cst.hour == 15 and now_cst.minute < 5)
        )
        intraday_skipped = False
        completed = rows
        if is_intraday and rows[-1]["d"] == today_str:
            completed = rows[:-1]
            intraday_skipped = True

        if len(completed) < 251:
            raise ValueError("insufficient completed trading days")

        closes = [r["sh"] for r in completed]
        last250_amts = [r["amt"] for r in completed[-250:]]
        avg250 = sum(last250_amts) / len(last250_amts)
        sorted250 = sorted(last250_amts)
        p05_amt = sorted250[max(0, int(len(sorted250) * 0.05) - 1)]
        # 全周期自适应地量线：同时低于近250日5%极低分位与年均量58%
        gv_thr = round(min(p05_amt, avg250 * 0.58), 2)

        latest = completed[-1]
        latest_ma250 = sum(closes[-250:]) / 250.0
        ma250_diff_pct = round((latest["sh"] / latest_ma250 - 1.0) * 100.0, 2)
        below_or_eq = sum(1 for a in last250_amts if a <= latest["amt"])
        amt_pct250 = round((below_or_eq / len(last250_amts)) * 100.0, 1)

        # 构建近20个完整交易日明细，用于前端规则引擎实时评估与20日可视化
        start_idx = max(250, len(completed) - 20)
        recent20: list[dict[str, Any]] = []
        for idx in range(start_idx, len(completed)):
            cur = completed[idx]
            prev = completed[idx - 1]
            ma250_i = sum(closes[idx - 249 : idx + 1]) / 250.0
            chg_pct = (cur["sh"] / prev["sh"] - 1.0) * 100.0
            prev5 = [completed[j]["amt"] for j in range(max(0, idx - 5), idx)]
            prev5_avg = sum(prev5) / len(prev5) if prev5 else cur["amt"]
            recent20.append({
                "d": cur["d"],
                "sh": round(cur["sh"], 2),
                "chgPct": round(chg_pct, 2),
                "ma250": round(ma250_i, 2),
                "aboveMa250": cur["sh"] >= ma250_i,
                "amtTril": round(cur["amt"], 3),
                "prev5AvgTril": round(prev5_avg, 3),
                "shTurnPct": round(cur["turn"], 2),
                "isGroundVol": cur["amt"] <= gv_thr,
            })

        snap.setdefault("ashare", {})["groundVol"] = {
            "asOfDate": latest["d"],
            "shClose": round(latest["sh"], 2),
            "shMa250": round(latest_ma250, 2),
            "aboveMa250": latest["sh"] >= latest_ma250,
            "ma250DiffPct": ma250_diff_pct,
            "avg250AmtTril": round(avg250, 2),
            "p05AmtTril": round(p05_amt, 2),
            "groundVolThresholdTril": gv_thr,
            "latestCompletedAmtTril": round(latest["amt"], 3),
            "amtPercentile250": amt_pct250,
            "intradaySkipped": intraday_skipped,
            "recent20": recent20,
        }

        # 非盘中时段（已收盘/周末）或东财缺失时，将两市成交额与上证/深证校准为最新完整收盘值，避免半日量残留
        snap["ashare"].setdefault("metrics", {})["turnoverIsIntraday"] = bool(is_intraday)
        if not is_intraday:
            snap["ashare"]["indices"]["totalAmtYi"] = round(latest["amt"] * 10000.0, 1)
            snap["ashare"]["metrics"]["turnoverTrillion"] = round(latest["amt"], 2)
            # 若东财实时指数失败，用腾讯收盘价兜底上证与深证
            if "东财A股+AH溢价" in failed:
                prev_sh = completed[-2]["sh"]
                snap["ashare"]["indices"]["sh"]["price"] = round(latest["sh"], 2)
                snap["ashare"]["indices"]["sh"]["chgPct"] = round((latest["sh"] / prev_sh - 1.0) * 100.0, 2)
                sz_last = sz_map.get(latest["d"])
                sz_prev = sz_map.get(completed[-2]["d"])
                if sz_last and sz_prev:
                    sz_c, sz_p = float(sz_last[2]), float(sz_prev[2])
                    snap["ashare"]["indices"]["sz"]["price"] = round(sz_c, 2)
                    snap["ashare"]["indices"]["sz"]["chgPct"] = round((sz_c / sz_p - 1.0) * 100.0, 2)

        ok.append(f"腾讯A股年线与20日地量({latest['d']})")
    except Exception:
        failed.append("腾讯A股年线与20日地量")


def fetch_eastmoney_global_and_tech(snap: dict[str, Any], ok: list[str], failed: list[str], trade_date: str) -> None:
    """单次批量拉取：美债10Y/2Y、标普、纳指、DXY、USDJPY、USDCNH、WTI、GLD、513530 及 7 大核心科技龙头"""
    try:
        secids = ",".join([
            "1.513530",
            "116.00700",
            "105.NVDA", "105.MSFT", "105.AMZN", "105.GOOGL", "105.INTC", "106.TSM",
            "100.SPX", "100.NDX", "100.UDI",
            "119.USDJPY", "133.USDCNH",
            "102.CL00Y", "101.GC00Y", "107.GLD",
            "171.US10Y", "171.US2Y"
        ])
        u = f"https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&invt=2&fields=f12,f14,f2,f3,f18&secids={secids}"
        data = http_get_json(u, timeout=10)
        diff = (data.get("data") or {}).get("diff") or []
        if not diff:
            raise ValueError("empty global batch")

        macro_map = {
            "SPX": ("sp500", 2),
            "NDX": ("nasdaq", 2),
            "UDI": ("dxy", 2),
            "USDJPY": ("usdjpy", 2),
            "USDCNH": ("usdcnh", 4),
            "CL00Y": ("wti", 2),
            "GLD": ("gldPrice", 2),
            "US10Y": ("dgs10", 2),
            "US2Y": ("ust2y", 2),
        }
        tech_code_map = {
            "NVDA": "NVDA",
            "00700": "00700.HK",
            "MSFT": "MSFT",
            "AMZN": "AMZN",
            "GOOGL": "GOOGL",
            "TSM": "TSM",
            "INTC": "INTC",
        }
        m_hits = 0
        t_hits = 0
        etf_hit = False
        mmdd = trade_date[5:]

        for item in diff:
            code = str(item.get("f12", ""))
            price = item.get("f2")
            prev = item.get("f18")
            if not isinstance(price, (int, float)) or price <= 0:
                continue
            prev_f = float(prev) if isinstance(prev, (int, float)) and prev > 0 else float(price)

            if code in macro_map:
                field, decs = macro_map[code]
                snap["macro"][field] = round(float(price), decs)
                m_hits += 1
            elif code == "GC00Y":
                # Keep COMEX gold futures as gold reference if Coinbase PAXG isn't fetched
                snap["macro"].setdefault("comexGold", round(float(price), 2))
            elif code == "513530":
                snap["etf513530"] = {
                    "price": round(float(price), 3),
                    "prevClose": round(prev_f, 3),
                    "tradeDate": trade_date
                }
                etf_hit = True
            elif code in tech_code_map:
                sym = tech_code_map[code]
                prev_entry = snap["techUpdates"].get(sym) or {}
                append_pts = list(prev_entry.get("appendHistory") or [])
                p_round = round(float(price), 2)
                if append_pts and append_pts[-1][0] == mmdd:
                    append_pts[-1][1] = p_round
                else:
                    append_pts.append([mmdd, p_round])
                snap["techUpdates"][sym] = {
                    "close": p_round,
                    "prevClose": round(prev_f, 2),
                    "snapDate": f"自动同步 ({trade_date})",
                    "appendHistory": append_pts[-15:]
                }
                t_hits += 1

        if m_hits >= 5:
            ok.append(f"全球宏观/美债({m_hits}/9)")
        else:
            failed.append("全球宏观/美债")
        if t_hits >= 5:
            ok.append(f"核心科技7龙头({t_hits}/7)")
        else:
            failed.append("核心科技7龙头")
        if etf_hit:
            ok.append("513530ETF")
        else:
            failed.append("513530ETF")
    except Exception:
        failed.append("东财全球与科技批量盘口")


def fetch_cboe_vix(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    """Cboe 官方 VIX 每日历史收盘 CSV"""
    try:
        text = http_get_text("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv", timeout=10)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("DATE")]
        if not lines:
            raise ValueError("empty vix csv")
        parsed: list[dict[str, Any]] = []
        for ln in lines[-20:]:
            parts = ln.split(",")
            if len(parts) >= 5:
                # Format MM/DD/YYYY,OPEN,HIGH,LOW,CLOSE
                m_d_y = parts[0].split("/")
                if len(m_d_y) == 3:
                    d_lbl = f"{m_d_y[0].zfill(2)}/{m_d_y[1].zfill(2)}"
                    v_close = round(float(parts[4]), 2)
                    parsed.append({"d": d_lbl, "v": v_close})
        if parsed:
            snap["macro"]["vix"] = parsed[-1]["v"]
            snap["vixSeries"] = parsed[-14:]
            ok.append(f"Cboe VIX({parsed[-1]['v']})")
        else:
            failed.append("Cboe VIX")
    except Exception:
        failed.append("Cboe VIX")


def fetch_coinbase_crypto_gold(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    hits = []
    for pair, field, decs in [("BTC-USD", "btcPrice", 0), ("ETH-USD", "ethPrice", 0), ("PAXG-USD", "goldPrice", 2)]:
        try:
            d = http_get_json(f"https://api.coinbase.com/v2/prices/{pair}/spot", timeout=8)
            val = float(d["data"]["amount"])
            if val > 100:
                snap["macro"][field] = int(round(val)) if decs == 0 else round(val, decs)
                hits.append(pair.split("-")[0])
        except Exception:
            pass
    if hits:
        ok.append("Coinbase(" + "/".join(hits) + ")")
    else:
        failed.append("Coinbase")


def fetch_ocmacro_fed_hawk(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    try:
        d = http_get_json("https://ocmacro.com/data/fed-hawk-dove.json", timeout=10)
        latest = d.get("latest") or {}
        idx = latest.get("index")
        if isinstance(idx, (int, float)):
            snap["macro"]["fedHawk"] = round(float(idx), 2)
            if latest.get("date"):
                snap["macro"]["fedDate"] = str(latest["date"])
            if isinstance(latest.get("dispersion"), (int, float)):
                snap["macro"]["fedDispersion"] = round(float(latest["dispersion"]), 2)
            if isinstance(latest.get("changeSinceLastMeeting"), (int, float)):
                snap["macro"]["fedDelta"] = round(float(latest["changeSinceLastMeeting"]), 2)
            ok.append(f"宏观边际鹰鸽({snap['macro']['fedDate']})")
            return
        failed.append("宏观边际鹰鸽")
    except Exception:
        failed.append("宏观边际鹰鸽")


def fetch_polymarket_fomc(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    updated = 0
    for mt in snap["polyMeetings"]:
        slug = mt.get("slug")
        if not slug:
            continue
        try:
            arr = http_get_json(f"https://gamma-api.polymarket.com/events?slug={slug}", timeout=10)
            if not isinstance(arr, list) or not arr:
                continue
            ev = arr[0]
            vol = ev.get("volume")
            if isinstance(vol, (int, float)) and vol > 0:
                mt["vol"] = f"${int(round(vol)):,}"
            for mk in ev.get("markets") or []:
                title = str(mk.get("groupItemTitle") or mk.get("question") or "").lower()
                op = mk.get("outcomePrices")
                if isinstance(op, str):
                    op = json.loads(op)
                if not isinstance(op, list) or not op:
                    continue
                prob = float(op[0]) * 100.0
                p_int = max(0, min(100, int(round(prob))))
                if "50" in title and ("decrease" in title or "cut" in title):
                    mt["cut50"] = p_int
                elif "25" in title and ("decrease" in title or "cut" in title):
                    mt["cut25"] = round(prob, 1) if prob < 1 else p_int
                    mt["cut25Label"] = "<1%" if prob < 1 else f"{p_int}%"
                elif "no change" in title:
                    mt["hold"] = p_int
                elif "25" in title and ("increase" in title or "hike" in title):
                    mt["hike25"] = p_int
                elif "50" in title and ("increase" in title or "hike" in title):
                    mt["hike50"] = p_int

            if mt["hike25"] >= mt["hold"] and mt["hike25"] >= mt["cut25"]:
                mt["lead"] = f"加息 25bp ({mt['hike25']}%)"
                mt["leadCls"] = "badge-red"
            elif mt["cut25"] > mt["hold"]:
                mt["lead"] = f"降息 25bp ({mt['cut25']}%)"
                mt["leadCls"] = "badge-green"
            else:
                mt["lead"] = f"维持不变 ({mt['hold']}%)"
                mt["leadCls"] = "badge-amber"
            updated += 1
        except Exception:
            pass
        time.sleep(0.15)
    if updated > 0:
        ok.append(f"Polymarket({updated}/4会议)")
    else:
        failed.append("Polymarket")


def fetch_sina_hk_fx_and_futures(
    snap: dict[str, Any], ok: list[str], failed: list[str], trade_date: str
) -> None:
    """Fetch live USD/HKD, HSI spot, HSI main futures (high/low water basis), and Tencent backup quote."""
    fx_ok = False
    basis_ok = False
    try:
        raw = http_get_text(
            "https://hq.sinajs.cn/list=hf_HSI,rt_hkHSI,fx_susdhkd,rt_hk00700",
            headers={"Referer": "https://finance.sina.com.cn/"},
            timeout=10,
        )
        kv: dict[str, list[str]] = {}
        for line in raw.splitlines():
            m = re.match(r'^var\s+hq_str_(\w+)="(.*)";?$', line.strip())
            if m and m.group(2):
                kv[m.group(1)] = m.group(2).split(",")

        # 1. USD/HKD FX
        fx = kv.get("fx_susdhkd") or []
        if len(fx) >= 9:
            cur = float(fx[1] or 0)
            prev = float(fx[3] or fx[5] or cur)
            if 7.65 < cur < 7.95:
                snap["macro"]["usdhkd"] = round(cur, 4)
                if 7.65 < prev < 7.95:
                    snap["macro"]["usdhkdPrev"] = round(prev, 4)
                    snap["macro"]["usdhkdChgPips"] = int(round((cur - prev) * 10000))
                fx_ok = True

        # 2. HSI Spot & HSI Main Futures -> Basis (High Water / Low Water)
        spot_arr = kv.get("rt_hkHSI") or []
        fut_arr = kv.get("hf_HSI") or []
        spot_px = float(spot_arr[6]) if len(spot_arr) > 6 and spot_arr[6] else 0.0
        spot_chg = float(spot_arr[8]) if len(spot_arr) > 8 and spot_arr[8] else 0.0
        fut_px = float(fut_arr[0]) if len(fut_arr) > 0 and fut_arr[0] else 0.0
        fut_oi = int(float(fut_arr[14])) if len(fut_arr) > 14 and fut_arr[14] else 0
        if spot_px > 5000 and fut_px > 5000:
            basis = round(fut_px - spot_px, 1)
            basis_pct = round((basis / spot_px) * 100.0, 2)
            snap["macro"]["hsiSpot"] = round(spot_px, 2)
            snap["macro"]["hsiSpotChgPct"] = round(spot_chg, 2)
            snap["macro"]["hsiFuture"] = round(fut_px, 2)
            snap["macro"]["hsiBasis"] = basis
            snap["macro"]["hsiBasisPct"] = basis_pct
            if fut_oi > 0:
                snap["macro"]["hsiFutOi"] = fut_oi
            basis_ok = True

        # 3. Backup Tencent 00700.HK quote whenever Eastmoney tech batch failed or was stale
        tc = kv.get("rt_hk00700") or []
        if len(tc) > 6 and tc[6] and tc[3]:
            tc_close = float(tc[6])
            tc_prev = float(tc[3])
            em_tech_ok = any(x.startswith("核心科技7龙头") for x in ok)
            if tc_close > 50 and not em_tech_ok:
                snap.setdefault("techUpdates", {})["00700.HK"] = {
                    "close": round(tc_close, 2),
                    "prevClose": round(tc_prev, 2),
                    "snapDate": f"新浪同步 ({trade_date})",
                    "appendHistory": [[trade_date[5:], round(tc_close, 2)]],
                }
    except Exception:
        pass

    # Fallback USD/HKD via Open Exchange Rates if Sina FX failed
    if not fx_ok:
        try:
            er = http_get_json("https://open.er-api.com/v6/latest/USD", timeout=10)
            hkd = float((er.get("rates") or {}).get("HKD") or 0)
            if 7.65 < hkd < 7.95:
                prev = float(snap["macro"].get("usdhkd") or hkd)
                snap["macro"]["usdhkd"] = round(hkd, 4)
                snap["macro"]["usdhkdPrev"] = round(prev, 4)
                snap["macro"]["usdhkdChgPips"] = int(round((hkd - prev) * 10000))
                fx_ok = True
        except Exception:
            pass

    if fx_ok and basis_ok:
        b = snap["macro"]["hsiBasis"]
        ok.append(f"港元({snap['macro']['usdhkd']:.4f})+恒指期指({b:+.0f}点)")
    elif fx_ok:
        ok.append(f"港元汇率({snap['macro']['usdhkd']:.4f})")
        failed.append("恒指期指基差")
    elif basis_ok:
        ok.append(f"恒指期指({snap['macro']['hsiBasis']:+.0f}点)")
        failed.append("港元汇率")
    else:
        failed.append("港元与恒指期指")


def fetch_eastmoney_southbound(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    """Fetch official Southbound Stock Connect (SH+SZ) daily net buy/sell and 10-day series (亿港元)."""
    try:
        u = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get"
            "?reportName=RPT_MUTUAL_DEAL_HISTORY"
            "&columns=TRADE_DATE,MUTUAL_TYPE,NET_DEAL_AMT,BUY_AMT,SELL_AMT"
            "&filter=(MUTUAL_TYPE%20in%20(%22002%22,%22004%22))"
            "&pageSize=26&sortColumns=TRADE_DATE&sortTypes=-1"
        )
        payload = http_get_json(u, timeout=12)
        rows = (payload.get("result") or {}).get("data") or []
        by_dt: dict[str, float] = {}
        for r in rows:
            dt_str = str(r.get("TRADE_DATE", ""))[:10]
            amt = r.get("NET_DEAL_AMT")
            if dt_str and isinstance(amt, (int, float)):
                # Eastmoney NET_DEAL_AMT is in 百万港元 -> divide by 100 for 亿港元
                by_dt[dt_str] = by_dt.get(dt_str, 0.0) + float(amt) / 100.0
        dates = sorted(by_dt.keys())[-10:]
        if not dates:
            raise ValueError("empty southbound history")
        series = [{"d": d[5:], "v": round(by_dt[d], 2)} for d in dates]
        latest_dt = dates[-1]
        latest_net = round(by_dt[latest_dt], 2)
        sum5 = round(sum(by_dt[d] for d in dates[-5:]), 2)
        sum10 = round(sum(by_dt[d] for d in dates), 2)

        snap["macro"]["southboundNet"] = latest_net
        snap["macro"]["southbound5d"] = sum5
        snap["macro"]["southbound10d"] = sum10
        snap["macro"]["southboundDate"] = latest_dt
        snap.setdefault("hkFlow", {})["southboundSeries"] = series
        ok.append(f"南向资金({latest_dt[5:]} {latest_net:+.1f}亿)")
    except Exception:
        failed.append("南向资金")


def fetch_hkex_short_selling(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    """Fetch official HKEX Daily Quotations short-selling turnover ratio (Main Board & 700 TENCENT)."""
    today_hk = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    for offset in range(0, 7):
        d = today_hk - dt.timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        url = f"https://www.hkex.com.hk/eng/stat/smstat/dayquot/d{d.strftime('%y%m%d')}e.htm"
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": UA, "Accept-Encoding": "gzip"},
            )
            with urllib.request.urlopen(req, timeout=16) as resp:
                raw_bytes = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw_bytes = gzip.decompress(raw_bytes)
            txt = raw_bytes.decode("latin1", errors="ignore")
            pos = txt.find('name = "short_selling"')
            if pos < 0:
                pos = txt.find("SHORT SELLING TURNOVER - DAILY REPORT")
            if pos < 0:
                continue
            section = txt[pos:]
            end_pos = section.find("PREVIOUS DAY'S ADJUSTED SHORT SELLING")
            if end_pos > 0:
                section = section[:end_pos]

            # Parse All Designated Securities (C) short selling value & Total market turnover
            c_idx = section.find("(C) Short Selling of all Designated Securities")
            c_block = section[c_idx:] if c_idx >= 0 else section
            m_ss = re.search(r"Short Selling Turnover Total Value \(\$\)\s*:\s*HKD\s+([\d,]+)", c_block)
            m_tot = re.search(r"Total market turnover\s*:\s*HKD\s+([\d,]+)", c_block)
            if not (m_ss and m_tot):
                continue
            ss_val = float(m_ss.group(1).replace(",", ""))
            tot_val = float(m_tot.group(1).replace(",", ""))
            if tot_val <= 0:
                continue
            mkt_ratio = round((ss_val / tot_val) * 100.0, 2)
            snap["macro"]["hkShortRatio"] = mkt_ratio
            snap["macro"]["hkShortDate"] = d.isoformat()
            snap["macro"]["hkTurnoverYi"] = round(tot_val / 1e8, 1)

            # Parse 700 TENCENT exact short selling turnover & total turnover
            m_tc = re.search(
                r"^\s*700\s+TENCENT\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)",
                section,
                re.MULTILINE,
            )
            if m_tc:
                tc_ss = float(m_tc.group(2).replace(",", ""))
                tc_tot = float(m_tc.group(4).replace(",", ""))
                if tc_tot > 0:
                    snap["macro"]["tencentShortRatio"] = round((tc_ss / tc_tot) * 100.0, 2)
                    snap["macro"]["tencentShortAmtYi"] = round(tc_ss / 1e8, 2)

            ok.append(f"港交所沽空({d.strftime('%m-%d')} {mkt_ratio:.1f}%)")
            return
        except Exception:
            continue
    failed.append("港交所沽空")


def fetch_eastmoney_margin_balance(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    """Eastmoney RPTA_RZRQ_LSHJ -> A-share two-market margin balance (万亿元)."""
    try:
        url = (
            "https://datacenter-web.eastmoney.com/api/data/v1/get?"
            "reportName=RPTA_RZRQ_LSHJ&columns=DIM_DATE,RZYE,RQYE,RZRQYE&"
            "pageNumber=1&pageSize=3&sortTypes=-1&sortColumns=DIM_DATE"
        )
        data = http_get_json(url, headers={"Referer": "https://data.eastmoney.com/"}, timeout=12)
        rows = (data.get("result") or {}).get("data") or []
        if not rows:
            raise ValueError("empty margin balance rows")
        row = rows[0]
        raw_val = row.get("RZRQYE") or row.get("RZYE")
        if raw_val is None or float(raw_val) <= 0:
            raise ValueError("invalid RZRQYE value")
        bal_tril = round(float(raw_val) / 1e12, 2)
        dt_str = str(row.get("DIM_DATE") or "")[:10]
        snap["ashare"]["metrics"]["marginBalTrillion"] = bal_tril
        if dt_str:
            snap["ashare"]["metrics"]["marginDate"] = dt_str
        ok.append(f"东财两融({dt_str[5:] if len(dt_str)>=10 else '最新'} {bal_tril:.2f}万亿)")
    except Exception as e:
        failed.append(f"东财两融({type(e).__name__})")


def fetch_treasury_t10yie(snap: dict[str, Any], ok: list[str], failed: list[str]) -> None:
    """US Dept of the Treasury official Nominal & Real 10Y yield CSVs -> exact T10YIE breakeven inflation."""
    now_year = dt.datetime.now(dt.timezone.utc).year
    for yr in (now_year, now_year - 1):
        try:
            url_real = (
                f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                f"daily-treasury-rates.csv/{yr}/all?type=daily_treasury_real_yield_curve&"
                f"field_tdr_date_value={yr}&page&_format=csv"
            )
            url_nom = (
                f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                f"daily-treasury-rates.csv/{yr}/all?type=daily_treasury_yield_curve&"
                f"field_tdr_date_value={yr}&page&_format=csv"
            )
            real_lines = [ln.strip() for ln in http_get_text(url_real, timeout=12).splitlines() if ln.strip()]
            nom_lines = [ln.strip() for ln in http_get_text(url_nom, timeout=12).splitlines() if ln.strip()]
            if len(real_lines) < 2 or len(nom_lines) < 2:
                continue

            real_hdr = [c.strip().strip('"').upper() for c in real_lines[0].split(",")]
            nom_hdr = [c.strip().strip('"').upper() for c in nom_lines[0].split(",")]
            r10_idx = real_hdr.index("10 YR")
            n10_idx = nom_hdr.index("10 YR")

            real_map: dict[str, float] = {}
            for ln in real_lines[1:10]:
                parts = [p.strip().strip('"') for p in ln.split(",")]
                if len(parts) > r10_idx and parts[r10_idx]:
                    real_map[parts[0]] = float(parts[r10_idx])

            matched_date = ""
            t10yie_val = None
            nom10_val = None
            for ln in nom_lines[1:10]:
                parts = [p.strip().strip('"') for p in ln.split(",")]
                if len(parts) > n10_idx and parts[n10_idx] and parts[0] in real_map:
                    matched_date = parts[0]
                    nom10_val = float(parts[n10_idx])
                    t10yie_val = round(nom10_val - real_map[parts[0]], 2)
                    break

            if t10yie_val is not None and 0.5 <= t10yie_val <= 5.0:
                snap["macro"]["t10yie"] = t10yie_val
                if matched_date:
                    snap["macro"]["t10yieDate"] = matched_date
                # Also backfill dgs10 if global macro batch missed it
                if nom10_val and not any(x.startswith("全球宏观") for x in ok):
                    snap["macro"]["dgs10"] = round(nom10_val, 2)
                ok.append(f"美财政部T10YIE({matched_date[:5]} {t10yie_val:.2f}%)")
                return
        except Exception:
            continue
    failed.append("美财政部T10YIE")


def apply_manual_overrides(
    snap: dict[str, Any],
    override_raw: str,
    named_overrides: dict[str, str] | None = None,
) -> list[str]:
    applied: list[str] = []
    # 1. Apply named form inputs first (gracefully ignore blank strings)
    macro_named_keys = {"dli", "lgfv3yAA", "bankPerp5y", "t10yie", "spread1Y1Y"}
    ashare_named_keys = {"marginBalTrillion"}
    if named_overrides:
        for k, raw_v in named_overrides.items():
            if raw_v is None or not str(raw_v).strip():
                continue
            try:
                val = float(str(raw_v).strip())
            except ValueError:
                print(f"[WARN] Ignore non-numeric override {k}={raw_v!r}", file=sys.stderr)
                continue
            if k in macro_named_keys:
                snap["macro"][k] = int(round(val)) if k in {"dli", "spread1Y1Y"} else round(val, 4)
                applied.append(k)
            elif k in ashare_named_keys:
                snap["ashare"]["metrics"][k] = round(val, 4)
                applied.append(k)

    # 2. Apply optional batch override_json
    if override_raw and override_raw.strip():
        overrides = json.loads(override_raw)
        if not isinstance(overrides, dict):
            raise ValueError("override_json must be a JSON object")
        for k, v in overrides.items():
            if k in snap["macro"] and isinstance(v, (int, float, str)):
                snap["macro"][k] = v
                if k not in applied:
                    applied.append(k)
            elif (k in snap["ashare"]["metrics"] or k in ashare_named_keys) and isinstance(v, (int, float)):
                snap["ashare"]["metrics"][k] = v
                if k not in applied:
                    applied.append(k)
    return applied


def main() -> int:
    parser = argparse.ArgumentParser(description="Update CIO Cross-Asset Investment Command Deck snapshot")
    parser.add_argument("--override-json", default="", help="Optional JSON object overriding macro/A-share fields")
    parser.add_argument("--dli", default="", help="Optional override for USD Liquidity Index (0-100)")
    parser.add_argument("--lgfv3y-aa", default="", help="Optional override for 3Y AA LGFV yield (%%)")
    parser.add_argument("--bank-perp-5y", default="", help="Optional override for 5Y Big-Bank Tier2/Perp yield (%%)")
    parser.add_argument("--t10yie", default="", help="Optional override for 10Y Breakeven Inflation (%%)")
    parser.add_argument("--spread-1y1y", default="", help="Optional override for 1Y1Y OIS - EFFR spread (bp)")
    parser.add_argument("--margin-bal", default="", help="Optional override for A-Share Margin Balance (trillion CNY)")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SNAPSHOT_PATH.exists():
        try:
            snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        except Exception:
            snap = json.loads(json.dumps(DEFAULT_SNAPSHOT))
    else:
        snap = json.loads(json.dumps(DEFAULT_SNAPSHOT))

    for k, v in DEFAULT_SNAPSHOT.items():
        if k not in snap:
            snap[k] = json.loads(json.dumps(v))
    # Backfill newly added macro & hkFlow keys into existing snapshot files
    for mk, mv in DEFAULT_SNAPSHOT["macro"].items():
        if mk not in snap["macro"]:
            snap["macro"][mk] = mv
    if not snap.get("hkFlow", {}).get("unlockMonthly"):
        snap.setdefault("hkFlow", {})["unlockMonthly"] = json.loads(json.dumps(HK_UNLOCK_48M))
    if not snap.get("hkFlow", {}).get("southboundSeries"):
        snap.setdefault("hkFlow", {})["southboundSeries"] = json.loads(json.dumps(DEFAULT_SNAPSHOT["hkFlow"]["southboundSeries"]))
    if not snap.get("ashare", {}).get("groundVol"):
        snap.setdefault("ashare", {})["groundVol"] = json.loads(json.dumps(DEFAULT_SNAPSHOT["ashare"]["groundVol"]))

    now_utc = dt.datetime.now(dt.timezone.utc)
    now_cst = now_utc.astimezone(dt.timezone(dt.timedelta(hours=8)))
    cst_str = now_cst.strftime("%Y-%m-%d %H:%M CST")
    trade_date = now_cst.strftime("%Y-%m-%d")

    ok: list[str] = []
    failed: list[str] = []

    fetch_cfets_cgb(snap, ok, failed)
    fetch_eastmoney_ashare_and_ah(snap, ok, failed)
    fetch_ashare_ma250_and_ground_vol(snap, ok, failed, now_cst)
    fetch_eastmoney_global_and_tech(snap, ok, failed, trade_date)
    fetch_cboe_vix(snap, ok, failed)
    fetch_coinbase_crypto_gold(snap, ok, failed)
    fetch_ocmacro_fed_hawk(snap, ok, failed)
    fetch_polymarket_fomc(snap, ok, failed)
    fetch_sina_hk_fx_and_futures(snap, ok, failed, trade_date)
    fetch_eastmoney_southbound(snap, ok, failed)
    fetch_hkex_short_selling(snap, ok, failed)
    fetch_eastmoney_margin_balance(snap, ok, failed)
    fetch_treasury_t10yie(snap, ok, failed)

    named_overrides = {
        "dli": args.dli,
        "lgfv3yAA": args.lgfv3y_aa,
        "bankPerp5y": args.bank_perp_5y,
        "t10yie": args.t10yie,
        "spread1Y1Y": args.spread_1y1y,
        "marginBalTrillion": args.margin_bal,
    }
    applied_overrides = apply_manual_overrides(snap, args.override_json, named_overrides)
    if applied_overrides:
        ok.append("手动覆盖(" + ",".join(applied_overrides) + ")")

    # Recompute S&P500 & Nasdaq Forward P/E proportionally when index levels update
    if snap["macro"].get("sp500"):
        snap["macro"]["sp500FwdPe"] = round(float(snap["macro"]["sp500"]) / 423.2655, 2)
    if snap["macro"].get("nasdaq"):
        snap["macro"]["ndq100FwdPe"] = round(float(snap["macro"]["nasdaq"]) / 1346.0346, 2)

    snap["meta"] = {
        "updatedAtUtc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updatedAtCst": cst_str,
        "tradeDate": trade_date,
        "sourcesOk": ok,
        "sourcesFailed": failed,
        "runner": "github-actions" if os.environ.get("GITHUB_ACTIONS") else "local"
    }
    snap["macro"]["timestampLabel"] = (
        f"云端自动快照：{cst_str}（{len(ok)} 组数据源正常）"
        if ok else snap["macro"].get("timestampLabel", "统一宏观基准：2026-12-21")
    )

    SNAPSHOT_PATH.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Updated {SNAPSHOT_PATH} at {cst_str}")
    print(f"  OK ({len(ok)}): {', '.join(ok) if ok else 'none'}")
    print(f"  FAILED ({len(failed)}): {', '.join(failed) if failed else 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
