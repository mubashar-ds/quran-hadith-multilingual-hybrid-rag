from uuid import NAMESPACE_URL, uuid5

from qdrant_client import models

from backend.config.settings import QDRANT_COLLECTION

QURAN_FILTER = models.Filter(
    must=[models.FieldCondition(key="corpus", match=models.MatchValue(value="quran"))]
)


def point_id(corpus: str, document_id: int) -> str:
    return str(uuid5(NAMESPACE_URL, f"urn:quran-hadith:{corpus}:{document_id}"))


HADITH_FILTER = models.Filter(
    must=[models.FieldCondition(key="corpus", match=models.MatchValue(value="hadith"))]
)
QURAN_EXPECTED_COUNT = 6236
HADITH_EXPECTED_COUNT = 6963
FILTERS = {
    "quran": QURAN_FILTER,
    "hadith": HADITH_FILTER,
    "both": models.Filter(must=[
        models.FieldCondition(key="corpus", match=models.MatchAny(any=["quran", "hadith"]))
    ]),
}


def count_points(client):
    return client.count(QDRANT_COLLECTION, exact=True).count


def search(client, mode, dense, sparse, top_k, corpus="quran", *, expected_hadith=None):
    corpus_filter = FILTERS[corpus]
    expected = HADITH_EXPECTED_COUNT if expected_hadith is None else expected_hadith
    if corpus != "quran" and client.count(
        QDRANT_COLLECTION, count_filter=HADITH_FILTER, exact=True
    ).count != expected:
        raise ValueError("The Hadith index is not loaded")
    options = {
        "collection_name": QDRANT_COLLECTION,
        "query_filter": corpus_filter,
        "limit": top_k,
        "with_payload": True,
    }
    if mode == "hybrid":
        depth = max(40, top_k * 4)
        options["prefetch"] = [
            models.Prefetch(query=dense, using="dense", filter=corpus_filter, limit=depth),
            models.Prefetch(query=sparse, using="sparse", filter=corpus_filter, limit=depth),
        ]
        options["query"] = models.FusionQuery(fusion=models.Fusion.RRF)
    else:
        options["using"], options["query"] = (
            ("dense", dense) if mode == "semantic" else ("sparse", sparse)
        )
    return client.query_points(**options).points


def lookup_reference(client, corpus, reference):
    filters = models.Filter(must=[
        *FILTERS[corpus].must,
        models.FieldCondition(key="reference", match=models.MatchValue(value=reference)),
    ])
    records, _ = client.scroll(QDRANT_COLLECTION, scroll_filter=filters, limit=2, with_payload=True)
    if len(records) > 1:
        raise ValueError("Duplicate canonical reference")
    return records
