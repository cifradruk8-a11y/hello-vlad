#!/usr/bin/env python3
"""Рахує, скільки часу на день ти активно працюєш у Claude Code (CLI + десктоп).

Читає локальні логи ~/.claude/projects/**/*.jsonl, бере часові мітки повідомлень
і сумує проміжки між ними, якщо пауза не довша за IDLE_MIN хвилин.
Результат пише в claude.json поруч із дашбордом.

    python3 scripts/claude_time.py          # лише оновити claude.json
    python3 scripts/claude_time.py --push   # оновити + git commit + git push

У файл потрапляють ЛИШЕ дати й години — жодного тексту розмов.
"""
import json, os, re, subprocess, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

IDLE_MIN = 10          # пауза довша за це = перерва
DAYS_BACK = 120        # скільки днів історії зберігати
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "claude.json"
SRC = Path.home() / ".claude" / "projects"
TS = re.compile(r'"timestamp"\s*:\s*"([^"]+)"')


def collect():
    since = datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)
    stamps = []
    for f in SRC.rglob("*.jsonl"):
        try:
            if datetime.fromtimestamp(f.stat().st_mtime, timezone.utc) < since:
                continue
            with f.open(encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    m = TS.search(line)
                    if not m:
                        continue
                    try:
                        t = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    if t >= since:
                        stamps.append(t.astimezone())  # локальний час
        except OSError:
            pass
    return sorted(set(stamps))


def active_hours(stamps):
    per_day = defaultdict(float)
    idle = timedelta(minutes=IDLE_MIN)
    for a, b in zip(stamps, stamps[1:]):
        gap = b - a
        if gap <= idle and a.date() == b.date():
            per_day[a.date().isoformat()] += gap.total_seconds() / 3600
    return {d: round(h, 2) for d, h in sorted(per_day.items()) if h >= 0.02}


def main():
    days = active_hours(collect())
    OUT.write_text(json.dumps({
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "idleMinutes": IDLE_MIN,
        "days": days,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    last = list(days.items())[-7:]
    print("Claude, останні дні:")
    for d, h in last:
        print(f"  {d}: {h:.2f} год")
    if "--push" in sys.argv:
        git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], check=False)
        git("pull", "--rebase", "--autostash", "-q")
        git("add", "claude.json")
        if subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--quiet"]).returncode:
            git("commit", "-q", "-m", "claude time: auto update")
            git("push", "-q")
            print("Відправлено в GitHub.")
        else:
            print("Змін немає.")


if __name__ == "__main__":
    main()
