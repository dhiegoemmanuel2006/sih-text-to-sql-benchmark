"""Auditoria completa: executa gabarito e resposta, compara linhas, colunas, valores e ordem.

Vereditos por caso:
- executou: a consulta rodou sem erro no motor
- colunas_ok: mesmo numero de colunas
- linhas_ok: mesmo multiconjunto de linhas, valores iguais em 2 casas
- ordem_ok: mesma sequencia de linhas (so exigida quando o gabarito tem ORDER BY)
- exato: todos os anteriores verdadeiros

Gera resultados/auditoria_v4.xlsx e imprime o resumo.
"""

import json, pathlib, re, sqlite3, sys, time
from collections import Counter, defaultdict
from decimal import Decimal

import psycopg2

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
import argparse
_ap = argparse.ArgumentParser()
_ap.add_argument("--tag", default="v4")
_args, _ = _ap.parse_known_args()
BRUTO = RAIZ / "resultados" / f"bruto_dialetos_{_args.tag}"
SAIDA = RAIZ / "resultados" / f"auditoria_{_args.tag}.xlsx"
PG = dict(host="127.0.0.1", port=5433, dbname="sih", user="dsa", password="sih_local")
LIMITE_S = 120


def executar_sqlite(sql):
    con = sqlite3.connect(BANCO)
    fim = time.time() + LIMITE_S
    con.set_progress_handler(lambda: 1 if time.time() > fim else 0, 20000)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        return True, cols, cur.fetchall(), None
    except Exception as e:
        return False, [], [], f"{type(e).__name__}: {str(e)[:120]}"
    finally:
        con.close()


def executar_postgres(sql):
    con = None
    try:
        con = psycopg2.connect(**PG)
        con.autocommit = True
        cur = con.cursor()
        cur.execute(f"SET statement_timeout = {LIMITE_S * 1000}")
        cur.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        return True, cols, cur.fetchall(), None
    except Exception as e:
        return False, [], [], f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"
    finally:
        if con:
            con.close()


EXECUTAR = {"sqlite": executar_sqlite, "postgres": executar_postgres}


def valor(v):
    if isinstance(v, float):
        return round(v, 2)
    if isinstance(v, Decimal):
        return round(float(v), 2)
    return v


def linha_tupla(linha):
    return tuple(valor(v) for v in linha)


def comparar(linhas_ouro, linhas_pred, tem_order_by):
    a = [linha_tupla(l) for l in linhas_ouro]
    b = [linha_tupla(l) for l in linhas_pred]
    multiset_ok = Counter(a) == Counter(b)
    ordem_ok = (a == b) if tem_order_by else True
    return multiset_ok, ordem_ok, a, b


def diferenca(a, b, maximo=3):
    sa, sb = Counter(a), Counter(b)
    faltando = list((sa - sb).elements())[:maximo]
    sobrando = list((sb - sa).elements())[:maximo]
    return faltando, sobrando


