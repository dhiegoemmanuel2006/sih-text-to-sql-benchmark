"""Roda modelos do OpenRouter no dataset SIH, avalia EX/EM e gera Excel.

Chave: lida de ~/.openrouter.key (uma linha) ou da variável OPENROUTER_API_KEY.

    python3 comparar_modelos.py            # todos os modelos da lista
    python3 comparar_modelos.py --modelos anthropic/claude-opus-5.5
"""

import argparse
import csv
import json
import pathlib
import re
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PERGUNTAS = RAIZ / "dataset_hf" / "data" / "perguntas.csv"
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
RESULTADOS = RAIZ / "resultados"
BRUTO = RESULTADOS / "bruto"
EXCEL = RESULTADOS / "comparativo_openrouter.xlsx"
API = "https://openrouter.ai/api/v1/chat/completions"

MODELOS = [
    "anthropic/claude-opus-5.5",
    "google/gemma-3-4b-it",
    "meta-llama/llama-3.1-8b-instruct",
    "meta-llama/llama-3.2-3b-instruct",
    "qwen/qwen3-coder-30b-a3b-instruct",
]

PROMPT_PATH = RAIZ / "prompts" / "prompt_text_to_sql.json"


def carregar_prompt(caminho):
    pr = json.loads(pathlib.Path(caminho).read_text(encoding="utf-8"))
    dic = ""
    if "{dicionario}" in pr["user"]:
        arq_dic = RAIZ / "prompts" / pr.get("dicionario_arquivo", "dicionario_colunas_sih.json")
        d = json.loads(arq_dic.read_text(encoding="utf-8"))
        linhas = []
        for tabela, cols in d.items():
            if not isinstance(cols, dict):
                continue
            for col, desc in cols.items():
                linhas.append(f"- {tabela}.{col}: {desc}")
        dic = "\n".join(linhas)
    return pr, dic


PROMPT, DICIONARIO = carregar_prompt(PROMPT_PATH)
SISTEMA = PROMPT["system"]
TEMPLATE_USER = PROMPT["user"]  # renderizado por montar_user()
TEMPERATURA = PROMPT["parametros"]["temperature"]
MAX_TOKENS = PROMPT["parametros"]["max_tokens"]

BLOCO = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)


def ler_env(caminho):
    if not caminho.exists():
        return None
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        if k.strip() == "OPENROUTER_API_KEY":
            return v.strip().strip('"').strip("'")
    return None


def ler_chave():
    v = ler_env(RAIZ / ".env")
    if v:
        return v
    caminho = pathlib.Path.home() / ".openrouter.key"
    if caminho.exists():
        t = caminho.read_text(encoding="utf-8").strip().splitlines()
        if t and t[0].strip():
            return t[0].strip()
    import os
    v = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if v:
        return v
    raise SystemExit(f"sem chave: crie {RAIZ}/.env ou {caminho} com OPENROUTER_API_KEY=...")


def ddl():
    con = sqlite3.connect(BANCO)
    try:
        linhas = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name IN ('internacao','cid10','procedimento','municipio') ORDER BY name"
        ).fetchall()
    finally:
        con.close()
    return "\n\n".join(l[0] + ";" for l in linhas if l[0])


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


def chamar(chave, modelo, mensagens, tentativas=4):
    corpo = {"model": modelo, "messages": mensagens, "temperature": TEMPERATURA, "max_tokens": MAX_TOKENS}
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


def executar(con, sql):
    try:
        cur = con.execute(sql)
        linhas = cur.fetchall()
        return True, linhas, None
    except Exception as e:
        return False, [], f"{type(e).__name__}: {e}"


def multiconjunto(linhas):
    saida = []
    for l in linhas:
        saida.append(tuple(round(v, 4) if isinstance(v, float) else v for v in l))
    return sorted(saida, key=str)


