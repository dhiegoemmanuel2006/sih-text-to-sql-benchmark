"""Roda os modelos do OpenRouter nos dois bancos (SQLite e PostgreSQL) e gera Excel.

Usa prompts/prompt_v3_persona.json, com {dialeto}, {dicionario}, {ddl} e {pergunta}.

    python3 comparar_dialetos.py                     # 5 modelos, 2 dialetos, 1 rodada
    python3 comparar_dialetos.py --repeticoes 3
    python3 comparar_dialetos.py --modelos qwen/qwen3-coder-30b-a3b-instruct
"""

import argparse
import csv
import itertools
import json
import pathlib
import re
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import psycopg2
import requests

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PERGUNTAS = RAIZ / "dataset_hf" / "data" / "perguntas.csv"
BANCO_SQLITE = RAIZ / "dados" / "sih_go" / "sih_go.db"
PROMPT_PATH = RAIZ / "prompts" / "prompt_v3_persona.json"
RESULTADOS = RAIZ / "resultados"
BRUTO = RESULTADOS / "bruto_dialetos"
EXCEL = RESULTADOS / "comparativo_dialetos.xlsx"
API = "https://openrouter.ai/api/v1/chat/completions"

PG = dict(host="127.0.0.1", port=5433, dbname="sih", user="dsa", password="sih_local")

MODELOS = [
    "anthropic/claude-opus-5.5",
    "google/gemma-3-4b-it",
    "meta-llama/llama-3.1-8b-instruct",
    "meta-llama/llama-3.2-3b-instruct",
    "qwen/qwen3-coder-30b-a3b-instruct",
]

# Provedor fixo por modelo. Nome tem de casar com provider_name do OpenRouter.
# allow_fallbacks=False: se o provedor recusar, a chamada falha e fica registrada
# como erro de coleta, em vez de trocar de backend em silencio.
PROVEDOR = {
    "anthropic/claude-opus-5.5": "Amazon Bedrock",
    "qwen/qwen3-coder-30b-a3b-instruct": "Amazon Bedrock",
    "google/gemma-3-4b-it": "DeepInfra",
    "meta-llama/llama-3.1-8b-instruct": "Amazon Bedrock",
    # llama-3.2-3b nao tem endpoint Bedrock; Parasail e o unico disponivel
    "meta-llama/llama-3.2-3b-instruct": "Parasail",
}

BLOCO = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)
TABELAS = ("internacao", "cid10", "procedimento", "municipio")


def ler_chave():
    projeto = RAIZ
    for caminho in (projeto / ".env", pathlib.Path.home() / ".openrouter.key"):
        if caminho.exists():
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                if "OPENROUTER_API_KEY" in linha:
                    return linha.split("=", 1)[1].strip().strip('"').strip("'")
                if linha.strip().startswith("sk-or-"):
                    return linha.strip()
    import os
    v = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if v:
        return v
    raise SystemExit(f"sem chave: crie {RAIZ / '.env'}")


def ddl_sqlite():
    con = sqlite3.connect(BANCO_SQLITE)
    try:
        linhas = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name IN "
            "('internacao','cid10','procedimento','municipio') ORDER BY name").fetchall()
    finally:
        con.close()
    return "\n\n".join(l[0] + ";" for l in linhas if l[0])


def ddl_postgres():
    con = psycopg2.connect(**PG)
    try:
        cur = con.cursor()
        cur.execute("""
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name IN ('internacao','cid10','procedimento','municipio')
            ORDER BY table_name, ordinal_position""")
        por_tabela = {}
        for tabela, coluna, tipo in cur.fetchall():
            por_tabela.setdefault(tabela, []).append(f"  {coluna} {tipo}")
    finally:
        con.close()
    return "\n\n".join(f"CREATE TABLE {t} (\n" + ",\n".join(cols) + "\n);"
                       for t, cols in sorted(por_tabela.items()))


def dicionario_texto(caminho_prompt=None):
    pr = json.loads(pathlib.Path(caminho_prompt or PROMPT_PATH).read_text(encoding="utf-8"))
    if pr.get("metadados_arquivo"):
        d = json.loads((RAIZ / "prompts" / pr["metadados_arquivo"]).read_text(encoding="utf-8"))
        linhas = []
        for tabela, cols in d["tabelas"].items():
            for col, info in cols.items():
                desc = info.get("negocio") or info.get("descricao") or ""
                exemplos = info.get("exemplos") or []
                texto = f"- {tabela}.{col} ({info.get('tipo','text')}): {desc}"
                if exemplos:
                    texto += " Ex.: " + ", ".join(exemplos)
                linhas.append(texto)
        return "\n".join(linhas)
    d = json.loads((RAIZ / "prompts" / pr["dicionario_arquivo"]).read_text(encoding="utf-8"))
    linhas = []
    for tabela, cols in d.items():
        if not isinstance(cols, dict):
            continue
        for col, desc in cols.items():
            linhas.append(f"- {tabela}.{col}: {desc}")
    return "\n".join(linhas)


