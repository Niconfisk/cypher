"""Execute and validate all 4 Cypher queries against the Neo4j database."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "spotify123")

    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        driver.verify_connectivity()
        with driver.session() as session:
            # Counts
            counts = session.run(
                """
                RETURN
                  count { MATCH (:Artist) } AS artists,
                  count { MATCH (:Track) } AS tracks,
                  count { MATCH (:Genre) } AS genres,
                  count { MATCH ()-[:PERFORMED]->() } AS performed,
                  count { MATCH ()-[:IN_GENRE]->() } AS in_genre
                """
            ).single()
            print("Totais no grafo:", dict(counts))

            # 1. Maiores colaboradores
            print("\n=== 1. Maiores colaboradores (Top 10) ===")
            q1 = session.run(
                """
                MATCH (a:Artist)-[:PERFORMED]->(t:Track)<-[:PERFORMED]-(co:Artist)
                WHERE a <> co
                RETURN a.name AS artista,
                       count(DISTINCT t) AS faixas_em_colab,
                       count(DISTINCT co) AS parceiros_unicos
                ORDER BY faixas_em_colab DESC, parceiros_unicos DESC
                LIMIT 10
                """
            ).data()
            assert len(q1) > 0, "Consulta 1 não retornou resultados"
            for row in q1[:5]:
                print(row)

            # 2. Ponte entre estilos
            print("\n=== 2. Ponte entre estilos (>= 3 generos, Top 10) ===")
            q2 = session.run(
                """
                MATCH (a:Artist)-[:PERFORMED]->(:Track)-[:IN_GENRE]->(g:Genre)
                WITH a, collect(DISTINCT g.name) AS generos
                WHERE size(generos) >= 3
                RETURN a.name AS artista,
                       size(generos) AS qtd_generos,
                       generos
                ORDER BY qtd_generos DESC, a.name ASC
                LIMIT 10
                """
            ).data()
            assert len(q2) > 0, "Consulta 2 não retornou resultados"
            assert all(r["qtd_generos"] >= 3 for r in q2)
            for row in q2[:5]:
                print(row)

            # 3. Descoberta de artistas (Anitta e Coldplay)
            for target in ("Anitta", "Coldplay"):
                print(f"\n=== 3. Descoberta de artistas para '{target}' ===")
                q3 = session.run(
                    """
                    MATCH (alvo:Artist {name: $artistName})-[:PERFORMED]->(:Track)<-[:PERFORMED]-(parceiro:Artist)
                    WHERE parceiro <> alvo
                    MATCH (parceiro)-[:PERFORMED]->(:Track)<-[:PERFORMED]-(descoberta:Artist)
                    WHERE descoberta <> alvo
                      AND descoberta <> parceiro
                      AND NOT (alvo)-[:PERFORMED]->(:Track)<-[:PERFORMED]-(descoberta)
                    RETURN descoberta.name AS artista_recomendado,
                           count(DISTINCT parceiro) AS parceiros_em_comum,
                           collect(DISTINCT parceiro.name) AS ponte_via
                    ORDER BY parceiros_em_comum DESC, artista_recomendado ASC
                    LIMIT 10
                    """,
                    artistName=target,
                ).data()
                print(f"  Encontrados: {len(q3)} (mostrando ate 5)")
                for row in q3[:5]:
                    print(" ", row)

            # 4. Playlist por energia
            # First find a genre that has tracks with popularity > 80 and energy > 0.8
            sample_genre = session.run(
                """
                MATCH (t:Track)-[:IN_GENRE]->(g:Genre)
                WHERE t.popularity > 80 AND t.energy > 0.8
                RETURN g.name AS genero, count(DISTINCT t) AS qtd
                ORDER BY qtd DESC
                LIMIT 1
                """
            ).single()
            assert sample_genre is not None, "Nenhum genero atende aos criterios da Consulta 4"
            genre_name = sample_genre["genero"]
            print(f"\n=== 4. Playlist por energia (genero='{genre_name}') ===")
            q4 = session.run(
                """
                MATCH (t:Track)-[:IN_GENRE]->(g:Genre {name: $genreName})
                WHERE t.popularity > 80 AND t.energy > 0.8
                OPTIONAL MATCH (a:Artist)-[:PERFORMED]->(t)
                RETURN g.name AS genero,
                       t.name AS musica,
                       collect(DISTINCT a.name) AS artistas,
                       t.popularity AS popularidade,
                       t.energy AS energia,
                       t.danceability AS dancabilidade
                ORDER BY t.danceability DESC, t.popularity DESC
                LIMIT 10
                """,
                genreName=genre_name,
            ).data()
            assert len(q4) > 0, "Consulta 4 não retornou resultados"
            assert all(r["popularidade"] > 80 and r["energia"] > 0.8 for r in q4)
            dance_vals = [r["dancabilidade"] for r in q4]
            assert dance_vals == sorted(dance_vals, reverse=True), "Ordenacao incorreta!"
            for row in q4[:5]:
                print(row)

        print("\nTodas as 4 consultas foram validadas com sucesso!")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
