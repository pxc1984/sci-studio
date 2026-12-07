#!/usr/bin/env python3
"""Синхронизация data/raw/*.csv -> db/case_honey.db.

Принцип «один источник — один файл»: db/case_honey.db — единственный
артефакт базы, он закоммичен в git и является источником истины.

Скрипт идемпотентен:
  * каждый CSV в data/raw становится таблицей с именем файла (без .csv);
  * существующие таблицы не трогаем (данные внутри могли доработать руками);
  * новые CSV добавляются как новые таблицы — «на будущее» достаточно
    положить файл в data/raw и запустить `make db`.

Принудительная пересборка: python3 scripts/build_db.py --force
"""

import csv
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "db" / "case_honey.db"


def to_num(s):
    s = (s or "").strip()
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return None


def colname(h):
    h = h.strip().lower()
    h = re.sub(r"\(%\)", "pct", h)
    h = re.sub(r"[^0-9a-zA-Zа-яА-Я]+", "_", h).strip("_")
    return h or "col"


def load_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = [colname(h) for h in next(reader)]
        raw_rows = [row for row in reader if row and any(v.strip() for v in row)]

    # тип колонки определяем по всем непустым значениям: если всё числа — numeric,
    # иначе оставляем текст как есть
    def is_num(s):
        try:
            float(s)
            return True
        except ValueError:
            return False

    numeric = []
    for i in range(len(header)):
        vals = [r[i] for r in raw_rows if i < len(r) and r[i].strip() != ""]
        numeric.append(bool(vals) and all(is_num(v) for v in vals))

    rows = []
    for r in raw_rows:
        rows.append(
            tuple(
                to_num(v) if numeric[i] else (v.strip() if i < len(r) else None)
                for i, v in enumerate(r)
            )[: len(header)]
        )
    # детерминизм: сортировка по всем колонкам
    rows.sort(key=lambda r: tuple(str(x) for x in r))
    return header, rows


def main(force=False):
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS meta "
        "(table_name TEXT PRIMARY KEY, source_file TEXT, rows INTEGER, built_at TEXT)"
    )

    csvs = sorted(RAW.glob("*.csv"))
    if not csvs:
        sys.exit(f"нет CSV в {RAW}")

    for path in csvs:
        table = path.stem
        exists = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if exists and not force:
            print(f"skip  {table} (уже есть, используйте --force для пересборки)")
            continue

        header, rows = load_csv(path)
        cur.execute(f'DROP TABLE IF EXISTS "{table}"')
        cols = ", ".join(f'"{h}"' for h in header)
        cur.execute(f'CREATE TABLE "{table}" ({cols})')
        ph = ", ".join("?" * len(header))
        cur.executemany(f'INSERT INTO "{table}" ({cols}) VALUES ({ph})', rows)
        cur.execute(
            "INSERT OR REPLACE INTO meta VALUES (?, ?, ?, datetime('now','utc'))",
            (table, path.name, len(rows)),
        )
        verb = "rebuild" if exists else "create"
        print(f"{verb} {table}: {len(rows)} rows <- {path.name}")

    con.commit()
    con.close()
    print(f"OK: {DB}")


if __name__ == "__main__":
    main(force="--force" in sys.argv[1:])
