#!/usr/bin/env python3
"""DailyCarry only: once peak reaches +0.45R, park the exchange stop at entry."""
import pathlib
import py_compile
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = ROOT.with_name("main.py.bak_daily45")

FUNC = '''
async def arm_daily_entry_stop(symbol: str, trade: dict, entry_price: float, side: str, current_r: float) -> None:
    """Daily lane only. At peak +0.45R park the stop at entry. Later locks may still raise it."""
    if not trade.get("daily_carry") or trade.get("snap"):
        return
    if trade.get("daily_entry_locked") or trade.get("r1_locked") or trade.get("trailing_activated"):
        return
    if float(trade.get("ratchet_r") or 0) > 0:
        return
    peak = float(trade.get("peak_r") or 0)
    if peak < 0.45 or float(current_r) <= 0:
        return
    if entry_price <= 0 or side not in ("BUY", "SELL"):
        return
    cd = trade.get("sl_replace_cooldown_until")
    if cd is not None and now_utc() < cd:
        return
    if trade.get("_be_busy"):
        return
    trade["_be_busy"] = True
    try:
        price = await adjust_price(entry_price, symbol)
        order = await replace_close_position_stop(symbol, side, price)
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

SWAPS = [
    (
        "func",
        "async def arm_one_r_lock(symbol: str, trade: dict, entry_price: float, stop_dist: float, side: str) -> None:\n",
        FUNC + "async def arm_one_r_lock(symbol: str, trade: dict, entry_price: float, stop_dist: float, side: str) -> None:\n",
    ),
    (
        "manage",
        '''                trade["peak_r"] = max(float(trade.get("peak_r") or current_r), current_r)
                await arm_one_r_lock(symbol, trade, entry_price, stop_dist, side)
''',
        '''                trade["peak_r"] = max(float(trade.get("peak_r") or current_r), current_r)
                await arm_daily_entry_stop(symbol, trade, entry_price, side, current_r)
                await arm_one_r_lock(symbol, trade, entry_price, stop_dist, side)
''',
    ),
    (
        "fast",
        '''                        await lock_open_profit(symbol, trade, peak_now, current_r, entry_price, stop_dist, side)
                        await arm_one_r_lock(symbol, trade, entry_price, stop_dist, side)
''',
        '''                        await lock_open_profit(symbol, trade, peak_now, current_r, entry_price, stop_dist, side)
                        await arm_daily_entry_stop(symbol, trade, entry_price, side, current_r)
                        await arm_one_r_lock(symbol, trade, entry_price, stop_dist, side)
''',
    ),
]


def main() -> int:
    if not ROOT.exists():
        print(f"STOPPED missing {ROOT}")
        return 2
    original = ROOT.read_text(encoding="utf-8")
    if "async def arm_daily_entry_stop(" in original:
        print("STOPPED daily45 patch is already in this file")
        return 2
    BACKUP.write_text(original, encoding="utf-8")
    src = original
    pieces = 0
    for name, old, new in SWAPS:
        n = src.count(old)
        if n != 1:
            print(f"STOPPED {name} count={n}")
            return 2
        src = src.replace(old, new, 1)
        pieces += 1
    ROOT.write_text(src, encoding="utf-8")
    try:
        py_compile.compile(str(ROOT), doraise=True)
    except Exception as exc:
        print(f"STOPPED compile: {exc}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    print(f"DONE pieces={pieces}")
    print(f"backup={BACKUP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
