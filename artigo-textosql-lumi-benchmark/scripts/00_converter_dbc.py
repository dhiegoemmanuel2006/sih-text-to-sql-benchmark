import csv, json, pathlib, os, sys, tempfile
from pyreaddbc import dbc2dbf
from dbfread import DBF

BASE = pathlib.Path("/home/dhiego-andrade/Área de trabalho/artigo/artigo-textosql-lumi-benchmark/dados/sih_go")
DBC = BASE / "dbc"
SAIDA = BASE / "sih_go_2020_2026.csv"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="dbf_"))
print("tmp:", TMP)

arquivos = sorted(DBC.glob("*.dbc"))
mols = []
for i, arq in enumerate(arquivos, 1):
    dbf = TMP / f"{arq.stem}.dbf"
    try:
        dbc2dbf(str(arq), str(dbf))
        campos = list(DBF(str(dbf), encoding="latin-1", load=False).field_names)
        mols.append((arq, dbf, campos, arq.stem[-4:]))
    except Exception as e:
        print(f"FALHA decompress {arq.name}: {e}")
    if i % 10 == 0:
        print(f"decomprimidos {i}/{len(arquivos)}")

# uniao dos campos preservando a ordem de primeira aparicao
uniao = []
for _, _, campos, _ in mols:
    for c in campos:
        if c not in uniao:
            uniao.append(c)
extra = ["ARQUIVO", "COMPETENCIA"]
print("campos na uniao:", len(uniao), "| extras:", extra)
novos = sorted({c for c in uniao} - set(mols[0][2]))
if novos:
    print("campos que nao existiam no primeiro arquivo:", novos)

total = 0
with SAIDA.open("w", newline="", encoding="utf-8") as fout:
    w = csv.writer(fout)
    w.writerow(uniao + extra)
    for arq, dbf, campos, comp in mols:
        tabela = DBF(str(dbf), encoding="latin-1", load=False, ignore_missing_memofile=True)
        n = 0
        for rec in tabela:
            linha = []
            for c in uniao:
                v = rec.get(c)
                linha.append("" if v is None else (v.strip() if isinstance(v, str) else v))
            linha += [arq.name, comp]
            w.writerow(linha)
            n += 1
        total += n
        print(f"{arq.name} -> {n} linhas | acumulado {total}")

print("\ntotal:", total, "| linhas de dados")
print("csv:", SAIDA, f"{SAIDA.stat().st_size/1e6:.1f} MB")

for _, dbf, _, _ in mols:
    if dbf.exists():
        os.unlink(dbf)
