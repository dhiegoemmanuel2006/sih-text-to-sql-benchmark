"""Reavalia os JSONL já gravados e regenera o Excel, sem chamar a API.

Regra de EX: compara multiconjunto de linhas com valores numéricos arredondados
a 2 casas. O SQL ouro usa round(...,2) em algumas perguntas; sem essa tolerância,
uma resposta correta que devolve o valor cheio é marcada como errada.

    python3 avaliar_resultados.py
"""

import json
import pathlib
import itertools
import re
import sqlite3
import time
from collections import Counter

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
BRUTO = RAIZ / "resultados" / "bruto"
EXCEL = RAIZ / "resultados" / "comparativo_openrouter.xlsx"

ORDEM = [
    "anthropic/claude-opus-5.5",
    "google/gemma-3-4b-it",
    "meta-llama/llama-3.1-8b-instruct",
    "meta-llama/llama-3.2-3b-instruct",
    "qwen/qwen3-coder-30b-a3b-instruct",
]


def normalizar(sql):
    if not sql:
        return ""
    return re.sub(r"\s+", " ", sql.strip().rstrip(";")).lower()


def executar(sql, limite_s=60):
    if not sql:
        return False, [], [], "sem SQL"
    con = sqlite3.connect(BANCO)
    fim = time.time() + limite_s
    con.set_progress_handler(lambda: 1 if time.time() > fim else 0, 20000)
    try:
        cur = con.execute(sql)
        colunas = [d[0] for d in cur.description] if cur.description else []
        linhas = cur.fetchall()
        return True, colunas, linhas, None
    except Exception as e:
        return False, [], [], f"{type(e).__name__}: {e}"
    finally:
        con.close()


def valor(v):
    if isinstance(v, float):
        return round(v, 2)
    return v


def multiconjunto(linhas):
    return sorted((tuple(valor(v) for v in l) for l in linhas), key=str)


def classificar(erro, ex, sql_prev, sql_ouro):
    if ex:
        return "acerto"
    if not sql_prev:
        return "sem_sql"
    e = (erro or "").lower()
    if "syntax" in e:
        return "sintaxe"
    if "no such table" in e:
        return "tabela_inexistente"
    if "no such column" in e:
        return "coluna_inexistente"
    g, p = normalizar(sql_ouro), normalizar(sql_prev)
    if "group by" in g and "group by" not in p:
        return "agregacao"
    if " join " in g and " join " not in p:
        return "join"
    if " where " in g and " where " not in p:
        return "filtro"
    return "resultado_divergente"


