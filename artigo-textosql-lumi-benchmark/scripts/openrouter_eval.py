"""Avalia modelos do OpenRouter em text-to-SQL sobre o dataset SIH.

Uso:
    export OPENROUTER_API_KEY="sk-or-..."
    python3 openrouter_eval.py --model openai/gpt-4.1-mini
    python3 openrouter_eval.py --model qwen/qwen-2.5-72b-instruct --limit 5

Lê as perguntas de dataset_hf/data/perguntas_sih.csv, monta o prompt com o DDL
do banco SQLite, coleta a resposta e grava uma linha JSON por pergunta em
resultados/bruto/openrouter_{modelo}_{timestamp}.jsonl.

Retomada: rodar de novo com o mesmo arquivo de saída pula o que já existe.
Execução do SQL fica no notebook de análise, não aqui.
"""

import argparse
import json
import os
import pathlib
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import sqlite3
import csv

API = "https://openrouter.ai/api/v1/chat/completions"
RAIZ = pathlib.Path(__file__).resolve().parent.parent
PERGUNTAS = RAIZ / "dataset_hf" / "data" / "perguntas_sih.csv"
BANCO = RAIZ / "dados" / "sih_go" / "sih_go.db"
SAIDA_DIR = RAIZ / "resultados" / "bruto"

PROMPT = json.loads((RAIZ / "prompts" / "prompt_text_to_sql.json").read_text(encoding="utf-8"))
SISTEMA = PROMPT["system"]
TEMPLATE_USER = PROMPT["user"]

BLOCO_SQL = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)


def ddl_do_banco(caminho=BANCO):
    if not pathlib.Path(caminho).exists():
        raise SystemExit(f"banco não encontrado: {caminho}")
    con = sqlite3.connect(caminho)
    try:
        linhas = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name IN ('internacao','cid10','procedimento','municipio') ORDER BY name"
        ).fetchall()
    finally:
        con.close()
    return "\n\n".join(l[0] + ";" for l in linhas if l[0])


def montar_mensagem(pergunta, ddl):
    return [
        {"role": "system", "content": SISTEMA},
        {"role": "user", "content": TEMPLATE_USER.format(ddl=ddl, pergunta=pergunta)},
    ]


def extrair_sql(texto):
    if not texto:
        return ""
    m = BLOCO_SQL.search(texto)
    bruto = (m.group(1) if m else texto).strip()
    if bruto.lower().startswith("sql:"):
        bruto = bruto[4:].strip()
    if ";" in bruto:
        bruto = bruto.split(";")[0] + ";"
    return bruto.strip()


def chamar(modelo, mensagens, temperatura, max_tokens, tentativas=4):
    chave = os.environ.get("OPENROUTER_API_KEY")
    if not chave:
        raise SystemExit("defina OPENROUTER_API_KEY no ambiente")
    corpo = {
        "model": modelo,
        "messages": mensagens,
        "temperature": temperatura,
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }
    headers = {
        "Authorization": f"Bearer {chave}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/",
        "X-Title": "sih-text-to-sql",
    }
    espera = 2.0
    for i in range(tentativas):
        try:
            r = requests.post(API, json=corpo, headers=headers, timeout=180)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(espera)
                espera *= 2
                continue
            return {"erro": f"HTTP {r.status_code}: {r.text[:300]}"}
        except requests.RequestException as e:
            if i == tentativas - 1:
                return {"erro": f"{type(e).__name__}: {e}"}
            time.sleep(espera)
            espera *= 2
    return {"erro": "tentativas esgotadas"}


def carregar_perguntas(caminho, limite):
    with open(caminho, encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    return linhas[:limite] if limite else linhas


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, help="slug do OpenRouter, ex: openai/gpt-4.1-mini")
    p.add_argument("--limit", type=int, default=None, help="processa apenas N perguntas")
    p.add_argument("--temperatura", type=float, default=0.0)
    p.add_argument("--max-tokens", type=int, default=512)
    p.add_argument("--paralelo", type=int, default=4)
    p.add_argument("--saida", default=None)
    p.add_argument("--repetir", type=int, default=1, help="quantas execuções por pergunta")
    args = p.parse_args()

    ddl = ddl_do_banco()
    perguntas = carregar_perguntas(PERGUNTAS, args.limit)
    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    nome = args.saida or f"openrouter_{args.model.replace('/', '_')}_{int(time.time())}.jsonl"
    saida = SAIDA_DIR / nome if not pathlib.Path(nome).is_absolute() else pathlib.Path(nome)

    feitos = set()
    if saida.exists():
        with saida.open(encoding="utf-8") as f:
            for linha in f:
                try:
                    d = json.loads(linha)
                    feitos.add((d["id"], d["repeticao"]))
                except Exception:
                    pass
    print(f"modelo: {args.model} | perguntas: {len(perguntas)} | já feitas: {len(feitos)}")
    print(f"saída: {saida}")

    tarefas = [(q, k) for k in range(args.repetir) for q in perguntas]
    tarefas = [t for t in tarefas if (t[0]["id"], t[1]) not in feitos]

    def executar(tarefa):
        q, k = tarefa
        t0 = time.time()
        resp = chamar(args.model, montar_mensagem(q["pergunta_pt"], ddl),
                      args.temperatura, args.max_tokens)
        lat = time.time() - t0
        if "erro" in resp:
            return {"id": q["id"], "modelo": args.model, "repeticao": k,
                    "db_id": q["db_id"], "pergunta_pt": q["pergunta_pt"],
                    "sql_ouro": q["sql_ouro"], "dificuldade": q["dificuldade"],
                    "saida_bruta": None, "sql_previsto": None,
                    "latencia_s": round(lat, 2), "erro": resp["erro"]}
        escolha = resp["choices"][0]["message"]["content"]
        uso = resp.get("usage") or {}
        return {
            "id": q["id"], "modelo": args.model, "repeticao": k,
            "db_id": q["db_id"], "pergunta_pt": q["pergunta_pt"],
            "sql_ouro": q["sql_ouro"], "dificuldade": q["dificuldade"],
            "saida_bruta": escolha, "sql_previsto": extrair_sql(escolha),
            "latencia_s": round(lat, 2),
            "tokens_prompt": uso.get("prompt_tokens"),
            "tokens_completion": uso.get("completion_tokens"),
            "provedor": resp.get("provider"),
            "erro": None,
        }

    total = len(tarefas)
    feitos_agora = 0
    with ThreadPoolExecutor(max_workers=args.paralelo) as pool, saida.open("a", encoding="utf-8") as f:
        futuros = [pool.submit(executar, t) for t in tarefas]
        for fut in as_completed(futuros):
            reg = fut.result()
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
            f.flush()
            feitos_agora += 1
            if feitos_agora % 5 == 0 or feitos_agora == total:
                print(f"{feitos_agora}/{total}")

    erros = 0
    with saida.open(encoding="utf-8") as f:
        for linha in f:
            try:
                if json.loads(linha).get("erro"):
                    erros += 1
            except Exception:
                pass
    print(f"\nfim. registros com erro no arquivo: {erros}")
    print(f"arquivo: {saida}")
    print("próximo passo: rodar analise_resultados.ipynb apontando para este JSONL")


if __name__ == "__main__":
    sys.exit(main())
