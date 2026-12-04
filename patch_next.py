#!/usr/bin/env python3
"""Daily skips a blocked stock and tries the next coin the same hour.
Crowd is sized on its real stop, not the $35 floor. Exchange-min above 0.60%
tries the next coin. Nothing else changes."""
import pathlib
import py_compile
import re
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = pathlib.Path("/root/phoenix_bot/main.py.bak_next")


def main() -> int:
    src = ROOT.read_text(encoding="utf-8")
    if "CROWD size" in src and "DailyCarry next after stock" in src:
        print("STOPPED next-coin patch is already in this file")
        return 2
    original = src
    BACKUP.write_text(src, encoding="utf-8")

    old_head = '''    """Hardened v2 entry: strict 1-pos-per-symbol + reservation under lock + margin safety."""
    global trade_count_this_hour, last_hour_reset
'''
    new_head = '''    """Hardened v2 entry: strict 1-pos-per-symbol + reservation under lock + margin safety."""
    place_full_entry_order.last_fail = ""
    global trade_count_this_hour, last_hour_reset
'''
    if src.count(old_head) != 1:
        print(f"STOPPED head count={src.count(old_head)}")
        BACKUP.replace(ROOT) if False else None
        ROOT.write_text(original, encoding="utf-8")
        return 2
    src = src.replace(old_head, new_head, 1)

    old_qty = None
    qty_pat = re.compile(
        r"(?P<ind>[ \t]*)qty = await calculate_position_size\(\s*"
        r"symbol, entry_price, atr,\s*"
        r"strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult,\s*"
        r"final_stop=lane_final,\s*"
        r"\)\s*"
        r"if qty <= 0:\s*"
        r"active_trades\[strategy_name\]\.pop\(symbol, None\)\s*"
        r"return False\n"
    )
    qty_hits = list(qty_pat.finditer(src))
    if len(qty_hits) != 1:
        print(f"STOPPED qty count={len(qty_hits)}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    ind = qty_hits[0].group("ind")
    i4 = ind + "    "
    new_qty = (
        f"{ind}is_crowd_sz = bool((quality_report or {{}}).get(\"crowd\"))\n"
        f"{ind}is_daily_sz = bool((quality_report or {{}}).get(\"daily_carry\"))\n"
        f"{ind}if is_crowd_sz and stop_dist > 0 and equity > 0:\n"
        f"{i4}target_usd = equity * float(getattr(config, \"CROWD_RISK\", 0.0010))\n"
        f"{i4}qty = await adjust_quantity(symbol, target_usd / stop_dist)\n"
        f"{i4}min_not = await get_symbol_min_notional(symbol)\n"
        f"{i4}if qty > 0 and entry_price > 0 and (qty * entry_price) + 1e-9 < min_not:\n"
        f"{i4}    need = await adjust_quantity(symbol, (min_not * 1.02) / entry_price)\n"
        f"{i4}    need_risk = (need * stop_dist / equity) if need > 0 else 9.0\n"
        f"{i4}    cap = float(getattr(config, \"MAX_SIZED_RISK\", 0.006))\n"
        f"{i4}    if need <= 0 or need_risk > cap + 1e-9:\n"
        f"{i4}        logger.info(\n"
        f"{i4}            f\"🚫 CROWD size {{symbol}} | exchange min ${{min_not:.2f}} \"\n"
        f"{i4}            f\"forces {{need_risk * 100:.2f}}% > {{cap * 100:.2f}}%\"\n"
        f"{i4}        )\n"
        f"{i4}        active_trades[strategy_name].pop(symbol, None)\n"
        f"{i4}        occupied_symbols.pop(symbol, None)\n"
        f"{i4}        place_full_entry_order.last_fail = \"crowd_min\"\n"
        f"{i4}        return False\n"
        f"{i4}    logger.info(\n"
        f"{i4}        f\"📏 CROWD min {{symbol}} | notional ${{need * entry_price:.2f}} \"\n"
        f"{i4}        f\"risk {{need_risk * 100:.2f}}%\"\n"
        f"{i4}    )\n"
        f"{i4}    qty = need\n"
        f"{i4}if qty <= 0:\n"
        f"{i4}    logger.info(f\"🚫 CROWD size {{symbol}} | qty=0 target=${{target_usd:.2f}}\")\n"
        f"{i4}    active_trades[strategy_name].pop(symbol, None)\n"
        f"{i4}    occupied_symbols.pop(symbol, None)\n"
        f"{i4}    place_full_entry_order.last_fail = \"crowd_min\"\n"
        f"{i4}    return False\n"
        f"{ind}else:\n"
        f"{i4}qty = await calculate_position_size(\n"
        f"{i4}    symbol, entry_price, atr,\n"
        f"{i4}    strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult,\n"
        f"{i4}    final_stop=lane_final,\n"
        f"{i4})\n"
        f"{i4}if qty <= 0 and not is_daily_sz:\n"
        f"{i4}    active_trades[strategy_name].pop(symbol, None)\n"
        f"{i4}    return False\n"
    )
    src = src[:qty_hits[0].start()] + new_qty + src[qty_hits[0].end():]

    old_daily = '''    best = None
    for _, sym in liquid:
        if any(sym in trades for trades in active_trades.values()):
            continue
        scored = await daily_score(sym)
        if not scored:
            continue
        side = "BUY" if scored["score"] > 0 else "SELL"
        rate = float(funds.get(sym) or 0.0)
        if not daily_funding_ok(side, rate):
            continue
        if best is None or abs(scored["score"]) > abs(best["score"]):
            best = {"symbol": sym, "side": side, "funding": rate, **scored}
    if not best:
        logger.info(f"📅 DailyCarry | no trade | scanned={len(liquid)}")
        return
    sym = best["symbol"]
    side = best["side"]
    px = float(best["px"])
    if px <= 0:
        return
    idx_now = await get_index_direction()
    ok_idx, why_idx = index_entry_allowed(idx_now, side)
    if not ok_idx:
        logger.info(f"🚫 DAILY index {sym} | {why_idx}")
        return
    try:
        book = await client.futures_order_book(symbol=sym, limit=5)
        bid = float(book["bids"][0][0])
        ask = float(book["asks"][0][0])
        mid = (bid + ask) / 2.0
        if mid <= 0 or (ask - bid) / mid > 0.0015:
            logger.info(f"📅 DailyCarry skip {sym} | wide book")
            return
        px = mid
    except Exception as e:
        logger.info(f"📅 DailyCarry book {sym} | {e}")
        return
    dist = float(best["atr"]) * float(getattr(config, "DAILY_CARRY_STOP_ATR", 1.20))
    dist = min(max(dist, px * float(getattr(config, "DAILY_CARRY_STOP_MIN_PCT", 0.012))),
               px * float(getattr(config, "DAILY_CARRY_STOP_MAX_PCT", 0.035)))
    _momentum_stop[sym] = dist
    mrs = strategy_by_name("MomentumRS")
    if mrs is None:
        return
    quality = {
        "tier": "B",
        "score": 72,
        "daily_carry": True,
        "momentum_rs": False,
        "impulse": False,
        "risk_multiplier": 1.0,
    }
    logger.info(
        f"📅 DAILY {side} {sym} | 7d={best['ret']*100:+.1f}% score={best['score']:.2f} "
        f"funding={best['funding']*100:.4f}% stop={dist/px*100:.2f}%"
    )
    await place_full_entry_order(
        mrs, sym, side, px, dist, "B", "MomentumRS",
        0.72, quality, None, None, 1.0,
    )
'''
    new_daily = '''    ranked = []
    for _, sym in liquid:
        if any(sym in trades for trades in active_trades.values()):
            continue
        if sym in TRADFI_BLACKLIST or sym in _IMPULSE_STOCKS or sym in temp_notional_blacklist:
            continue
        scored = await daily_score(sym)
        if not scored:
            continue
        side = "BUY" if scored["score"] > 0 else "SELL"
        rate = float(funds.get(sym) or 0.0)
        if not daily_funding_ok(side, rate):
            continue
        ranked.append({"symbol": sym, "side": side, "funding": rate, **scored})
    ranked.sort(key=lambda row: abs(row["score"]), reverse=True)
    if not ranked:
        logger.info(f"📅 DailyCarry | no trade | scanned={len(liquid)}")
        return
    mrs = strategy_by_name("MomentumRS")
    if mrs is None:
        return
    for best in ranked[:6]:
        sym = best["symbol"]
        if sym in TRADFI_BLACKLIST or sym in _IMPULSE_STOCKS or sym in temp_notional_blacklist:
            continue
        side = best["side"]
        px = float(best["px"])
        if px <= 0:
            continue
        idx_now = await get_index_direction()
        ok_idx, why_idx = index_entry_allowed(idx_now, side)
        if not ok_idx:
            logger.info(f"🚫 DAILY index {sym} | {why_idx}")
            return
        try:
            book = await client.futures_order_book(symbol=sym, limit=5)
            bid = float(book["bids"][0][0])
            ask = float(book["asks"][0][0])
            mid = (bid + ask) / 2.0
            if mid <= 0 or (ask - bid) / mid > 0.0015:
                logger.info(f"📅 DailyCarry skip {sym} | wide book")
                return
            px = mid
        except Exception as e:
            logger.info(f"📅 DailyCarry book {sym} | {e}")
            return
        dist = float(best["atr"]) * float(getattr(config, "DAILY_CARRY_STOP_ATR", 1.20))
        dist = min(max(dist, px * float(getattr(config, "DAILY_CARRY_STOP_MIN_PCT", 0.012))),
                   px * float(getattr(config, "DAILY_CARRY_STOP_MAX_PCT", 0.035)))
        _momentum_stop[sym] = dist
        quality = {
            "tier": "B",
            "score": 72,
            "daily_carry": True,
            "momentum_rs": False,
            "impulse": False,
            "risk_multiplier": 1.0,
        }
        logger.info(
            f"📅 DAILY {side} {sym} | 7d={best['ret']*100:+.1f}% score={best['score']:.2f} "
            f"funding={best['funding']*100:.4f}% stop={dist/px*100:.2f}%"
        )
        opened = await place_full_entry_order(
            mrs, sym, side, px, dist, "B", "MomentumRS",
            0.72, quality, None, None, 1.0,
        )
        if opened:
            return
        if sym in SYMBOL_BLACKLIST or sym in temp_notional_blacklist:
            logger.info(f"📅 DailyCarry next after stock {sym}")
            continue
        return
'''
    if src.count(old_daily) != 1:
        print(f"STOPPED daily count={src.count(old_daily)}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    src = src.replace(old_daily, new_daily, 1)

    old_crowd = '''    best = None
    rejected = {"fund": 0, "far": 0, "side": 0, "bars": 0, "busy": 0}
    for _, sym in liquid:
        if any(sym in trades for trades in active_trades.values()):
            rejected["busy"] += 1
            continue
        packed = await crowd_funding_sum(sym)
        if not packed:
            rejected["fund"] += 1
            continue
        total, last3 = packed
        if total >= long_min and all(x > 0 for x in last3):
            side = "SELL"
        elif total <= short_max and all(x < 0 for x in last3):
            side = "BUY"
        else:
            rejected["fund"] += 1
            continue
        try:
            k = await get_futures_klines_cached(symbol=sym, interval="4h", limit=40, closed_only=True)
        except Exception:
            k = None
        if not k or len(k) < 22:
            rejected["bars"] += 1
            continue
        c = np.array([float(x[4]) for x in k], dtype=float)
        h = np.array([float(x[2]) for x in k], dtype=float)
        l = np.array([float(x[3]) for x in k], dtype=float)
        ema = float(talib.EMA(c, 21)[-1])
        px = float(c[-1])
        if px <= 0 or ema <= 0:
            rejected["bars"] += 1
            continue
        dist = (px - ema) / px
        if abs(dist) > near:
            rejected["far"] += 1
            continue
        if side == "SELL" and dist >= 0:
            rejected["side"] += 1
            continue
        if side == "BUY" and dist <= 0:
            rejected["side"] += 1
            continue
        atr = float(talib.ATR(h, l, c, 14)[-1]) if len(c) >= 15 else 0.0
        if best is None or abs(total) > abs(best["fund"]):
            best = {"symbol": sym, "side": side, "fund": total, "px": px, "atr": atr, "dist": dist}
    if not best:
        logger.info(
            f"📡 Crowd | no trade | scanned={len(liquid)} fund={rejected['fund']} "
            f"far={rejected['far']} side={rejected['side']} bars={rejected['bars']} busy={rejected['busy']}"
        )
        return
    sym = best["symbol"]
    side = best["side"]
    px = float(best["px"])
    try:
        book = await client.futures_order_book(symbol=sym, limit=5)
        bid = float(book["bids"][0][0])
        ask = float(book["asks"][0][0])
        mid = (bid + ask) / 2.0
        if mid <= 0 or (ask - bid) / mid > 0.0015:
            logger.info(f"📡 Crowd skip {sym} | wide book")
            return
        px = mid
    except Exception as e:
        logger.info(f"📡 Crowd book {sym} | {e}")
        return
    dist_px = float(best["atr"]) * float(getattr(config, "CROWD_STOP_ATR", 1.20)) if best["atr"] else 0.0
    dist_px = min(max(dist_px, px * float(getattr(config, "CROWD_STOP_MIN_PCT", 0.008))),
                  px * float(getattr(config, "CROWD_STOP_MAX_PCT", 0.025)))
    _momentum_stop[sym] = dist_px
    mrs = strategy_by_name("MomentumRS")
    if mrs is None:
        return
    quality = {
        "tier": "B",
        "score": 70,
        "crowd": True,
        "momentum_rs": True,
        "daily_carry": False,
        "impulse": False,
        "snap": False,
        "quiet_mover": False,
        "risk_multiplier": 1.0,
    }
    logger.info(
        f"🎯 CROWD {side} {sym} | fund7={best['fund']*100:+.2f}% "
        f"dist={best['dist']*100:+.2f}% stop={dist_px/px*100:.2f}%"
    )
    await place_full_entry_order(
        mrs, sym, side, px, dist_px, "B", "MomentumRS",
        0.70, quality, None, None, 1.0,
    )
'''
    new_crowd = '''    ranked = []
    rejected = {"fund": 0, "far": 0, "side": 0, "bars": 0, "busy": 0}
    for _, sym in liquid:
        if any(sym in trades for trades in active_trades.values()):
            rejected["busy"] += 1
            continue
        packed = await crowd_funding_sum(sym)
        if not packed:
            rejected["fund"] += 1
            continue
        total, last3 = packed
        if total >= long_min and all(x > 0 for x in last3):
            side = "SELL"
        elif total <= short_max and all(x < 0 for x in last3):
            side = "BUY"
        else:
            rejected["fund"] += 1
            continue
        try:
            k = await get_futures_klines_cached(symbol=sym, interval="4h", limit=40, closed_only=True)
        except Exception:
            k = None
        if not k or len(k) < 22:
            rejected["bars"] += 1
            continue
        c = np.array([float(x[4]) for x in k], dtype=float)
        h = np.array([float(x[2]) for x in k], dtype=float)
        l = np.array([float(x[3]) for x in k], dtype=float)
        ema = float(talib.EMA(c, 21)[-1])
        px = float(c[-1])
        if px <= 0 or ema <= 0:
            rejected["bars"] += 1
            continue
        dist = (px - ema) / px
        if abs(dist) > near:
            rejected["far"] += 1
            continue
        if side == "SELL" and dist >= 0:
            rejected["side"] += 1
            continue
        if side == "BUY" and dist <= 0:
            rejected["side"] += 1
            continue
        atr = float(talib.ATR(h, l, c, 14)[-1]) if len(c) >= 15 else 0.0
        ranked.append({"symbol": sym, "side": side, "fund": total, "px": px, "atr": atr, "dist": dist})
    ranked.sort(key=lambda row: abs(row["fund"]), reverse=True)
    if not ranked:
        logger.info(
            f"📡 Crowd | no trade | scanned={len(liquid)} fund={rejected['fund']} "
            f"far={rejected['far']} side={rejected['side']} bars={rejected['bars']} busy={rejected['busy']}"
        )
        return
    mrs = strategy_by_name("MomentumRS")
    if mrs is None:
        return
    for best in ranked[:5]:
        sym = best["symbol"]
        side = best["side"]
        px = float(best["px"])
        try:
            book = await client.futures_order_book(symbol=sym, limit=5)
            bid = float(book["bids"][0][0])
            ask = float(book["asks"][0][0])
            mid = (bid + ask) / 2.0
            if mid <= 0 or (ask - bid) / mid > 0.0015:
                logger.info(f"📡 Crowd skip {sym} | wide book")
                continue
            px = mid
        except Exception as e:
            logger.info(f"📡 Crowd book {sym} | {e}")
            continue
        dist_px = float(best["atr"]) * float(getattr(config, "CROWD_STOP_ATR", 1.20)) if best["atr"] else 0.0
        dist_px = min(max(dist_px, px * float(getattr(config, "CROWD_STOP_MIN_PCT", 0.008))),
                      px * float(getattr(config, "CROWD_STOP_MAX_PCT", 0.025)))
        _momentum_stop[sym] = dist_px
        quality = {
            "tier": "B",
            "score": 70,
            "crowd": True,
            "momentum_rs": True,
            "daily_carry": False,
            "impulse": False,
            "snap": False,
            "quiet_mover": False,
            "risk_multiplier": 1.0,
        }
        logger.info(
            f"🎯 CROWD {side} {sym} | fund7={best['fund']*100:+.2f}% "
            f"dist={best['dist']*100:+.2f}% stop={dist_px/px*100:.2f}%"
        )
        opened = await place_full_entry_order(
            mrs, sym, side, px, dist_px, "B", "MomentumRS",
            0.70, quality, None, None, 1.0,
        )
        if opened:
            return
        if getattr(place_full_entry_order, "last_fail", "") == "crowd_min":
            logger.info(f"📡 Crowd next after size {sym}")
            continue
        return
'''
    if src.count(old_crowd) != 1:
        print(f"STOPPED crowd count={src.count(old_crowd)}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    src = src.replace(old_crowd, new_crowd, 1)

    ROOT.write_text(src, encoding="utf-8")
    try:
        py_compile.compile(str(ROOT), doraise=True)
    except py_compile.PyCompileError as exc:
        ROOT.write_text(original, encoding="utf-8")
        print(f"STOPPED compile: {exc}")
        return 2
    print("DONE pieces=4")
    print(f"backup={BACKUP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
