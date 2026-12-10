# SIH-SUS Text-to-SQL — benchmark em português brasileiro

Benchmark de tradução de perguntas em português para SQL sobre microdados reais do Sistema de Informações Hospitalares do SUS (SIH/SUS), recorte do estado de Goiás, 2020 a 2026.

A **avaliação principal** deste projeto é o modelo brasileiro de pesos abertos **[`ceia-research/lumi-4b`](https://huggingface.co/ceia-research/lumi-4b)** (**Lumi-4B**, CEIA/UFG), comparado em dois motores de banco (**SQLite** e **PostgreSQL**) contra baselines abertos de porte equivalente/maior e modelos de fronteira.

## Estado atual

| Item | Situação |
|---|---|
| **Lumi-4B (modelo principal)** | **executado na rodada v5 (NVIDIA L4, `bf16` puro), 35,0% EX exato em SQLite e PostgreSQL** |
| Banco SQLite | pronto, 2.724.812 internações |
| Banco PostgreSQL | pronto, container Docker, mesma carga |
| Perguntas | 20 em PT-BR, gabarito revisado e validado nos dois motores |
| Metadados | 131 colunas com descrição oficial, descrição de negócio e 3 valores reais |
| Rodadas v1/v3 | completas nos dois motores, gabarito antigo |
| Rodada v5 | completa nos dois motores (6 modelos, incluindo **Lumi-4B**), gabarito com desempate por código |
| Dataset Hugging Face | em `dataset_hf/`, ainda não publicado |

## Os dados

Fonte: `ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/`, arquivos `RDGO{AA}{MM}.dbc`.

- 81 arquivos mensais, competências 2020-01 a 2026-09 (2026 parcial).
- 2.724.812 registros de AIH aprovada, 116 colunas.
- 193 MB comprimidos, 1,2 GB em CSV consolidado.

Quatro tabelas:

| Tabela | Linhas | Papel |
|---|---|---|
| `internacao` | 2.724.812 | fato: uma linha por AIH |
| `cid10` | 12.451 | dimensão: subcategorias CID-10 com capítulo |
| `procedimento` | 5.068 | dimensão: SIGTAP, competência 2026-11, com complexidade e valores |
| `municipio` | 5.572 | dimensão: código IBGE de 6 dígitos e UF |

Tipos seguem a declaração do DBF do DATASUS: `C` vira `TEXT`, `N` sem decimais vira `INTEGER`, `N` com duas casas vira `NUMERIC(16,2)`. Datas ficam `TEXT` porque o DATASUS as declara `C(8)`.

Duas armadilhas do esquema, documentadas nos metadados:

- `uf_zi` **não é UF**. É o código do município gestor.
- `munic_res` é residência do paciente; `munic_mov` é o município do estabelecimento.
- `marca_uti = '00'` significa ausência de UTI.
- `idade` depende de `cod_idade`; `'4'` significa anos e cobre 96% dos registros.

## As perguntas

20 perguntas em `dataset_hf/data/perguntas.csv`: 6 fáceis, 8 médias, 6 difíceis. Todas executam em SQLite e PostgreSQL e nenhuma retorna conjunto vazio.

O gabarito passou por revisão que corrigiu cinco defeitos:

1. Agrupamento de município por nome fundia cidades homônimas de estados diferentes (existem 240 nomes repetidos). Agora é `GROUP BY cod_ibge, nome`.
2. `sih20` devolvia 5 linhas para uma pergunta que pede "qual capítulo". Agora devolve 1.
3. `sih18` comparava idades em dias, meses e anos como se todas fossem anos. Agora filtra `cod_idade = '4'`.
4. Ordenação dos top-N era instável. Ganhou desempate determinístico.
5. `sih05` não declarava a unidade de tempo. Agora diz "em dias".
6. `sih03`, `sih09`, `sih12`, `sih15` e `sih19` passaram a desempatar por código (`cod_ibge` ou `codigo`), não por nome. Nome pode repetir entre municípios e procedimentos.
7. `sih19` mudou de pergunta. A versão anterior comparava `val_tot` da AIH com `vl_sh + vl_sp` do SIGTAP, o que é inválido: o primeiro é o total da internação, com UTI e OPME; o segundo é valor unitário de tabela. A pergunta atual é sobre permanência por procedimento de alta complexidade. **A pergunta 19 do gabarito anterior não é comparável com esta.**

## Os prompts

Seis arquivos em `prompts/`, cada um documentando uma hipótese:

| Arquivo | Versão | Conteúdo | Uso |
|---|---|---|---|
| `prompt_text_to_sql.json` | v1 | system + schema | rodada que gerou `comparativo_openrouter.xlsx` |
| `prompt_v2_com_dicionario.json` | v2 | + dicionário oficial DATASUS | não executado |
| `prompt_v3_persona.json` | v3 | persona, objetivo, dicionário, schema, input | rodada de dois dialetos |
| `prompt_v4_metadados.json` | v4 | + descrição de negócio e exemplos de valores | rodada atual |
| `dicionario_colunas_sih.json` | — | 131 colunas, texto oficial | base do v2 e v3 |
| `metadados_colunas_sih.json` | — | 131 colunas, negócio + 3 exemplos reais | base do v4 |

O v4 é o formato pedido para a pesquisa:

```
## Persona
Você é um Especialista em Análise de Dados {SQLite | PostgreSQL}.

## Objetivo
... responda unicamente com o SQL que responde à pergunta ...

## Dicionário da base
- internacao.uf_zi (text): Codigo IBGE de 6 digitos do municipio gestor da AIH
  (nao e a sigla da UF). Municipios de Goias comecam com 52. Ex.: 520000, 520870, 520140

## Schema
{DDL gerado do banco real de cada motor}

## Input
Pergunta do usuário: {pergunta}
```

O dicionário do v4 tem 11.625 caracteres contra 7.029 do v3. O schema é extraído do banco do dialeto em uso: `sqlite_master` no SQLite, `information_schema` no PostgreSQL.

## Resultados — rodada v5 (foco no CEIA Lumi-4B)

Gabarito final, com desempate determinístico por código. Uma execução determinística (temperatura 0 / `do_sample=False`). A coluna **Exato** exige que a consulta rode, devolva o mesmo número de colunas, as mesmas linhas e a mesma ordem quando o gabarito tem `ORDER BY`. O **`ceia-research/lumi-4b`** (em **negrito** abaixo) é o objeto principal da avaliação, executado em precisão nativa `bfloat16` (GPU NVIDIA L4, sem quantização) com o mesmo prompt `v4` dos demais modelos.

| Modelo | Dialeto | Rodou | Colunas | Valores | Ordem | Exato | % | Latência | Custo |
|---|---|---|---|---|---|---|---|---|---|
| `qwen/qwen3-coder-30b-a3b-instruct` | SQLite | 19 | 14 | 11 | 11 | 11 | 55,0% | 1,66 s | US$ 0,008 |
| `qwen/qwen3-coder-30b-a3b-instruct` | PostgreSQL | 18 | 13 | 10 | 10 | 10 | 50,0% | 1,57 s | US$ 0,008 |
| `anthropic/claude-opus-5.5` | SQLite | 20 | 12 | 8 | 10 | 8 | 40,0% | 4,00 s | US$ 0,723 |
| `anthropic/claude-opus-5.5` | PostgreSQL | 19 | 10 | 8 | 9 | 8 | 40,0% | 3,95 s | US$ 0,670 |
| **`ceia-research/lumi-4b` (L4 `bf16`)** | **SQLite** | **19** | **11** | **7** | **9** | **7** | **35,0%** | **4,85 s** | **US$ 0,00** |
| **`ceia-research/lumi-4b` (L4 `bf16`)** | **PostgreSQL** | **19** | **12** | **7** | **9** | **7** | **35,0%** | **4,48 s** | **US$ 0,00** |
| `meta-llama/llama-3.1-8b-instruct` | PostgreSQL | 17 | 7 | 5 | 5 | 5 | 25,0% | 1,02 s | US$ 0,005 |
| `meta-llama/llama-3.1-8b-instruct` | SQLite | 20 | 4 | 4 | 4 | 4 | 20,0% | 0,75 s | US$ 0,005 |
| `google/gemma-3-4b-it` | PostgreSQL | 15 | 8 | 4 | 5 | 4 | 20,0% | 1,68 s | US$ 0,006 |
| `meta-llama/llama-3.2-3b-instruct` | PostgreSQL | 13 | 6 | 3 | 6 | 3 | 15,0% | 7,58 s | US$ 0,005 |
| `meta-llama/llama-3.2-3b-instruct` | SQLite | 18 | 6 | 2 | 5 | 2 | 10,0% | 4,47 s | US$ 0,005 |
| `google/gemma-3-4b-it` | SQLite | 16 | 8 | 1 | 2 | 1 | 5,0% | 2,38 s | US$ 0,006 |

Total da rodada `v5`: **240 execuções** (40 do **Lumi-4B** em Colab L4 `bf16` + 200 via OpenRouter, custo OpenRouter de **US$ 1,44**, com o Opus respondendo por 97% do valor).

### Comparação com a rodada v4

O único código alterado entre v4 e v5 foi o desempate: `ORDER BY ... , m.cod_ibge` em vez de `m.nome`, e `p.codigo` em vez de `p.nome`. Efeito medido:

| Modelo | Dialeto | v4 exato | v5 exato |
|---|---|---|---|
| Opus 5.5 | PostgreSQL | 7 | **8** |
| Gemma 3 4B | PostgreSQL | 3 | **4** |
| Gemma 3 4B | SQLite | 0 | **1** |
| Demais | ambos | igual | igual |

Três casos mudaram com a mesma pergunta e a mesma temperatura 0. Isso é **não determinismo do provedor**, não efeito do desempate: o OpenRouter roteia entre backends diferentes. Consequência para o artigo: uma execução não basta, e a variação de um a dois casos (5 a 10 pontos percentuais) precisa ser reportada.

### O que os números dizem

- **CEIA Lumi-4B (modelo principal) lidera com folga entre modelos pequenos e médios:** alcançou **35,0% EX exato nos dois dialetos** (7/20 em SQLite e 7/20 em PostgreSQL) e **95% de execução válida (19/20)** — superando o **Llama 3.1 8B** (2× maior: 20%/25%), o **Gemma 3 4B** (5%/20%) e o **Llama 3.2 3B** (10%/15%), ficando a apenas **1 questão (5 p.p.) do Claude Opus 5.5** (40%).
- **Comportamento do Lumi-4B por dificuldade e tipo de erro:** acerta fáceis (`sih01`, `sih02`, `sih03` no SQLite, `sih04`), médias (`sih08`, `sih09`, `sih11`) e uma difícil no PostgreSQL (`sih16`). Quase todas as falhas não são de sintaxe (19/20 executam), mas sim de **projeção com número diferente de colunas** (`sih06`, `sih07`, `sih10`, `sih14`, `sih17`, `sih20`).
- **Qwen3 Coder 30B é o teto aberto da rodada:** 55% e 50% contra 40% do Opus, custando cerca de 1/90 com 3B de parâmetros ativos (MoE).
- **Opus erra por pouco:** em `sih04` devolveu 15.506 onde o correto é 15.304; em `sih13`, 3.151 contra 3.155. Coluna extra também é o erro mais frequente (11 de 20 casos).
- **Gemma 3 4B no SQLite executou 16 e acertou 1:** roda sem erro e devolve número errado, o pior modo de falha para uso real.
- **Portabilidade entre dialetos:** o **Lumi-4B** manteve desempenho simétrico entre SQLite e PostgreSQL (35% em ambos), enquanto outros modelos pequenos oscilaram bastante (ex.: Gemma 3 4B caiu de 20% para 5% no SQLite).

### Auditoria

`scripts/07_auditar_resultados.py --tag v5` reexecuta tudo contra o banco e grava `resultados/auditoria_v5.xlsx`, com aba `casos` contendo, para cada divergência, as linhas que faltaram e as que sobraram. Não consome API.

## Estrutura do repositório

```
README.md                          este arquivo
Vista do *.pdf                     dois artigos de referência da área

artigo-textosql-lumi-benchmark/
  README.md                        README antigo, era da fase Spider
  prompts/                         6 JSONs de prompt, dicionário e metadados
  dataset_hf/                      pacote pronto para publicar no Hugging Face
  dados/
    perguntas.csv                  gabarito revisado (id, pergunta, nivel, sql_ouro)
    perguntas_sih.csv              versão completa, com dialeto e anotador
    esquemas/                      DDL, tables.json
    ref/                           dicionário DATASUS, CID-10, SIGTAP, municípios
    sih_go/docker/                 docker-compose e scripts de carga do Postgres
  resultados/
    comparativo_openrouter.xlsx    rodada v1 (Spider/SIH, prompt v1)
    comparativo_dialetos.xlsx      rodada v3 (dois dialetos, prompt v3)
    comparativo_dialetos_v4.xlsx   rodada v4
    comparativo_dialetos_v5.xlsx   rodada v5 (gabarito final)
    auditoria_v4.xlsx / auditoria_v5.xlsx  verificacao exata por caso
    bruto/, bruto_dialetos*/       respostas JSONL por modelo e dialeto
  scripts/
    00_converter_dbc.py            .dbc para CSV consolidado
    01_construir_refs.py           CID-10, SIGTAP e municípios em CSV
    02_construir_sqlite.py         monta o SQLite com tipos do DATASUS
    03_gerar_postgres.py           schema e carga do Postgres
    05_revisar_perguntas.py        revalida o gabarito nos dois motores
    06_gerar_metadados.py          metadados com exemplos reais
    07_auditar_resultados.py       auditoria exata nos dois motores (gera auditoria_v5.xlsx)
    benchmark_lumi_sih_colab.ipynb notebook Colab autocontido para avaliar o Lumi-4B (L4/A100/T4)
    comparar_dialetos.py           roda modelos nos dois bancos e gera Excel
    comparar_modelos.py            versão anterior, um banco só
    avaliar_resultados.py          reavalia JSONL sem chamar API
    openrouter_eval.py             cliente simples do OpenRouter
```

Arquivos grandes ficam fora do git: `sih_go.db` (1,7 GB), CSV consolidado (1,2 GB), `.dbc` (193 MB), ZIPs das referências. Tudo reproduzível pelos scripts.

## Como reproduzir

### 1. Ambiente

```bash
python3 -m venv .venv
.venv/bin/pip install requests psycopg2-binary openpyxl pyreaddbc dbfread
```

### 2. Baixar e converter os microdados

```bash
cd artigo-textosql-lumi-benchmark
# baixa os .dbc do FTP do DATASUS para dados/sih_go/dbc/
python3 scripts/00_converter_dbc.py
```

### 3. Referências

```bash
python3 scripts/01_construir_refs.py
```

### 4. SQLite

```bash
python3 scripts/02_construir_sqlite.py
# gera dados/sih_go/sih_go.db (1,6 GB)
```

### 5. PostgreSQL

```bash
python3 scripts/03_gerar_postgres.py
docker compose -f dados/sih_go/docker/docker-compose.yml up -d
# host 127.0.0.1, porta 5433, banco sih, usuario dsa, senha sih_local
```

A carga leva alguns minutos; acompanhe com `docker logs -f sih_postgres`.

### 6. Validar o gabarito

```bash
python3 scripts/05_revisar_perguntas.py
```

### 7. Rodar os modelos

```bash
echo 'OPENROUTER_API_KEY=sk-or-...' > .env
.venv/bin/python scripts/comparar_dialetos.py \
  --prompt prompts/prompt_v4_metadados.json
```

Saída em `resultados/bruto_dialetos_v4/` e `resultados/comparativo_dialetos_v4.xlsx`. Rerodar retoma de onde parou.

### 8. Reavaliar sem gastar API

```bash
.venv/bin/python scripts/avaliar_resultados.py
```

## Metodologia

- Temperatura 0, `max_tokens` 1024, uma execução por par modelo/dialeto.
- Prompt idêntico para todos os modelos; apenas o nome do dialeto e o schema mudam.
- EX calculado por execução real da consulta contra o banco, comparando multiconjunto de linhas.
- Valores numéricos arredondados a dois centavos antes da comparação, porque o gabarito usa `round(..., 2)`.
- Consultas limitadas a 90 segundos por execução, para não travar em produto cartesiano.

## Limitações

1. **A AIH é documento de pagamento, não registro clínico.** Subnotificação e erro de preenchimento existem e não foram corrigidos.
2. **`dias_perm` acima de 30 dias** aparece em 45.651 registros; parte é UTI e longa permanência legítima, parte é erro.
3. **Uma coluna muda em 2025-03.** `fonte_orc` não existe antes; fica nula.
4. **n = 20.** Um acerto vale 5 pontos percentuais. Não há intervalo de confiança calculado.
5. **Uma execução por configuração.** Sem repetição, não há medida de variabilidade.
6. **Anotação de um autor só.** Nenhuma concordância entre anotadores foi medida.
7. **Gabarito antigo convive com novo.** As rodadas v1 e v3 usaram perguntas que depois foram corrigidas. Não compare rodadas como se fossem a mesma prova.
8. **Descrições de negócio dos metadados são redação própria** sobre a documentação oficial, não texto literal do DATASUS.
9. **Licença do Lumi indefinida.** O card do modelo traz `license: TODO`.

## Licença e citação

Microdados do DATASUS são públicos, conforme a Lei 12.527/2011. As perguntas, anotações, esquemas e metadados deste repositório saem em CC BY-SA 4.0, herdando o espírito do Spider, que serviu de referência metodológica.

Ao usar, cite:

- DATASUS, como origem dos microdados do SIH/SUS.
- Este repositório, como origem das perguntas e do gabarito.

Os dois PDFs na raiz são artigos de terceiros, mantidos apenas como referência de leitura.