def extrair_sql(texto):
    if not texto:
        return ""
    m = BLOCO.search(texto)
    bruto = (m.group(1) if m else texto).strip()
    if bruto.lower().startswith("sql:"):
        bruto = bruto[4:].strip()
    if ";" in bruto:
        bruto = bruto.split(";")[0] + ";"
    return bruto.strip()


def chamar(chave, modelo, mensagens, temperatura, max_tokens, tentativas=4):
    corpo = {"model": modelo, "messages": mensagens, "temperature": temperatura,
             "max_tokens": max_tokens,
             "provider": {"order": [PROVEDOR[modelo]], "allow_fallbacks": False}}
    headers = {"Authorization": f"Bearer {chave}", "Content-Type": "application/json",
               "X-Title": "sih-text-to-sql"}
    espera = 2.0
    for i in range(tentativas):
        try:
            r = requests.post(API, json=corpo, headers=headers, timeout=300)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(espera); espera *= 2; continue
            return {"erro": f"HTTP {r.status_code}: {r.text[:200]}"}
        except requests.RequestException as e:
            if i == tentativas - 1:
                return {"erro": f"{type(e).__name__}: {e}"}
            time.sleep(espera); espera *= 2
    return {"erro": "tentativas esgotadas"}


def executar_sqlite(sql, limite_s=90):
    con = sqlite3.connect(BANCO_SQLITE)
    fim = time.time() + limite_s
    con.set_progress_handler(lambda: 1 if time.time() > fim else 0, 20000)
    try:
        cur = con.execute(sql)
        return True, [d[0] for d in cur.description], cur.fetchall(), None
    except Exception as e:
        return False, [], [], f"{type(e).__name__}: {e}"
    finally:
        con.close()


def executar_postgres(sql, limite_s=90):
    con = None
    try:
        con = psycopg2.connect(**PG)
        con.autocommit = True
        cur = con.cursor()
        cur.execute(f"SET statement_timeout = {limite_s * 1000}")
        cur.execute(sql)
        colunas = [d[0] for d in cur.description] if cur.description else []
        return True, colunas, cur.fetchall(), None
    except Exception as e:
        return False, [], [], f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"
    finally:
        if con:
            con.close()


def valor(v):
    try:
        if isinstance(v, float):
            return round(v, 2)
        if hasattr(v, "quantize") or type(v).__name__ == "Decimal":
            return round(float(v), 2)
    except Exception:
        pass
    return v


def multiconjunto(linhas):
    return sorted((tuple(valor(v) for v in l) for l in linhas), key=str)


