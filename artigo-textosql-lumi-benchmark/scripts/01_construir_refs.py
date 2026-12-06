import csv, pathlib, re

BASE = pathlib.Path("/home/dhiego-andrade/Área de trabalho/artigo/artigo-textosql-lumi-benchmark/dados")
REF = BASE / "ref"
SAIDA = REF / "csv"
SAIDA.mkdir(exist_ok=True)

# ---------------- CID-10 ----------------
capitulos = []
with (REF / "cid10" / "CID-10-CAPITULOS.CSV").open(encoding="latin-1", newline="") as f:
    for row in csv.DictReader(f, delimiter=";"):
        capitulos.append((row["CATINIC"].strip(), row["CATFIM"].strip(), row["NUMCAP"].strip(), row["DESCRICAO"].strip()))

def capitulo_de(codigo):
    cat = codigo[:3]
    for ini, fim, num, desc in capitulos:
        if ini <= cat <= fim:
            return num, desc
    return "", ""

linhas_cid = 0
with (SAIDA / "cid10.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["codigo", "descricao", "capitulo", "descricao_capitulo"])
    with (REF / "cid10" / "CID-10-SUBCATEGORIAS.CSV").open(encoding="latin-1", newline="") as f2:
        for row in csv.DictReader(f2, delimiter=";"):
            cod = row["SUBCAT"].strip()
            if not cod:
                continue
            num, desc = capitulo_de(cod)
            w.writerow([cod, row["DESCRICAO"].strip(), num, desc])
            linhas_cid += 1
print("cid10:", linhas_cid)

# ---------------- SIGTAP procedimentos ----------------
lay = {}
with (REF / "sigtap" / "tb_procedimento_layout.txt").open(encoding="latin-1") as f:
    for row in csv.DictReader(f):
        lay[row["Coluna"]] = (int(row["Inicio"]) - 1, int(row["Fim"]), row["Tipo"])

def campo(linha, nome):
    ini, fim, tipo = lay[nome]
    v = linha[ini:fim].strip()
    if tipo == "NUMBER" and v:
        try:
            return str(round(int(v) / 100, 2)) if nome.startswith("VL_") else str(int(v))
        except ValueError:
            return v
    return v

linhas_proc = 0
with (SAIDA / "procedimento.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["codigo", "nome", "complexidade", "sexo", "vl_sh", "vl_sa", "vl_sp", "competencia"])
    with (REF / "sigtap" / "tb_procedimento.txt").open(encoding="latin-1") as f2:
        for linha in f2:
            if len(linha) < 336:
                continue
            w.writerow([
                campo(linha, "CO_PROCEDIMENTO"),
                campo(linha, "NO_PROCEDIMENTO"),
                campo(linha, "TP_COMPLEXIDADE"),
                campo(linha, "TP_SEXO"),
                campo(linha, "VL_SH"),
                campo(linha, "VL_SA"),
                campo(linha, "VL_SP"),
                campo(linha, "DT_COMPETENCIA"),
            ])
            linhas_proc += 1
print("procedimento:", linhas_proc)

# ---------------- municipios ----------------
UFS = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO",
       "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL",
       "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR",
       "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF"}

padrao = re.compile(r"^\s*\d+\s+(\d{6})\s+(.+?)\s+(\d{6}),(\d{6})\s*$")
linhas_mun = 0
vistos = set()
with (SAIDA / "municipio.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["cod_ibge", "nome", "uf"])
    with (REF / "tabsih" / "CNV" / "BR_municip.cnv").open(encoding="latin-1") as f2:
        for linha in f2:
            m = padrao.match(linha)
            if not m:
                continue
            cod, nome, ini, fim = m.group(1), m.group(2).strip(), m.group(3), m.group(4)
            if cod in vistos:
                continue
            vistos.add(cod)
            w.writerow([cod, nome, UFS.get(cod[:2], "")])
            linhas_mun += 1
print("municipio:", linhas_mun)
