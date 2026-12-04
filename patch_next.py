#!/usr/bin/env python3
"""Daily skips a blocked stock and tries the next coin the same hour.
Crowd is sized on its real stop, not the $35 floor. Exchange-min above 0.60%
tries the next coin. Nothing else changes."""
import pathlib
import py_compile
import shutil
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

    old_qty = '''            qty = await calculate_position_size(
                symbol, entry_price, atr,
                strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult
            )
            if qty <= 0:
                active_trades[strategy_name].pop(symbol, None)
                return False
'''
    new_qty = '''            is_crowd_sz = bool((quality_report or {}).get("crowd"))
            is_daily_sz = bool((quality_report or {}).get("daily_carry"))
            if is_crowd_sz and stop_dist > 0 and equity > 0:
                target_usd = equity * float(getattr(config, "CROWD_RISK", 0.0010))
                qty = await adjust_quantity(symbol, target_usd / stop_dist)
                min_not = await get_symbol_min_notional(symbol)
                if qty > 0 and entry_price > 0 and (qty * entry_price) + 1e-9 < min_not:
                    need = await adjust_quantity(symbol, (min_not * 1.02) / entry_price)
                    need_risk = (need * stop_dist / equity) if need > 0 else 9.0
                    cap = float(getattr(config, "MAX_SIZED_RISK", 0.006))
                    if need <= 0 or need_risk > cap + 1e-9:
                        logger.info(
                            f"\U0001f6ab CROWD size {symbol} | exchange min ${min_not:.2f} "
                            f"forces {need_risk * 100:.2f}% > {cap * 100:.2f}%"
                        )
                        active_trades[strategy_name].pop(symbol, None)
                        occupied_symbols.pop(symbol, None)
                        place_full_entry_order.last_fail = "crowd_min"
                        return False
                    logger.info(
                        f"\U0001f4cf CROWD min {symbol} | notional ${need * entry_price:.2f} "
                        f"risk {need_risk * 100:.2f}%"
                    )
                    qty = need
                if qty <= 0:
                    logger.info(f"\U0001f6ab CROWD size {symbol} | qty=0 target=${target_usd:.2f}")
                    active_trades[strategy_name].pop(symbol, None)
                    occupied_symbols.pop(symbol, None)
                    place_full_entry_order.last_fail = "crowd_min"
                    return False
            else:
                qty = await calculate_position_size(
                    symbol, entry_price, atr,
                    strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult
                )
                if qty <= 0 and not is_daily_sz:
                    active_trades[strategy_name].pop(symbol, None)
                    return False
'''
    if src.count(old_qty) != 1:
        print(f"STOPPED qty count={src.count(old_qty)}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    src = src.replace(old_qty, new_qty, 1)

    # The daily and crowd blocks are appended from the local file below.
    raise SystemExit('partial')
