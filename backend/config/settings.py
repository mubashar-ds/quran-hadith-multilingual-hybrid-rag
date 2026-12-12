import os

QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:16333")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "islamic_passages_release")
POSTGRES_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "127.0.0.1"),
    "port": int(os.getenv("POSTGRES_PORT", "55432")),
    "database": os.getenv("POSTGRES_DB", "quran_hadith_release"),
    "user": os.getenv("POSTGRES_USER", "retrieval"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}
CORS_ORIGINS = [
    origin.strip() for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",") if origin.strip()
]
if "*" in CORS_ORIGINS:
    raise ValueError("CORS_ORIGINS must list explicit browser origins")
