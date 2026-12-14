// ============================================================================
// 1. Maiores colaboradores:
//    Artistas com o maior numero de parcerias (feats), ou seja, musicas
//    compartilhadas com outros artistas.
// ============================================================================
MATCH (a:Artist)-[:PERFORMED]->(t:Track)<-[:PERFORMED]-(co:Artist)
WHERE a <> co
RETURN a.name AS artista,
       count(DISTINCT t) AS faixas_em_colab,
       count(DISTINCT co) AS parceiros_unicos
ORDER BY faixas_em_colab DESC, parceiros_unicos DESC
LIMIT 10;


// ============================================================================
// 2. Ponte entre estilos:
//    Artistas que possuem musicas classificadas em 3 ou mais generos (Genre)
//    diferentes.
// ============================================================================
MATCH (a:Artist)-[:PERFORMED]->(:Track)-[:IN_GENRE]->(g:Genre)
WITH a, collect(DISTINCT g.name) AS generos
WHERE size(generos) >= 3
RETURN a.name AS artista,
       size(generos) AS qtd_generos,
       generos
ORDER BY qtd_generos DESC, a.name ASC
LIMIT 20;


// ============================================================================
// 3. Descoberta de artistas:
//    Dado um artista (ex.: 'Anitta' ou 'Coldplay'), encontra artistas que
//    colaboraram com os parceiros musicais dele, mas nunca gravaram uma faixa
//    diretamente com ele.
// ============================================================================
// :param artistName => 'Anitta';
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
LIMIT 20;


// ============================================================================
// 4. Playlist por energia:
//    Musicas de um mesmo genero com alta popularidade (> 80) e alta energia
//    (> 0.8), ordenadas pelas mais dancantes.
// ============================================================================
// :param genreName => 'pop';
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
LIMIT 20;
