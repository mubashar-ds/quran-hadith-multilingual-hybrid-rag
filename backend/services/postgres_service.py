from contextlib import closing

import psycopg2
from psycopg2.extras import RealDictCursor

from backend.config.settings import POSTGRES_CONFIG

QURAN_COLUMNS = (
    "quran_id", "juz_id", "surah_id", "ayah_id", "source", "transliteration",
    "surah_name_ar", "surah_name_ur", "surah_name_en", "surah_type",
    "text_ar", "text_ur", "text_en",
)
QURAN_SELECT = ", ".join(QURAN_COLUMNS)
HADITH_COLUMNS = (
    "document_id", "source_id", "source_reference", "reference", "chapter_id",
    "arabic_text", "urdu_text", "english_text",
)
HADITH_SELECT = ", ".join(HADITH_COLUMNS)


def get_hadith(ids):
    if not ids:
        return {}
    with closing(connect()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(f"SELECT {HADITH_SELECT}, to_jsonb(bukhari_hadith)->'source_notes' AS source_notes FROM bukhari_hadith WHERE document_id = ANY(%s)", (ids,))
        return {row["document_id"]: row for row in cursor.fetchall()}



def connect():
    return psycopg2.connect(**POSTGRES_CONFIG, connect_timeout=5, options="-c statement_timeout=5000")


def get_verses(ids):
    if not ids:
        return {}
    with closing(connect()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(f"SELECT {QURAN_SELECT}, to_jsonb(quran_ayah)->'source_notes' AS source_notes FROM quran_ayah WHERE quran_id = ANY(%s)", (ids,))
        return {row["quran_id"]: row for row in cursor.fetchall()}


def count_passages():
    with closing(connect()) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM quran_ayah")
        quran = cursor.fetchone()[0]
        try:
            cursor.execute("SELECT count(*) FROM bukhari_hadith")
            hadith = cursor.fetchone()[0]
        except psycopg2.errors.UndefinedTable:
            conn.rollback()
            hadith = 0
        return {"quran": quran, "hadith": hadith}


def list_sections(corpus):
    with closing(connect()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        if corpus == "quran":
            cursor.execute("""
                SELECT surah_id AS id, min(surah_name_ar) AS name_ar, min(surah_name_en) AS name_en
                FROM quran_ayah GROUP BY surah_id ORDER BY surah_id LIMIT 114
            """)
        else:
            cursor.execute("SELECT chapter_id AS id, min(to_jsonb(bukhari_hadith)->>'chapter_title') AS name_en FROM bukhari_hadith GROUP BY chapter_id ORDER BY chapter_id LIMIT 1000")
        return cursor.fetchall()


def list_passages(corpus, section_id, limit, offset):
    with closing(connect()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        if corpus == "quran":
            cursor.execute("""
                SELECT quran_id AS id, ayah_id AS number, text_ar AS arabic_text,
                       text_ur AS urdu_text, text_en AS english_text,
                       'Quran ' || surah_id || ':' || ayah_id AS reference, to_jsonb(quran_ayah)->'source_notes' AS source_notes
                FROM quran_ayah WHERE surah_id = %s ORDER BY ayah_id LIMIT %s OFFSET %s
            """, (section_id, limit, offset))
        else:
            cursor.execute("""
                SELECT document_id AS id, source_reference AS number,
                       arabic_text, urdu_text, english_text, reference,
                       to_jsonb(bukhari_hadith)->'source_notes' AS source_notes
                FROM bukhari_hadith WHERE chapter_id = %s ORDER BY document_id LIMIT %s OFFSET %s
            """, (section_id, limit, offset))
        return cursor.fetchall()
