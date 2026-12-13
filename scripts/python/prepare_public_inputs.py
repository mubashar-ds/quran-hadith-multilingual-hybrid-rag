"""Align unchanged publisher exports. Files stay outside Git and the Docker context."""
import argparse
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def tanzil_rows(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        surah, ayah, value = line.split("|", 2)
        key = int(surah), int(ayah)
        if key in result or not value.strip():
            raise ValueError("Invalid or duplicate Tanzil verse")
        result[key] = value
    if len(result) != 6236:
        raise ValueError("Expected 6,236 unchanged Tanzil verses in the numbered text export")
    return result


def translation_rows(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        result = {}
        for sura, aya, text, notes in db.execute("SELECT sura, aya, translation, footnotes FROM translations"):
            key = int(sura), int(aya)
            if key in result or not isinstance(text, str) or not text.strip() or not isinstance(notes, (str, type(None))):
                raise ValueError("Missing or duplicate translation")
            result[key] = text, notes or ""
    return result


QURAN_EDITIONS = {
    "en": ("english_saheeh", "v1.1.2-csv.1", "QuranEnc English (english_saheeh)"),
    "ur": ("urdu_junagarhi", "v1.1.3-csv.1", "Muhammad Junagarhi Urdu (QuranEnc)"),
}
HADITH_VERSIONS = {"ar": "v1.8.0", "en": "v1.25.0", "ur": "v1.36.0"}
NOTE_FIELDS = {
    "title": "Publisher title", "explanation": "Publisher explanation", "word_meanings": "Word meanings",
    "benefits": "Publisher benefits", "grade": "Publisher authenticity grade", "takhrij": "Publisher source attribution",
    "link": "Publisher record URL",
}


def publisher_csv(path, url, version, columns, edition=None):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        notice, header = next(reader), next(reader)
        if (not notice or any(notice[1:]) or header != columns
                or f"({version})" not in notice[0] or "# PLEASE DON'T REMOVE" not in notice[0]
                or f"# Source: {url}" not in notice[0].splitlines()):
            raise ValueError(f"Unexpected publisher notice or schema: {path.name}")
        if edition and f"# Translation ID: {edition}" not in notice[0].splitlines():
            raise ValueError(f"Unexpected QuranEnc translation ID: {path.name}")
        records = []
        for values in reader:
            if len(values) != len(header):
                raise ValueError(f"Unexpected CSV field count at physical line {reader.line_num}")
            records.append(dict(zip(header, values)))
        return notice[0], records


def quran_csv(root, lang):
    key, version, label = QURAN_EDITIONS[lang]
    url = f"https://quranenc.com/en/browse/{key}"
    notice, records = publisher_csv(root / f"{key}_{version}.csv", "https://quranenc.com", version,
                                    ["id", "sura", "aya", "translation", "footnotes"], edition=key)
    result, ids = {}, set()
    for row in records:
        key = int(row["sura"]), int(row["aya"])
        identity = int(row["id"])
        if key in result or identity in ids or not row["translation"].strip():
            raise ValueError(f"Duplicate or blank QuranEnc row: {lang} {key}")
        result[key] = row["translation"], row["footnotes"]
        ids.add(identity)
    return result, dict(corpus="quran", language=lang, label=label, version=version, url=url, notice=notice)


def quran_rows(tanzil, en, ur, metadata):
    ar = tanzil_rows(tanzil)
    rows, seen = [], set()
    if not (ar.keys() == en.keys() == ur.keys()):
        raise ValueError("Publisher verse references are not aligned")
    for source in json.loads(metadata.read_text(encoding="utf-8-sig")):
        key = source["surah_id"], source["ayah_id"]
        if key in seen:
            raise ValueError("Duplicate Quran metadata")
        seen.add(key)
        row = {k: source[k] for k in ("quran_id", "juz", "surah_id", "ayah_id", "transliteration",
                                     "surah_name_ar", "surah_name_ur", "surah_name_en", "surah_type")}
        rows.append({**row, "source": "Quran", "text_ar": ar[key], "text_en": en[key][0], "text_ur": ur[key][0],
                     "source_notes": {"en": en[key][1], "ur": ur[key][1]}})
    if seen != ar.keys():
        raise ValueError("Surah metadata coverage differs from Tanzil")
    return rows


def hadith_rows(root):
    sources, credits, audit = {}, [], {}
    ar_fields = ["id", "title", "hadith_text", "explanation", "word_meanings", "benefits", "grade", "takhrij", "link"]
    translated = ["id", "title_ar", "title", "hadith_text_ar", "hadith_text", "explanation_ar", "explanation",
                  "benefits_ar", "benefits", "grade_ar", "takhrij_ar", "grade", "takhrij", "lang", "link"]
    for lang, version in HADITH_VERSIONS.items():
        url = f"https://hadeethenc.com/{lang}"
        notice, records = publisher_csv(root / f"HadeethEnc.com_{lang}-{version}.csv", url, version,
                                       ar_fields if lang == "ar" else translated)
        entries, seen, missing = {}, set(), []
        for row in records:
            key = int(row["id"])
            if key < 1 or key in seen or ("lang" in row and row["lang"] != lang):
                raise ValueError(f"Unexpected or duplicate publisher ID: {lang} {key}")
            seen.add(key)
            if row["hadith_text"].strip():
                entries[key] = row
            else:
                missing.append(key)
        sources[lang] = entries
        audit[lang] = {"source_rows": len(records), "duplicate_ids": 0, "blank_text_ids": missing}
        credits.append(dict(corpus="hadith", language=lang, label="HadeethEnc", version=version, url=url, notice=notice))
    ids = set.intersection(*(set(source) for source in sources.values()))
    if not ids:
        raise ValueError("No publisher IDs align across all three Hadith editions")
    for lang, entries in sources.items():
        audit[lang]["unmatched_ids"] = sorted(set(entries) - ids)
    audit["mirrored_arabic_differences"] = {lang: {} for lang in ("en", "ur")}
    rows = []
    for key in sorted(ids):
        arabic = sources["ar"][key]
        notes = {}
        for lang, entries in sources.items():
            row = entries[key]
            sections = [label + "\n" + row[col] for col, label in NOTE_FIELDS.items() if row.get(col)]
            notes[lang] = "\n\n".join(sections)
        # The translated exports also carry their own Arabic edition fields. Preserve changed snapshots
        # separately from the canonical current Arabic text, with an explicit language and edition label.
        for lang in ("en", "ur"):
            row = sources[lang][key]
            fields = ("hadith_text", "title", "explanation", "benefits", "grade", "takhrij")
            differences = audit["mirrored_arabic_differences"][lang]
            for col in fields:
                previous = row[f"{col}_ar"]
                if previous != arabic[col]:
                    differences[col] = differences.get(col, 0) + 1
                    if previous:
                        label = NOTE_FIELDS.get(col, "Narration")
                        notes["ar"] += f"\n\nArabic field supplied with {lang} edition {HADITH_VERSIONS[lang]}: {label}\n{previous}"
        rows.append({
            "document_id": key, "source_id": f"hadeethenc:{key}", "source_reference": str(key),
            "reference": f"HadeethEnc {key}", "chapter_id": 1, "chapter_title": "All selected HadeethEnc narrations",
            "arabic_text": arabic["hadith_text"], "english_text": sources["en"][key]["hadith_text"],
            "urdu_text": sources["ur"][key]["hadith_text"], "source_notes": notes,
        })
    return rows, credits, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--tanzil", type=Path, required=True)
    parser.add_argument("--surah-metadata", type=Path, required=True)
    args = parser.parse_args()
    root = args.bundle
    root.mkdir(exist_ok=True, parents=True)
    if (root / "manifest.json").exists() or any(root.glob("*-vectors*")):
        parser.error("Use a fresh output directory for changed source files")
    en, en_credit = quran_csv(args.sources, "en")
    ur, ur_credit = quran_csv(args.sources, "ur")
    quran = quran_rows(args.tanzil, en, ur, args.surah_metadata)
    hadith, hadith_credits, audit = hadith_rows(args.sources)
    notice = "\n".join(line for line in args.tanzil.read_text(encoding="utf-8-sig").splitlines() if line.startswith("#"))
    if not notice or "Tanzil" not in notice:
        parser.error("Supply the original Tanzil export with its copyright notice")
    ar_credit = dict(corpus="quran", language="ar", label="Tanzil Simple Clean", version="v1.1",
                     url="https://tanzil.net/docs/Text_License", notice=notice)
    for name, values in (("quran.json", quran), ("hadith.json", hadith), ("editions.json", [ar_credit, en_credit, ur_credit, *hadith_credits]),
                         ("alignment-audit.json", audit)):
        (root / name).write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    print(f"Aligned {len(quran)} verses and {len(hadith)} narrations")
    for lang in HADITH_VERSIONS:
        row = audit[lang]
        print(lang, row["source_rows"], len(row["blank_text_ids"]), len(row["unmatched_ids"]))
