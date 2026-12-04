#!/usr/bin/env python3
"""Daily keeps walking past blocked stocks until a crypto or the list ends."""
import pathlib
import py_compile
import sys

ROOT = pathlib.Path("/root/phoenix_bot/main.py")
BACKUP = ROOT.with_name("main.py.bak_dailywalk")


def main() -> int:
    if not ROOT.exists():
        print(f"STOPPED missing {ROOT}")
        return 2
    original = ROOT.read_text(encoding="utf-8")
    BACKUP.write_text(original, encoding="utf-8")
    old = "for best in ranked[:6]:"
    new = "for best in ranked:"
    n = original.count(old)
    if n != 1:
        print(f"STOPPED walk count={n}")
        return 2
    src = original.replace(old, new, 1)
    ROOT.write_text(src, encoding="utf-8")
    try:
        py_compile.compile(str(ROOT), doraise=True)
    except Exception as exc:
        print(f"STOPPED compile: {exc}")
        ROOT.write_text(original, encoding="utf-8")
        return 2
    print("DONE pieces=1")
    print(f"backup={BACKUP.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
