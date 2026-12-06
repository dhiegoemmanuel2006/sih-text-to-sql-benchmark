import csv, json, pathlib, sqlite3, time

BASE = pathlib.Path("/home/dhiego-andrade/Área de trabalho/artigo/artigo-textosql-lumi-benchmark/dados")
ORIGEM = BASE / "sih_go" / "sih_go_2020_2026.csv"
DB = BASE / "sih_go" / "sih_go.db"
REF = BASE / "ref" / "csv"
MAPA = json.loads((pathlib.Path(__file__).parent / "mapa_tipos.json").read_text())

# tipos declarados pelo DATASUS no DBF: C=char, N=number (decimals)
TIPO_SQL = {}
for nome, (tipo, tam, dec) in MAPA.items():
    if tipo == "C":
        TIPO_SQL[nome] = "TEXT"
    elif tipo == "N" and dec > 0:
        TIPO_SQL[nome] = "REAL"
    elif tipo == "N":
        TIPO_SQL[nome] = "INTEGER"
    else:
        TIPO_SQL[nome] = "TEXT"
EXTRA = {"arquivo": "TEXT", "competencia": "TEXT"}

def converter(valor, tipo):
    if valor is None:
        return None
    v = valor.strip() if isinstance(valor, str) else valor
    if v == "":
        return None
    if tipo == "INTEGER":
        try:
            return int(float(v))
        except ValueError:
            return None
    if tipo == "REAL":
        try:
            return float(v)
        except ValueError:
            return None
    return v

if DB.exists():
    DB.unlink()

con = sqlite3.connect(DB)
cur = con.cursor()
cur.executescript("""
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;
PRAGMA temp_store = MEMORY;
PRAGMA cache_size = -400000;
""")

with ORIGEM.open(encoding="utf-8", newline="") as f:
    leitor = csv.reader(f)
    cabecalho = [c.strip().lower() for c in next(leitor)]
    tipos = [TIPO_SQL.get(c, "TEXT") for c in cabecalho]
    corpo = ["  id_internacao INTEGER PRIMARY KEY"] + [f"  {c} {t}" for c, t in zip(cabecalho, tipos)]
    cur.execute("CREATE TABLE internacao (\n" + ",\n".join(corpo) + "\n);")
    contagem_tipo = {}
    for t in set(tipos):
        contagem_tipo[t] = tipos.count(t)
    print("colunas:", len(cabecalho), "| tipos:", contagem_tipo)

    placeholders = ",".join("?" * (len(cabecalho) + 1))
    sql = f"INSERT INTO internacao (id_internacao,{','.join(cabecalho)}) VALUES ({placeholders})"
    lote, n, invalidos = [], 0, 0
    t0 = time.time()
    for row in leitor:
        if len(row) != len(cabecalho):
            row = (row + [""] * len(cabecalho))[:len(cabecalho)]
        convertidos = []
        for v, t in zip(row, tipos):
            c = converter(v, t)
            if c is None and v not in (None, "", "None") and t != "TEXT":
                invalidos += 1
            convertidos.append(c)
        lote.append([n + len(lote) + 1] + convertidos)
        if len(lote) >= 20000:
            cur.executemany(sql, lote)
            n += len(lote)
            lote.clear()
            print(f"{n} linhas | {time.time()-t0:.0f}s", flush=True)
    if lote:
        cur.executemany(sql, lote)
        n += len(lote)
    con.commit()
    print("total:", n, "| valores numericos invalidos:", invalidos)

cur.executescript("""
CREATE TABLE cid10 (codigo TEXT PRIMARY KEY, descricao TEXT, capitulo TEXT, descricao_capitulo TEXT);
CREATE TABLE procedimento (codigo TEXT PRIMARY KEY, nome TEXT, complexidade TEXT, sexo TEXT, vl_sh REAL, vl_sa REAL, vl_sp REAL, competencia TEXT);
CREATE TABLE municipio (cod_ibge TEXT PRIMARY KEY, nome TEXT, uf TEXT);
""")

def carregar(tabela, arquivo, cols):
    with (REF / arquivo).open(encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        next(r)
        dados = [row[:len(cols)] for row in r]
    cur.executemany(f"INSERT OR IGNORE INTO {tabela} ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})", dados)
    print(tabela, "->", len(dados))

carregar("cid10", "cid10.csv", ["codigo", "descricao", "capitulo", "descricao_capitulo"])
carregar("procedimento", "procedimento.csv", ["codigo", "nome", "complexidade", "sexo", "vl_sh", "vl_sa", "vl_sp", "competencia"])
carregar("municipio", "municipio.csv", ["cod_ibge", "nome", "uf"])
con.commit()

print("indices...")
for col in ["ano_cmpt", "mes_cmpt", "munic_res", "munic_mov", "cnes", "diag_princ", "proc_rea", "dt_inter", "morte"]:
    cur.execute(f"CREATE INDEX idx_{col} ON internacao({col})")
con.commit()
cur.execute("ANALYZE")
con.commit()

print("\ntabelas:")
for (t,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
    print(f"  {t}: {cur.execute(f'SELECT count(*) FROM {t}').fetchone()[0]}")
print("verificacao: sum(val_tot) 2024 =", cur.execute("SELECT round(sum(val_tot),2) FROM internacao WHERE ano_cmpt='2024'").fetchone()[0])
con.close()
print("banco:", DB, f"{DB.stat().st_size/1e6:.0f} MB")