def normalizar(sql):
    if not sql:
        return ""
    s = re.sub(r"\s+", " ", sql.strip().rstrip(";")).lower()
    return s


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
    if not erro:
        g, p = normalizar(sql_ouro), normalizar(sql_prev)
        if "group by" in g and "group by" not in p:
            return "agregacao"
        if " join " in g and " join " not in p:
            return "join"
        if " where " in g and " where " not in p:
            return "filtro"
        return "resultado_divergente"
    return "outro"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modelos", nargs="+", default=MODELOS)
    p.add_argument("--paralelo", type=int, default=4)
    p.add_argument("--prompt", default=str(PROMPT_PATH), help="arquivo json do prompt")
    args = p.parse_args()

    global PROMPT, DICIONARIO, SISTEMA, TEMPLATE_USER
    PROMPT, DICIONARIO = carregar_prompt(args.prompt)
    SISTEMA = PROMPT["system"]
    TEMPLATE_USER = PROMPT["user"]
    print(f"prompt: {args.prompt} | versao {PROMPT.get('versao')} | dicionario: {len(DICIONARIO)} chars")
    chave = ler_chave()
    ddl_txt = ddl()
    perguntas = list(csv.DictReader(PERGUNTAS.open(encoding="utf-8")))
    BRUTO.mkdir(parents=True, exist_ok=True)
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    print(f"perguntas: {len(perguntas)} | modelos: {len(args.modelos)}")

    registros = []
    for modelo in args.modelos:
        print(f"\n== {modelo}")
        saida = BRUTO / f"openrouter_{modelo.replace('/', '_')}.jsonl"
        feitos = {}
        if saida.exists():
            for linha in saida.open(encoding="utf-8"):
                try:
                    d = json.loads(linha); feitos[d["id"]] = d
                except Exception:
                    pass

        pendentes = [q for q in perguntas if q["id"] not in feitos]

        def tarefa(q):
            t0 = time.time()
            resp = chamar(chave, modelo, [
                {"role": "system", "content": SISTEMA},
                {"role": "user", "content": TEMPLATE_USER.format(ddl=ddl_txt, pergunta=q["pergunta"], dicionario=DICIONARIO)},
            ])
            lat = time.time() - t0
            if "erro" in resp:
                return {"id": q["id"], "modelo": modelo, "pergunta": q["pergunta"],
                        "sql_ouro": q["sql_ouro"], "nivel": q["nivel_dificuldade"],
                        "saida_bruta": None, "sql_previsto": None, "latencia_s": round(lat, 2),
                        "tokens_entrada": None, "tokens_saida": None, "erro": resp["erro"]}
            escolha = resp["choices"][0]["message"]["content"]
            uso = resp.get("usage") or {}
            return {"id": q["id"], "modelo": modelo, "pergunta": q["pergunta"],
                    "sql_ouro": q["sql_ouro"], "nivel": q["nivel_dificuldade"],
                    "saida_bruta": escolha, "sql_previsto": extrair_sql(escolha),
                    "latencia_s": round(lat, 2),
                    "tokens_entrada": uso.get("prompt_tokens"),
                    "tokens_saida": uso.get("completion_tokens"),
                    "erro": None}

        with ThreadPoolExecutor(max_workers=args.paralelo) as pool, saida.open("a", encoding="utf-8") as f:
            for fut in as_completed([pool.submit(tarefa, q) for q in pendentes]):
                reg = fut.result()
                f.write(json.dumps(reg, ensure_ascii=False) + "\n"); f.flush()
                feitos[reg["id"]] = reg
        for q in perguntas:
            if q["id"] in feitos:
                registros.append(feitos[q["id"]])

    # avaliacao
    con = sqlite3.connect(BANCO)
    for r in registros:
        ok_ouro, linhas_ouro, erro_ouro = executar(con, r["sql_ouro"])
        if not ok_ouro:
            r.update({"ex": None, "em": None, "executou": False, "erro_execucao": "ouro invalido"})
            continue
        ok, linhas, erro = executar(con, r["sql_previsto"] or "")
        ex = bool(ok and multiconjunto(linhas) == multiconjunto(linhas_ouro))
        em = bool(r["sql_previsto"]) and normalizar(r["sql_previsto"]) == normalizar(r["sql_ouro"])
        r.update({"ex": ex, "em": em, "executou": ok, "erro_execucao": erro})
        r["categoria"] = classificar(erro, ex, r["sql_previsto"], r["sql_ouro"])
    con.close()

    # excel
    import openpyxl
    from openpyxl.styles import Font, Alignment
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "resumo"
    ws.append(["modelo", "perguntas", "EX", "EX%", "EM", "EM%",
               "tabela_ok", "tokens_entrada", "tokens_saida", "latencia_media_s", "erros_api"])
    for modelo in args.modelos:
        rs = [r for r in registros if r["modelo"] == modelo]
        if not rs:
            continue
        n = len(rs)
        ex = sum(1 for r in rs if r["ex"])
        em = sum(1 for r in rs if r["em"])
        tab = sum(1 for r in rs if r["executou"])
        tok_in = sum(r.get("tokens_entrada") or 0 for r in rs)
        tok_out = sum(r.get("tokens_saida") or 0 for r in rs)
        lat = [r["latencia_s"] for r in rs if r.get("latencia_s")]
        err = sum(1 for r in rs if r.get("erro"))
        ws.append([modelo, n, ex, round(100 * ex / n, 1), em, round(100 * em / n, 1),
                   tab, tok_in, tok_out, round(sum(lat) / len(lat), 2) if lat else None, err])

    ws2 = wb.create_sheet("detalhado")
    ws2.append(["modelo", "id", "nivel", "pergunta", "sql_ouro", "sql_previsto",
                "executou", "EX", "EM", "categoria", "erro_execucao"])
    for r in registros:
        ws2.append([r["modelo"], r["id"], r["nivel"], r["pergunta"], r["sql_ouro"],
                    r["sql_previsto"], r["executou"], r["ex"], r["em"],
                    r.get("categoria"), r.get("erro_execucao")])

    ws3 = wb.create_sheet("erros")
    cats = sorted({r.get("categoria") for r in registros if r.get("categoria")})
    ws3.append(["modelo"] + cats)
    for modelo in args.modelos:
        rs = [r for r in registros if r["modelo"] == modelo]
        if not rs:
            continue
        c = Counter(r.get("categoria") for r in rs)
        ws3.append([modelo] + [c.get(k, 0) for k in cats])

    ws4 = wb.create_sheet("por_nivel")
    ws4.append(["modelo", "nivel", "perguntas", "EX", "EX%"])
    for modelo in args.modelos:
        for nivel in ["facil", "medio", "dificil"]:
            rs = [r for r in registros if r["modelo"] == modelo and r["nivel"] == nivel]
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

    # resumo no terminal
    print("\n" + "=" * 78)
    print(f"{'modelo':42} {'EX':>4} {'EX%':>6} {'EM':>4} {'erros':>6}")
    for modelo in args.modelos:
        rs = [r for r in registros if r["modelo"] == modelo]
        n = len(rs) or 1
        ex = sum(1 for r in rs if r["ex"])
        em = sum(1 for r in rs if r["em"])
        print(f"{modelo:42} {ex:>4} {100*ex/n:>5.1f}% {em:>4} {sum(1 for r in rs if r.get('erro')):>6}")
    print("excel:", EXCEL)


if __name__ == "__main__":
    sys.exit(main())
