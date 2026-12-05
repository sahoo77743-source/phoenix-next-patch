#!/usr/bin/env python3
"""Daily only: keep the +0.45R entry stop, and market-close if price is back under entry before that stop is accepted."""
import pathlib
import py_compile
import re
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = ROOT.with_name("main.py.bak_dailyfloor")

FUNC = '''async def _close_daily_floor(symbol: str, trade: dict, side: str, current_r: float) -> None:
    """Daily lane only. Peak already reached +0.45R and the entry stop is not on the exchange."""
    if trade.get("daily_entry_locked") or trade.get("r1_locked"):
        return
    if not mark_exit_inflight(symbol):
        return
    try:
        live_qty = await get_current_position_qty(symbol)
        if live_qty > 0.0001:
            await cancel_existing_exit_orders(symbol)
            await safe_place_order(
                symbol, "SELL" if side == "BUY" else "BUY", "MARKET",
                quantity=live_qty, reduceOnly=True,
            )
        closed_r = await estimate_closed_r(symbol, trade, float(current_r))
        for trades in active_trades.values():
            trades.pop(symbol, None)
        clear_symbol_occupancy(symbol, force=True, reason="DAILY_FLOOR")
        update_online_adaptation(closed_r, str(trade.get("strategy") or ""), trade=trade)
        peak = float(trade.get("peak_r") or current_r)
        logger.info(f"⚡ Daily floor {symbol} | under entry | R={closed_r:.2f} peak={peak:.2f}")
        await send_telegram(f"⚡ Daily floor {symbol} | under entry | R={closed_r:.2f} | peak={peak:.2f}")
    except Exception as e:
        logger.warning(f"Daily floor close {symbol}: {e}")
    finally:
        clear_exit_inflight(symbol)


async def arm_daily_entry_stop(symbol: str, trade: dict, entry_price: float, side: str, current_r: float) -> None:
    """Daily lane only. At peak +0.45R park the stop one tick past entry. If price is already back under entry, close."""
    if not trade.get("daily_carry") or trade.get("snap"):
        return
    if trade.get("daily_entry_locked") or trade.get("r1_locked") or trade.get("trailing_activated"):
        return
    if float(trade.get("ratchet_r") or 0) > 0:
        return
    peak = float(trade.get("peak_r") or 0)
    if peak >= 0.45:
        trade["daily_entry_due"] = True
    if not trade.get("daily_entry_due"):
        return
    if entry_price <= 0 or side not in ("BUY", "SELL"):
        return
    if float(current_r) < 0:
        await _close_daily_floor(symbol, trade, side, float(current_r))
        return
    cd = trade.get("sl_replace_cooldown_until")
    if cd is not None and now_utc() < cd:
        return
    if trade.get("_be_busy"):
        return
    trade["_be_busy"] = True
    try:
        tick = 0.0
        try:
            tick = float((await get_symbol_precision(symbol)).get("tick_size") or 0)
        except Exception:
            tick = 0.0
        raw = entry_price + tick if side == "BUY" else entry_price - tick
        if raw <= 0:
            raw = entry_price
        price = await adjust_price(raw, symbol)
        __REPLACE_CALL__
        if order:
            trade["daily_entry_locked"] = True
            trade["breakeven_moved"] = True
            trade["arm_stop_moved"] = True
            logger.info(f"🛡️ Daily entry {symbol} @ {price} | peak={peak:.2f} → SL entry")
            await send_telegram(f"🛡️ Daily entry {symbol} | peak={peak:.2f} → SL entry")
        else:
            trade["sl_replace_cooldown_until"] = now_utc() + timedelta(seconds=45)
            logger.warning(f"⚠️ Daily entry skipped {symbol} — retry in 45s")
    finally:
        trade["_be_busy"] = False


'''

BLOCK = re.compile(r"async def arm_daily_entry_stop\(.*?(?=\nasync def )", re.S)


def main() -> int:
    if not ROOT.exists():
        print(f"STOPPED missing {ROOT}")
        return 2
    original = ROOT.read_text(encoding="utf-8")
    if "async def _close_daily_floor(" in original:
        print("STOPPED daily floor patch is already in this file")
        return 2
    found = list(BLOCK.finditer(original))
    if len(found) != 1 or "daily_carry" not in found[0].group(0):
        print(f"STOPPED block={len(found)}")
        return 2
    call = (
        "order = await replace_close_position_stop(symbol, side, price, ensure_tick=True)"
        if "ensure_tick" in original
        else "order = await replace_close_position_stop(symbol, side, price)"
    )
    src = BLOCK.sub(lambda _m: FUNC.replace("__REPLACE_CALL__", call), original, count=1)
    if src.count("async def _close_daily_floor(") != 1 or src.count("async def arm_daily_entry_stop(") != 1:
        print("STOPPED verify")
        return 2
    if "if float(current_r) < 0:" not in src or "daily_entry_due" not in src:
        print("STOPPED body")
        return 2
    BACKUP.write_text(original, encoding="utf-8")
    ROOT.write_text(src, encoding="utf-8")
    try:
        py_compile.compile(str(ROOT), doraise=True)
    except Exception as exc:
        print(f"STOPPED compile: {exc}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    print("DONE pieces=2")
    print(f"backup={BACKUP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