def main():
    perguntas = {}
    import csv
    for l in csv.DictReader((RAIZ / "dataset_hf" / "data" / "perguntas.csv").open(encoding="utf-8")):
        perguntas[l["id"]] = l

    casos = []
    for arq in sorted(BRUTO.glob("*.jsonl")):
        dialeto = "postgres" if arq.stem.endswith("__postgres") else "sqlite"
        for linha in arq.open(encoding="utf-8"):
            d = json.loads(linha)
            casos.append((dialeto, d))

    print(f"casos: {len(casos)}")

    resultados = []
    for dialeto, d in casos:
        executar = EXECUTAR[dialeto]
        ok_ouro, col_ouro, lin_ouro, erro_ouro = executar(d["sql_ouro"])
        base = {"dialeto": dialeto, "modelo": d["modelo"], "id": d["id"],
                "nivel": d.get("nivel"), "pergunta": d["pergunta"],
                "sql_ouro": d["sql_ouro"], "sql_previsto": d.get("sql_previsto")}
        if not ok_ouro:
            resultados.append({**base, "executou": False, "colunas_ok": False, "linhas_ok": False,
                               "ordem_ok": False, "exato": False, "erro_execucao": "GABARITO FALHOU",
                               "detalhe": str(erro_ouro)})
            continue
        ok, col_pred, lin_pred, erro = executar(d.get("sql_previsto") or "")
        if not ok:
            resultados.append({**base, "executou": False, "colunas_ok": False, "linhas_ok": False,
                               "ordem_ok": False, "exato": False,
                               "erro_execucao": str(erro)[:150], "detalhe": ""})
            continue
        colunas_ok = len(col_ouro) == len(col_pred)
        tem_order = "order by" in d["sql_ouro"].lower()
        if colunas_ok:
            linhas_ok, ordem_ok, a, b = comparar(lin_ouro, lin_pred, tem_order)
            faltando, sobrando = diferenca(a, b) if not linhas_ok else ([], [])
            detalhe = ""
            if not linhas_ok:
                detalhe = f"faltando={faltando} sobrando={sobrando}"
            elif not ordem_ok:
                detalhe = "valores iguais, ordem diferente"
        else:
            linhas_ok = ordem_ok = False
            detalhe = f"colunas ouro={len(col_ouro)} pred={len(col_pred)}"
        resultados.append({**base,
                           "executou": True, "colunas_ok": colunas_ok,
                           "linhas_ok": linhas_ok, "ordem_ok": ordem_ok,
                           "exato": bool(colunas_ok and linhas_ok and ordem_ok),
                           "erro_execucao": "", "detalhe": detalhe})

    # resumo
    chaves = sorted({(r["modelo"], r["dialeto"]) for r in resultados})
    print(f"\n{'modelo':44}{'dialeto':10}{'rodou':>7}{'colunas':>9}{'valores':>9}{'ordem':>7}{'exato':>7}")
    resumo = []
    for modelo, dialeto in chaves:
        rs = [r for r in resultados if r["modelo"] == modelo and r["dialeto"] == dialeto]
        n = len(rs)
        rodou = sum(1 for r in rs if r["executou"])
        col = sum(1 for r in rs if r["colunas_ok"])
        val = sum(1 for r in rs if r["linhas_ok"])
        od = sum(1 for r in rs if r["ordem_ok"])
        ex = sum(1 for r in rs if r["exato"])
        resumo.append((modelo, dialeto, n, rodou, col, val, od, ex))
        print(f"{modelo:44}{dialeto:10}{rodou:>7}{col:>9}{val:>9}{od:>7}{ex:>7}")

    try:
        import openpyxl
        from openpyxl.styles import Font
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "resumo"
        ws.append(["modelo", "dialeto", "casos", "rodou", "colunas_ok", "valores_ok",
                   "ordem_ok", "exato", "exato%"])
        for modelo, dialeto, n, rodou, col, val, od, ex in resumo:
            ws.append([modelo, dialeto, n, rodou, col, val, od, ex, round(100 * ex / n, 1)])
        ws2 = wb.create_sheet("casos")
        ws2.append(["modelo", "dialeto", "id", "nivel", "pergunta", "sql_ouro", "sql_previsto",
                    "executou", "colunas_ok", "valores_ok", "ordem_ok", "exato", "erro", "detalhe"])
        for r in resultados:
            ws2.append([r["modelo"], r["dialeto"], r["id"], r["nivel"], r["pergunta"],
                        r["sql_ouro"], r["sql_previsto"], r["executou"], r["colunas_ok"],
                        r["linhas_ok"], r["ordem_ok"], r["exato"], r["erro_execucao"], r["detalhe"]])
        for aba in (ws, ws2):
            for c in aba[1]:
                c.font = Font(bold=True)
            for coluna in aba.columns:
                maior = max((len(str(c.value)) if c.value is not None else 0) for c in coluna)
                aba.column_dimensions[coluna[0].column_letter].width = min(max(10, maior + 2), 60)
        wb.save(SAIDA)
        print("\nexcel:", SAIDA)
    except ImportError:
        print("openpyxl ausente")


if __name__ == "__main__":
    main()