def main():
    registros = []
    for arq in sorted(BRUTO.glob("*.jsonl")):
        for linha in arq.open(encoding="utf-8"):
            try:
                registros.append(json.loads(linha))
            except Exception:
                pass
    if not registros:
        raise SystemExit("nenhum JSONL em resultados/bruto")

    for r in registros:
        ok_ouro, col_ouro, linhas_ouro, _ = executar(r["sql_ouro"])
        if not ok_ouro:
            r.update(ex=None, ex_leniente=None, em=None, executou=False,
                     erro_execucao="ouro invalido", categoria="ouro_invalido", colunas_extras=0)
            continue
        ok, col_pred, linhas, erro = executar(r.get("sql_previsto"))
        alvo = multiconjunto(linhas_ouro)
        ex = bool(ok and multiconjunto(linhas) == alvo)
        leniente = ex
        extras = 0
        if not ex and ok and len(col_pred) > len(col_ouro):
            extras = len(col_pred) - len(col_ouro)
            for comb in itertools.combinations(range(len(col_pred)), len(col_ouro)):
                proj = [[linha[i] for i in comb] for linha in linhas]
                if multiconjunto(proj) == alvo:
                    leniente = True
                    break
        em = bool(r.get("sql_previsto")) and normalizar(r["sql_previsto"]) == normalizar(r["sql_ouro"])
        r.update(ex=ex, ex_leniente=leniente, em=em, executou=ok,
                 erro_execucao=erro, colunas_extras=extras)
        r["categoria"] = classificar(erro, ex, r.get("sql_previsto"), r["sql_ouro"])
        if leniente and not ex:
            r["categoria"] = "acerto_com_colunas_extras"

    modelos = [m for m in ORDEM if any(r["modelo"] == m for r in registros)]
    modelos += [m for m in {r["modelo"] for r in registros} if m not in modelos]

    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "resumo"
    ws.append(["modelo", "perguntas", "EX", "EX%", "EX_leniente", "EX_len%", "EM", "EM%", "executou",
               "tokens_entrada", "tokens_saida", "latencia_media_s", "erros_api"])
    resumo = []
    for modelo in modelos:
        rs = [r for r in registros if r["modelo"] == modelo]
        if not rs:
            continue
        n = len(rs)
        ex = sum(1 for r in rs if r["ex"])
        exl = sum(1 for r in rs if r.get("ex_leniente"))
        em = sum(1 for r in rs if r["em"])
        tok_in = sum(r.get("tokens_entrada") or 0 for r in rs)
        tok_out = sum(r.get("tokens_saida") or 0 for r in rs)
        lat = [r["latencia_s"] for r in rs if r.get("latencia_s")]
        linha = [modelo, n, ex, round(100 * ex / n, 1), exl, round(100 * exl / n, 1),
                 em, round(100 * em / n, 1),
                 sum(1 for r in rs if r["executou"]), tok_in, tok_out,
                 round(sum(lat) / len(lat), 2) if lat else None,
                 sum(1 for r in rs if r.get("erro"))]
        ws.append(linha)
        resumo.append(linha)

    ws2 = wb.create_sheet("detalhado")
    ws2.append(["modelo", "id", "nivel", "pergunta", "sql_ouro", "sql_previsto",
                "executou", "EX", "EM", "categoria", "erro_execucao"])
    for r in registros:
        ws2.append([r["modelo"], r["id"], r.get("nivel"), r.get("pergunta"),
                    r["sql_ouro"], r.get("sql_previsto"), r["executou"], r["ex"],
                    r["em"], r.get("categoria"), r.get("erro_execucao")])

    ws3 = wb.create_sheet("erros")
    cats = sorted({r.get("categoria") for r in registros if r.get("categoria")})
    ws3.append(["modelo"] + cats)
    for modelo in modelos:
        rs = [r for r in registros if r["modelo"] == modelo]
        if not rs:
            continue
        c = Counter(r.get("categoria") for r in rs)
        ws3.append([modelo] + [c.get(k, 0) for k in cats])

    ws4 = wb.create_sheet("por_nivel")
    ws4.append(["modelo", "nivel", "perguntas", "EX", "EX%"])
    for modelo in modelos:
        for nivel in ["facil", "medio", "dificil"]:
            rs = [r for r in registros if r["modelo"] == modelo and r.get("nivel") == nivel]
            if rs:
                ex = sum(1 for r in rs if r["ex"])
                ws4.append([modelo, nivel, len(rs), ex, round(100 * ex / len(rs), 1)])

    for aba in (ws, ws2, ws3, ws4):
        for c in aba[1]:
            c.font = Font(bold=True)
        for col in aba.columns:
            largura = max((len(str(c.value)) if c.value is not None else 0) for c in col)
            aba.column_dimensions[col[0].column_letter].width = min(max(12, largura + 2), 60)
    wb.save(EXCEL)

    print(f"{'modelo':44}{'EX':>4}{'EX%':>7}{'EXl':>6}{'EXl%':>7}{'EM':>4}{'tok_ent':>9}{'tok_sai':>9}{'lat(s)':>8}")
    for modelo, n, ex, exp, exl, exlp, em, emp, exe, ti, to, lat, err in resumo:
        print(f"{modelo:44}{ex:>4}{exp:>6.1f}%{exl:>6}{exlp:>6.1f}%{em:>4}{ti:>9}{to:>9}{lat:>8}")
    print("excel:", EXCEL)


if __name__ == "__main__":
    main()
