import csv, json, pathlib, sqlite3, subprocess, sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
CSV_SIMPLES = RAIZ / "dataset_hf" / "data" / "perguntas.csv"
CSV_COMPLETO = RAIZ / "dataset_hf" / "data" / "perguntas_sih.csv"

Q = [
 ("sih01", "Quantas internações foram registradas em Goiás em 2024?", "facil",
  "SELECT count(*) FROM internacao WHERE ano_cmpt = '2024'"),

 ("sih02", "Qual foi o gasto total do SUS com internações em cada ano, de 2020 a 2026?", "facil",
  "SELECT ano_cmpt, round(sum(val_tot), 2) AS gasto FROM internacao GROUP BY ano_cmpt ORDER BY ano_cmpt"),

 ("sih03", "Quais são os 10 municípios com mais internações em 2024?", "facil",
  "SELECT m.nome, count(*) AS total FROM internacao i JOIN municipio m ON m.cod_ibge = i.munic_res WHERE i.ano_cmpt = '2024' GROUP BY m.cod_ibge, m.nome ORDER BY total DESC, m.cod_ibge ASC LIMIT 10"),

 ("sih04", "Quantas internações terminaram em óbito em 2023?", "facil",
  "SELECT count(*) FROM internacao WHERE ano_cmpt = '2023' AND morte = 1"),

 ("sih05", "Qual foi o tempo médio de permanência hospitalar em 2024, em dias?", "facil",
  "SELECT round(avg(dias_perm), 2) AS media_dias FROM internacao WHERE ano_cmpt = '2024'"),

 ("sih06", "Quais são os 5 capítulos da CID-10 com mais internações?", "facil",
  "SELECT c.capitulo, c.descricao_capitulo, count(*) AS total FROM internacao i JOIN cid10 c ON c.codigo = i.diag_princ GROUP BY c.capitulo, c.descricao_capitulo ORDER BY total DESC, c.capitulo ASC LIMIT 5"),

 ("sih07", "Qual o gasto total por capítulo da CID-10 em 2024, do maior para o menor?", "medio",
  "SELECT c.capitulo, c.descricao_capitulo, round(sum(i.val_tot), 2) AS gasto FROM internacao i JOIN cid10 c ON c.codigo = i.diag_princ WHERE i.ano_cmpt = '2024' GROUP BY c.capitulo, c.descricao_capitulo ORDER BY gasto DESC, c.capitulo ASC"),

 ("sih08", "Mostre o número de internações mês a mês em 2024.", "medio",
  "SELECT mes_cmpt, count(*) AS total FROM internacao WHERE ano_cmpt = '2024' GROUP BY mes_cmpt ORDER BY mes_cmpt"),

 ("sih09", "Quais são os 10 procedimentos realizados com maior gasto total em 2024?", "medio",
  "SELECT p.nome, round(sum(i.val_tot), 2) AS gasto FROM internacao i JOIN procedimento p ON p.codigo = i.proc_rea WHERE i.ano_cmpt = '2024' GROUP BY p.codigo, p.nome ORDER BY gasto DESC, p.codigo ASC LIMIT 10"),

 ("sih10", "Qual o percentual de internações que usaram UTI, por ano?", "medio",
  "SELECT ano_cmpt, round(100.0 * sum(CASE WHEN marca_uti <> '00' THEN 1 ELSE 0 END) / count(*), 2) AS pct_uti FROM internacao GROUP BY ano_cmpt ORDER BY ano_cmpt"),

 ("sih11", "Qual o gasto médio por internação, separado por sexo, em 2025?", "medio",
  "SELECT sexo, round(avg(val_tot), 2) AS gasto_medio FROM internacao WHERE ano_cmpt = '2025' GROUP BY sexo ORDER BY sexo"),

 ("sih12", "Quais municípios tiveram mortalidade hospitalar acima de 5% em 2024, considerando apenas os com pelo menos 100 internações?", "medio",
  "SELECT m.nome, count(*) AS internacoes, round(100.0 * avg(i.morte), 2) AS pct_mortalidade FROM internacao i JOIN municipio m ON m.cod_ibge = i.munic_res WHERE i.ano_cmpt = '2024' GROUP BY m.cod_ibge, m.nome HAVING count(*) >= 100 AND avg(i.morte) > 0.05 ORDER BY pct_mortalidade DESC, m.cod_ibge ASC"),

 ("sih13", "Quantas internações de pacientes residentes em outros estados foram realizadas em Goiás em 2024?", "medio",
  "SELECT count(*) FROM internacao WHERE ano_cmpt = '2024' AND munic_res NOT LIKE '52%'"),

 ("sih14", "Qual a diferença entre o tempo médio de permanência de quem usou UTI e de quem não usou, em 2024?", "medio",
  "SELECT round(avg(CASE WHEN marca_uti <> '00' THEN dias_perm END), 2) AS media_com_uti, round(avg(CASE WHEN marca_uti = '00' THEN dias_perm END), 2) AS media_sem_uti, round(avg(CASE WHEN marca_uti <> '00' THEN dias_perm END) - avg(CASE WHEN marca_uti = '00' THEN dias_perm END), 2) AS diferenca FROM internacao WHERE ano_cmpt = '2024'"),

 ("sih15", "Entre os municípios com mais de 500 internações em 2024, quais 10 têm o maior gasto médio por internação?", "dificil",
  "SELECT m.nome, count(*) AS internacoes, round(avg(i.val_tot), 2) AS gasto_medio FROM internacao i JOIN municipio m ON m.cod_ibge = i.munic_res WHERE i.ano_cmpt = '2024' GROUP BY m.cod_ibge, m.nome HAVING count(*) > 500 ORDER BY gasto_medio DESC, m.cod_ibge ASC LIMIT 10"),

 ("sih16", "Qual o percentual do gasto total que foi com UTI, ano a ano?", "dificil",
  "SELECT ano_cmpt, round(100.0 * sum(val_uti) / sum(val_tot), 2) AS pct_gasto_uti FROM internacao GROUP BY ano_cmpt ORDER BY ano_cmpt"),

 ("sih17", "Quais capítulos da CID-10 tiveram crescimento de internações acima de 20% de 2023 para 2024?", "dificil",
  "SELECT t.capitulo, t.em_2023, t.em_2024, t.crescimento FROM (SELECT c.capitulo, sum(CASE WHEN i.ano_cmpt = '2023' THEN 1 ELSE 0 END) AS em_2023, sum(CASE WHEN i.ano_cmpt = '2024' THEN 1 ELSE 0 END) AS em_2024, round(100.0 * (sum(CASE WHEN i.ano_cmpt = '2024' THEN 1 ELSE 0 END) - sum(CASE WHEN i.ano_cmpt = '2023' THEN 1 ELSE 0 END)) / sum(CASE WHEN i.ano_cmpt = '2023' THEN 1 ELSE 0 END), 2) AS crescimento FROM internacao i JOIN cid10 c ON c.codigo = i.diag_princ WHERE i.ano_cmpt IN ('2023', '2024') GROUP BY c.capitulo) t WHERE t.em_2023 > 0 AND t.crescimento > 20 ORDER BY t.crescimento DESC, t.capitulo ASC"),

 ("sih18", "Mostre a distribuição das internações de 2024 por faixa etária, considerando apenas pacientes com idade registrada em anos, e por sexo.", "dificil",
  "SELECT CASE WHEN idade < 1 THEN '0' WHEN idade < 5 THEN '1-4' WHEN idade < 15 THEN '5-14' WHEN idade < 30 THEN '15-29' WHEN idade < 45 THEN '30-44' WHEN idade < 60 THEN '45-59' WHEN idade < 75 THEN '60-74' ELSE '75+' END AS faixa_etaria, sexo, count(*) AS total FROM internacao WHERE ano_cmpt = '2024' AND cod_idade = '4' GROUP BY faixa_etaria, sexo ORDER BY min(idade), sexo"),

 ("sih19", "Quais são os 10 procedimentos de alta complexidade mais realizados em 2024, e qual o tempo médio de permanência de cada um?", "dificil",
  "SELECT p.nome, count(*) AS internacoes, round(avg(i.dias_perm), 2) AS media_dias FROM internacao i JOIN procedimento p ON p.codigo = i.proc_rea WHERE i.ano_cmpt = '2024' AND p.complexidade = '3' GROUP BY p.codigo, p.nome ORDER BY internacoes DESC, p.codigo ASC LIMIT 10"),

 ("sih20", "Comparando 2020 e 2024, qual capítulo da CID-10 teve o maior aumento no tempo médio de permanência?", "dificil",
  "SELECT t.capitulo, t.media_2020, t.media_2024, round(t.media_2024 - t.media_2020, 2) AS aumento FROM (SELECT c.capitulo, round(avg(CASE WHEN i.ano_cmpt = '2020' THEN i.dias_perm END), 2) AS media_2020, round(avg(CASE WHEN i.ano_cmpt = '2024' THEN i.dias_perm END), 2) AS media_2024 FROM internacao i JOIN cid10 c ON c.codigo = i.diag_princ WHERE i.ano_cmpt IN ('2020', '2024') GROUP BY c.capitulo) t WHERE t.media_2020 IS NOT NULL AND t.media_2024 IS NOT NULL ORDER BY aumento DESC, t.capitulo ASC LIMIT 1"),
]

