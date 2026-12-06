import csv, json, pathlib

BASE = pathlib.Path("/home/dhiego-andrade/Área de trabalho/artigo/artigo-textosql-lumi-benchmark/dados")
CSV = BASE / "sih_go" / "sih_go_2020_2026.csv"
DOCKER = BASE / "sih_go" / "docker" / "init"
DOCKER.mkdir(parents=True, exist_ok=True)
MAPA = json.loads((pathlib.Path(__file__).parent / "mapa_tipos.json").read_text())

with CSV.open(encoding="utf-8", newline="") as f:
    colunas = [c.strip().lower() for c in next(csv.reader(f))]

def tipo_pg(nome):
    if nome not in MAPA:
        return "TEXT"
    tipo, tam, dec = MAPA[nome]
    if tipo == "C":
        return "TEXT"
    if tipo == "N" and dec > 0:
        return "NUMERIC(16,2)"
    if tipo == "N":
        return "INTEGER"
    return "TEXT"

tipos = {c: tipo_pg(c) for c in colunas}
tipos["arquivo"] = "TEXT"
tipos["competencia"] = "TEXT"

corpo = ["  id_internacao BIGSERIAL PRIMARY KEY"] + [f"  {c} {tipos[c]}" for c in colunas]
ddl = ["CREATE TABLE internacao (", ",\n".join(corpo), ");", ""]
ddl.append("CREATE TABLE cid10 (codigo TEXT PRIMARY KEY, descricao TEXT, capitulo TEXT, descricao_capitulo TEXT);")
ddl.append("CREATE TABLE procedimento (codigo TEXT PRIMARY KEY, nome TEXT, complexidade TEXT, sexo TEXT, vl_sh NUMERIC, vl_sa NUMERIC, vl_sp NUMERIC, competencia TEXT);")
ddl.append("CREATE TABLE municipio (cod_ibge TEXT PRIMARY KEY, nome TEXT, uf TEXT);")
(DOCKER / "01_schema.sql").write_text("\n".join(ddl) + "\n", encoding="utf-8")

stg_cols = ",\n".join(f"  {c} TEXT" for c in colunas)
casts = []
for c in colunas:
    t = tipos[c]
    if t == "INTEGER":
        casts.append(f"  NULLIF(trim({c}), '')::integer AS {c}")
    elif t.startswith("NUMERIC"):
        casts.append(f"  NULLIF(trim({c}), '')::numeric(16,2) AS {c}")
    else:
        casts.append(f"  NULLIF({c}, '') AS {c}")

load = [
    "CREATE TABLE stg_internacao (",
    stg_cols,
    ");",
    f"\\copy stg_internacao ({', '.join(colunas)}) FROM '/data/sih_go/sih_go_2020_2026.csv' WITH (FORMAT csv, HEADER true)",
    f"INSERT INTO internacao ({', '.join(colunas)}) SELECT",
    ",\n".join(casts),
    "FROM stg_internacao;",
    "DROP TABLE stg_internacao;",
    "\\copy cid10 FROM '/data/ref/csv/cid10.csv' WITH (FORMAT csv, HEADER true)",
    "\\copy procedimento FROM '/data/ref/csv/procedimento.csv' WITH (FORMAT csv, HEADER true)",
    "\\copy municipio FROM '/data/ref/csv/municipio.csv' WITH (FORMAT csv, HEADER true)",
    "CREATE INDEX idx_ano_cmpt ON internacao(ano_cmpt);",
    "CREATE INDEX idx_mes_cmpt ON internacao(mes_cmpt);",
    "CREATE INDEX idx_munic_res ON internacao(munic_res);",
    "CREATE INDEX idx_munic_mov ON internacao(munic_mov);",
    "CREATE INDEX idx_cnes ON internacao(cnes);",
    "CREATE INDEX idx_diag_princ ON internacao(diag_princ);",
    "CREATE INDEX idx_proc_rea ON internacao(proc_rea);",
    "CREATE INDEX idx_dt_inter ON internacao(dt_inter);",
    "ANALYZE;",
]
(DOCKER / "02_load.sql").write_text("\n".join(load) + "\n", encoding="utf-8")

from collections import Counter
print("gerado em", DOCKER.parent)
print("tipos:", Counter(tipos.values()))
