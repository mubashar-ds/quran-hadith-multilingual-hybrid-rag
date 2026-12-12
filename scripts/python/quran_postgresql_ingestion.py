import argparse
import os
import json
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from psycopg2.extras import execute_values

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    load_dotenv(ROOT / "backend/.env")

CANONICAL = Path(os.environ.get("QURAN_CANONICAL_PATH") or ROOT / "local-data/quran/3_Al_Quran_Dataset_FINAL.json")
EXPECTED_IDS = set(range(1, 6237))



from backend.services.postgres_service import QURAN_COLUMNS, QURAN_SELECT, connect


def canonical_rows(path: Path):
    with path.open(encoding="utf-8-sig") as stream:
        records = json.load(stream)
    rows = {}
    references = set()
    for record in records:
        row = tuple(record["juz" if key == "juz_id" else key] for key in QURAN_COLUMNS)
        qid, juz, surah, ayah, source, *texts = row
        if (
            any(type(number) is not int for number in (qid, juz, surah, ayah))
            or not 1 <= juz <= 30 or not 1 <= surah <= 114 or ayah < 1
            or qid in rows or (surah, ayah) in references or source != "Quran"
            or any(not isinstance(value, str) or not value.strip() for value in texts)
        ):
            raise ValueError("Invalid or duplicate canonical Quran record")
        rows[qid] = row
        references.add((surah, ayah))
    if rows.keys() != EXPECTED_IDS or {ref[0] for ref in references} != set(range(1, 115)):
        raise ValueError("Canonical Quran coverage is incomplete")
    return rows


def ingest(rows):
    assignments = ", ".join(f"{key} = EXCLUDED.{key}" for key in QURAN_COLUMNS[1:])
    existing = ", ".join(f"quran_ayah.{key}" for key in QURAN_COLUMNS[1:])
    incoming = ", ".join(f"EXCLUDED.{key}" for key in QURAN_COLUMNS[1:])
    with closing(connect()) as conn, conn, conn.cursor() as cursor:
        cursor.execute((ROOT / "scripts/sql/quran_postgres_table.sql").read_text(encoding="utf-8-sig"))
        changed = execute_values(
            cursor,
            f"""INSERT INTO quran_ayah ({QURAN_SELECT}) VALUES %s
                ON CONFLICT (quran_id) DO UPDATE SET {assignments}
                WHERE ({existing}) IS DISTINCT FROM ({incoming})
                RETURNING quran_id""",
            list(rows.values()), page_size=500, fetch=True,
        )
        cursor.execute(f"SELECT {QURAN_SELECT} FROM quran_ayah")
        stored = {row[0]: row for row in cursor.fetchall()}
        if stored != rows:
            raise ValueError("PostgreSQL differs from the canonical dataset; transaction rolled back")
    return len(changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--canonical", type=Path, default=CANONICAL)
    args = parser.parse_args()
    data = canonical_rows(args.canonical)
    print(f"PostgreSQL: {len(data)} canonical rows verified; {ingest(data)} inserted or changed")