falhas = 0
con = sqlite3.connect(BANCO)
for pid, pergunta, dif, sql in Q:
    try:
        linhas = con.execute(sql).fetchall()
        print(f"SQLITE {pid} [{dif:7}] {len(linhas):3} linha(s) | {pergunta[:58]}")
    except Exception as e:
        falhas += 1
        print(f"SQLITE {pid} ERRO: {e}")
con.close()

if falhas:
    sys.exit("abortado por falha no SQLite")

for pid, pergunta, dif, sql in Q:
    r = subprocess.run(["docker", "exec", "sih_postgres", "psql", "-U", "dsa", "-d", "sih", "-tAc", sql],
                       capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        falhas += 1
        print(f"PG {pid} ERRO: {r.stderr.strip()[:160]}")
if falhas:
    sys.exit("abortado por falha no Postgres")
print("\n20/20 executam nos dois motores")

with CSV_COMPLETO.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "pergunta_pt", "db_id", "sql_ouro", "dialeto", "dificuldade", "anotador"])
    for pid, pergunta, dif, sql in Q:
        w.writerow([pid, pergunta, "sih_go", sql, "sqlite", dif, "dhiego"])

with CSV_SIMPLES.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "pergunta", "nivel_dificuldade", "sql_ouro"])
    for pid, pergunta, dif, sql in Q:
        w.writerow([pid, pergunta, dif, sql])

print("atualizados:", CSV_SIMPLES.name, "e", CSV_COMPLETO.name)
