#!/usr/bin/env python3
"""Tag a crowd trade as crowd, and keep the 1h EMA exit off that lane only."""
import pathlib
import py_compile
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = ROOT.with_name("main.py.bak_crowdtag")


def main() -> int:
    if not ROOT.exists():
        print(f"STOPPED missing {ROOT}")
        return 2
    original = ROOT.read_text(encoding="utf-8")
    BACKUP.write_text(original, encoding="utf-8")
    src = original
    pieces = 0

    swaps = [
        (
            "lane",
            '''    if trade.get("quiet_mover"):
        return "quiet"
    if trade.get("momentum_rs"):
        return "pullback"
''',
            '''    if trade.get("quiet_mover"):
        return "quiet"
    if trade.get("crowd"):
        return "crowd"
    if trade.get("momentum_rs"):
        return "pullback"
''',
        ),
        (
            "ema",
            '''        if holds is False and not trade.get("impulse") and not trade.get("snap"):
            return f"LD_EMA_LOST hold={hold_time:.0f}m peak={peak:.2f} R={current_r:.2f}"
''',
            '''        if holds is False and not trade.get("impulse") and not trade.get("snap") and not trade.get("crowd"):
            return f"LD_EMA_LOST hold={hold_time:.0f}m peak={peak:.2f} R={current_r:.2f}"
''',
        ),
        (
            "hour_manage",
            '''                if not trade.get("impulse") and not trade.get("daily_carry") and not trade.get("snap"):
                    hour_reason = await winner_hour_break_reason(symbol, side, current_price, peak_for_hour)
''',
            '''                if not trade.get("impulse") and not trade.get("daily_carry") and not trade.get("snap") and not trade.get("crowd"):
                    hour_reason = await winner_hour_break_reason(symbol, side, current_price, peak_for_hour)
''',
        ),
        (
            "hour_fast",
            '''                        if not trade.get("impulse") and not trade.get("daily_carry") and not trade.get("snap") and peak_now >= float(getattr(config, "WINNER_HOLD_PEAK_R", 0.50)):
''',
            '''                        if not trade.get("impulse") and not trade.get("daily_carry") and not trade.get("snap") and not trade.get("crowd") and peak_now >= float(getattr(config, "WINNER_HOLD_PEAK_R", 0.50)):
''',
        ),
        (
            "seat",
            '''            if (tr.get("entry_price") and tr.get("momentum_rs")
                    and not tr.get("quiet_mover") and not tr.get("impulse")
                    and not tr.get("daily_carry")):
''',
            '''            if (tr.get("entry_price") and tr.get("momentum_rs")
                    and not tr.get("quiet_mover") and not tr.get("impulse")
                    and not tr.get("daily_carry") and not tr.get("crowd")):
''',
        ),
    ]

    for name, old, new in swaps:
        n = src.count(old)
        if n != 1:
            print(f"STOPPED {name} count={n}")
            ROOT.write_text(original, encoding="utf-8")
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
