#!/usr/bin/env python3
"""DailyCarry may hold 3 positions. Every open daily row is reviewed."""
import pathlib
import py_compile
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = ROOT.with_name("main.py.bak_daily3")

SWAPS = [
    (
        "cap",
        "    DAILY_CARRY_MAX_POSITIONS = 1\n",
        "    DAILY_CARRY_MAX_POSITIONS = 3\n",
    ),
    (
        "review",
        '''    held_sym, held = _daily_open_row()
    if held_sym:
        await daily_review(held_sym, held, funds)
        if daily_carry_open_count() >= int(getattr(config, "DAILY_CARRY_MAX_POSITIONS", 1)):
            return
''',
        '''    for trades in list(active_trades.values()):
        for held_sym, held in list(trades.items()):
            if held.get("daily_carry") and held.get("entry_price"):
                await daily_review(held_sym, held, funds)
    if daily_carry_open_count() >= int(getattr(config, "DAILY_CARRY_MAX_POSITIONS", 3)):
        return
''',
    ),
    (
        "fill",
        '''            0.72, quality, None, None, 1.0,
        )
        if opened:
            return
        if sym in SYMBOL_BLACKLIST or sym in temp_notional_blacklist:
''',
        '''            0.72, quality, None, None, 1.0,
        )
        if opened:
            if daily_carry_open_count() >= int(getattr(config, "DAILY_CARRY_MAX_POSITIONS", 3)):
                return
            continue
        if sym in SYMBOL_BLACKLIST or sym in temp_notional_blacklist:
''',
    ),
]


def main() -> int:
    if not ROOT.exists():
        print(f"STOPPED missing {ROOT}")
        return 2
    original = ROOT.read_text(encoding="utf-8")
    if "DAILY_CARRY_MAX_POSITIONS = 3" in original and "held.get(\"daily_carry\") and held.get(\"entry_price\")" in original:
        print("STOPPED daily3 patch is already in this file")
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