def classificar(erro, ex, sql_prev, sql_ouro):
    if ex:
        return "acerto"
    if not sql_prev:
        return "sem_sql"
    e = (erro or "").lower()
    if "syntax" in e or "grammar" in e:
        return "sintaxe"
    if "no such table" in e or "does not exist" in e and "relation" in e:
        return "tabela_inexistente"
    if "no such column" in e or ("column" in e and "does not exist" in e):
        return "coluna_inexistente"
    return "resultado_divergente"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modelos", nargs="+", default=MODELOS)
    p.add_argument("--repeticoes", type=int, default=1)
    p.add_argument("--paralelo", type=int, default=4)
    p.add_argument("--prompt", default=str(PROMPT_PATH))
    p.add_argument("--tag", default=None, help="sufixo das saidas; default = versao do prompt")
    args = p.parse_args()

    prompt = json.loads(pathlib.Path(args.prompt).read_text(encoding="utf-8"))
    tag = args.tag or prompt.get("versao", "v1")
    bruto_dir = RESULTADOS / f"bruto_dialetos_{tag}"
    excel = RESULTADOS / f"comparativo_dialetos_{tag}.xlsx"
    chave = ler_chave()
    dicionario = dicionario_texto(args.prompt)
    perguntas = list(csv.DictReader(PERGUNTAS.open(encoding="utf-8")))

    esquemas = {
        "sqlite": (ddl_sqlite(), executar_sqlite, prompt["dialetos"]["sqlite"]["nome"]),
        "postgres": (ddl_postgres(), executar_postgres, prompt["dialetos"]["postgres"]["nome"]),
    }
    for d, (ddl, _, nome) in esquemas.items():
        print(f"{d}: ddl {len(ddl)} chars | dialeto {nome}")
    print(f"prompt: {args.prompt} | versao {prompt.get('versao')}")
    for m in args.modelos:
        print(f"  provedor fixo: {m} -> {PROVEDOR.get(m, 'SEM FIXACAO')}")
    print(f"dicionario: {len(dicionario)} chars | perguntas: {len(perguntas)}")
    print(f"modelos: {len(args.modelos)} | repeticoes: {args.repeticoes} | "
          f"chamadas: {len(args.modelos) * len(perguntas) * 2 * args.repeticoes}")

    bruto_dir.mkdir(parents=True, exist_ok=True)
    registros = []
    t_inicio = time.time()

    for dialeto, (ddl, executar, nome_dialeto) in esquemas.items():
        sistema = prompt["system"].format(dialeto=nome_dialeto, dicionario=dicionario)
        for modelo in args.modelos:
            print(f"\n== {modelo} | {dialeto}")
            saida = bruto_dir / f"{modelo.replace('/', '_')}__{dialeto}.jsonl"
            feitos = {}
            if saida.exists():
                for linha in saida.open(encoding="utf-8"):
                    try:
                        d = json.loads(linha); feitos[(d["id"], d["repeticao"])] = d
                    except Exception:
                        pass

            def tarefa(q, k):
                t0 = time.time()
                user = prompt["user"].format(dicionario=dicionario, ddl=ddl, pergunta=q["pergunta"])
                resp = chamar(chave, modelo,
                              [{"role": "system", "content": sistema},
                               {"role": "user", "content": user}],
                              prompt["parametros"]["temperature"],
                              prompt["parametros"]["max_tokens"])
                lat = time.time() - t0
                base = {"id": q["id"], "modelo": modelo, "dialeto": dialeto, "repeticao": k,
                        "pergunta": q["pergunta"], "sql_ouro": q["sql_ouro"],
                        "nivel": q["nivel_dificuldade"], "latencia_s": round(lat, 2)}
                if "erro" in resp:
                    base.update(saida_bruta=None, sql_previsto=None, tokens_entrada=None,
                                tokens_saida=None, erro=resp["erro"])
                    return base
                escolha = resp["choices"][0]["message"]["content"]
                uso = resp.get("usage") or {}
                base.update(saida_bruta=escolha, sql_previsto=extrair_sql(escolha),
                            tokens_entrada=uso.get("prompt_tokens"),
                            tokens_saida=uso.get("completion_tokens"),
                            provedor_respondido=resp.get("provider"),
                            erro=None)
                return base

            pendentes = [(q, k) for k in range(args.repeticoes) for q in perguntas
                         if (q["id"], k) not in feitos]
            with ThreadPoolExecutor(max_workers=args.paralelo) as pool, saida.open("a", encoding="utf-8") as f:
                for fut in as_completed([pool.submit(tarefa, q, k) for q, k in pendentes]):
                    reg = fut.result()
                    f.write(json.dumps(reg, ensure_ascii=False) + "\n"); f.flush()
                    feitos[(reg["id"], reg["repeticao"])] = reg
            for q in perguntas:
                for k in range(args.repeticoes):
                    if (q["id"], k) in feitos:
                        registros.append(feitos[(q["id"], k)])

            # avaliacao
            for r in registros:
                if r["modelo"] != modelo or r["dialeto"] != dialeto or "ex" in r:
                    continue
                ok_o, col_o, lin_o, _ = executar(r["sql_ouro"])
                if not ok_o:
                    r.update(ex=None, ex_leniente=None, em=None, executou=False,
                             erro_execucao="ouro invalido", categoria="ouro_invalido")
                    continue
                ok, col_p, lin_p, erro = executar(r["sql_previsto"] or "")
                alvo = multiconjunto(lin_o)
                ex = bool(ok and multiconjunto(lin_p) == alvo)
                leniente = ex
                if not ex and ok and len(col_p) > len(col_o):
                    for comb in itertools.combinations(range(len(col_p)), len(col_o)):
                        if multiconjunto([[linha[i] for i in comb] for linha in lin_p]) == alvo:
                            leniente = True; break
                norm = lambda s: re.sub(r"\s+", " ", (s or "").strip().rstrip(";")).lower()
                em = bool(r["sql_previsto"]) and norm(r["sql_previsto"]) == norm(r["sql_ouro"])
                r.update(ex=ex, ex_leniente=leniente, em=em, executou=ok, erro_execucao=erro)
                r["categoria"] = classificar(erro, ex, r["sql_previsto"], r["sql_ouro"])
                if leniente and not ex:
                    r["categoria"] = "acerto_com_colunas_extras"

    # excel
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "resumo"
    ws.append(["modelo", "dialeto", "repeticoes", "perguntas", "EX", "EX%", "EX_leniente",
               "EX_len%", "EM", "executou", "tokens_entrada", "tokens_saida",
               "latencia_media_s", "erros_api", "acertos_por_rodada"])
    for modelo in args.modelos:
        for dialeto in esquemas:
            rs = [r for r in registros if r["modelo"] == modelo and r["dialeto"] == dialeto]
            if not rs:
                continue
            n = len(rs)
            ex = sum(1 for r in rs if r["ex"])
            exl = sum(1 for r in rs if r.get("ex_leniente"))
            em = sum(1 for r in rs if r["em"])
            lat = [r["latencia_s"] for r in rs if r.get("latencia_s")]
            por_rodada = [sum(1 for r in rs if r["repeticao"] == k and r["ex"])
                          for k in range(args.repeticoes)]
            ws.append([modelo, dialeto, args.repeticoes, n, ex, round(100 * ex / n, 1),
                       exl, round(100 * exl / n, 1), em,
                       sum(1 for r in rs if r["executou"]),
                       sum(r.get("tokens_entrada") or 0 for r in rs),
                       sum(r.get("tokens_saida") or 0 for r in rs),
                       round(sum(lat) / len(lat), 2) if lat else None,
                       sum(1 for r in rs if r.get("erro")),
                       ",".join(str(x) for x in por_rodada)])

    ws2 = wb.create_sheet("detalhado")
    ws2.append(["modelo", "dialeto", "repeticao", "id", "nivel", "pergunta", "sql_ouro",
                "sql_previsto", "EX", "EX_leniente", "EM", "categoria", "erro_execucao"])
    for r in registros:
        ws2.append([r["modelo"], r["dialeto"], r["repeticao"], r["id"], r.get("nivel"),
                    r["pergunta"], r["sql_ouro"], r.get("sql_previsto"), r.get("ex"),
                    r.get("ex_leniente"), r.get("em"), r.get("categoria"),
                    r.get("erro_execucao")])

    ws3 = wb.create_sheet("por_dialeto_nivel")
    ws3.append(["modelo", "dialeto", "nivel", "perguntas", "EX", "EX%"])
    for modelo in args.modelos:
        for dialeto in esquemas:
            for nivel in ["facil", "medio", "dificil"]:
                rs = [r for r in registros if r["modelo"] == modelo and r["dialeto"] == dialeto
                      and r.get("nivel") == nivel]
                if rs:
                    ex = sum(1 for r in rs if r["ex"])
                    ws3.append([modelo, dialeto, nivel, len(rs), ex, round(100 * ex / len(rs), 1)])

    for aba in (ws, ws2, ws3):
        for c in aba[1]:
            c.font = Font(bold=True)
        for col in aba.columns:
            largura = max((len(str(c.value)) if c.value is not None else 0) for c in col)
            aba.column_dimensions[col[0].column_letter].width = min(max(12, largura + 2), 60)
    wb.save(excel)

    print(f"\n{'modelo':44}{'dialeto':10}{'EX':>4}{'EX%':>7}{'EXl%':>7}{'lat(s)':>8}")
    for modelo in args.modelos:
        for dialeto in esquemas:
            rs = [r for r in registros if r["modelo"] == modelo and r["dialeto"] == dialeto]
            if not rs:
                continue
            n = len(rs)
            ex = sum(1 for r in rs if r["ex"])
            exl = sum(1 for r in rs if r.get("ex_leniente"))
            lat = [r["latencia_s"] for r in rs if r.get("latencia_s")]
            print(f"{modelo:44}{dialeto:10}{ex:>4}{100*ex/n:>6.1f}%{100*exl/n:>6.1f}%"
                  f"{sum(lat)/len(lat):>8.2f}")
    print(f"\ntempo total: {(time.time()-t_inicio)/60:.1f} min")
    print("excel:", excel)


if __name__ == "__main__":
    sys.exit(main())
