"""Import Spotify dataset.csv into Neo4j with smart artist/feat extraction."""

from __future__ import annotations

import csv
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "dataset.csv"
SCHEMA_PATH = BASE_DIR / "schema.cypher"
BATCH_SIZE = 2000

FEAT_PATTERN = re.compile(
    r"(?:\(|\[|-\s+)(?:feat\.?|ft\.?|featuring)\s+([^)\]]+)",
    re.IGNORECASE,
)


def extract_artists(artists_raw: str, track_name: str) -> list[str]:
    """Parse semicolon-separated artists and extract any missing feat. artists."""
    seen: dict[str, str] = {}

    for part in (artists_raw or "").split(";"):
        name = part.strip()
        if name:
            seen.setdefault(name.lower(), name)

    for match in FEAT_PATTERN.finditer(track_name or ""):
        feat_chunk = match.group(1).strip()
        # Split multiple featured artists separated by '&' or ','
        for sub in re.split(r"\s*(?:,|&|;)\s*", feat_chunk):
            name = sub.strip(" .-_")
            if name and len(name) > 1:
                seen.setdefault(name.lower(), name)

    return list(seen.values())


def load_dataset(csv_path: Path) -> tuple[list[dict], set[str], set[str], list[dict], list[dict]]:
    """Read dataset.csv and deduplicate tracks, artists, genres, and relationships."""
    tracks_by_id: dict[str, dict] = {}
    all_artists: set[str] = set()
    all_genres: set[str] = set()
    performed_pairs: set[tuple[str, str]] = set()
    genre_pairs: set[tuple[str, str]] = set()

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            track_id = (row["track_id"] or "").strip()
            if not track_id:
                continue

            track_name = (row["track_name"] or "").strip()
            genre = (row["track_genre"] or "").strip()

            if track_id not in tracks_by_id:
                tracks_by_id[track_id] = {
                    "id": track_id,
                    "name": track_name,
                    "album_name": (row["album_name"] or "").strip(),
                    "popularity": int(float(row["popularity"] or 0)),
                    "duration_ms": int(float(row["duration_ms"] or 0)),
                    "explicit": str(row["explicit"]).strip().lower() == "true",
                    "danceability": float(row["danceability"] or 0.0),
                    "energy": float(row["energy"] or 0.0),
                    "valence": float(row["valence"] or 0.0),
                    "tempo": float(row["tempo"] or 0.0),
                }

            for artist in extract_artists(row["artists"], track_name):
                all_artists.add(artist)
                performed_pairs.add((artist, track_id))

            if genre:
                all_genres.add(genre)
                genre_pairs.add((track_id, genre))

    performed_rows = [{"artist": a, "track_id": t} for a, t in performed_pairs]
    genre_rows = [{"track_id": t, "genre": g} for t, g in genre_pairs]
    return list(tracks_by_id.values()), all_artists, all_genres, performed_rows, genre_rows


def run_batched(session, query: str, rows: list[dict], label: str) -> None:
    """Execute a Cypher UNWIND query in batches."""
    total = len(rows)
    for start in range(0, total, BATCH_SIZE):
        batch = rows[start : start + BATCH_SIZE]
        session.run(query, rows=batch).consume()
    print(f"  - {label}: {total} registros")


def apply_schema(session, schema_path: Path) -> None:
    """Execute all statements in schema.cypher."""
    raw = schema_path.read_text(encoding="utf-8")
    for stmt in [s.strip() for s in raw.split(";") if s.strip()]:
        session.run(stmt).consume()


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "spotify123")

    t0 = time.perf_counter()
    print(f"Lendo {CSV_PATH}...")
    tracks, artists, genres, performed_rows, genre_rows = load_dataset(CSV_PATH)
    print(
        f"Preparado em {time.perf_counter() - t0:.2f}s: "
        f"{len(tracks)} faixas, {len(artists)} artistas, {len(genres)} generos, "
        f"{len(performed_rows)} relacoes PERFORMED, {len(genre_rows)} relacoes IN_GENRE."
    )

    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        driver.verify_connectivity()
        with driver.session() as session:
            print("Aplicando schema (constraints e indices)...")
            apply_schema(session, SCHEMA_PATH)

            print("Importando nos e relacionamentos...")
            run_batched(
                session,
                """
                UNWIND $rows AS row
                MERGE (t:Track {id: row.id})
                SET t.name = row.name,
                    t.album_name = row.album_name,
                    t.popularity = row.popularity,
                    t.duration_ms = row.duration_ms,
                    t.explicit = row.explicit,
                    t.danceability = row.danceability,
                    t.energy = row.energy,
                    t.valence = row.valence,
                    t.tempo = row.tempo
                """,
                tracks,
                "Track",
            )
            run_batched(
                session,
                "UNWIND $rows AS row MERGE (:Genre {name: row.name})",
                [{"name": g} for g in sorted(genres)],
                "Genre",
            )
            run_batched(
                session,
                "UNWIND $rows AS row MERGE (:Artist {name: row.name})",
                [{"name": a} for a in sorted(artists)],
                "Artist",
            )
            run_batched(
                session,
                """
                UNWIND $rows AS row
                MATCH (a:Artist {name: row.artist})
                MATCH (t:Track {id: row.track_id})
                MERGE (a)-[:PERFORMED]->(t)
                """,
                performed_rows,
                "PERFORMED",
            )
            run_batched(
                session,
                """
                UNWIND $rows AS row
                MATCH (t:Track {id: row.track_id})
                MATCH (g:Genre {name: row.genre})
                MERGE (t)-[:IN_GENRE]->(g)
                """,
                genre_rows,
                "IN_GENRE",
            )
    finally:
        driver.close()

    print(f"Importacao concluida em {time.perf_counter() - t0:.2f}s!")


if __name__ == "__main__":
    main()
