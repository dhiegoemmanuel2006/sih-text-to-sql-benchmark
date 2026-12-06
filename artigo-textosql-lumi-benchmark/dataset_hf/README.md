---
license: cc-by-sa-4.0
language:
  - pt
pretty_name: SIH-SUS Goiás Text-to-SQL
task_categories:
  - table-question-answering
  - text-to-sql
tags:
  - text-to-sql
  - sql
  - portuguese
  - sus
  - datasus
  - saude
  - benchmark
size_categories:
  - n<1K
---

# SIH-SUS Goiás — benchmark text-to-SQL em português

Conjunto de avaliação para a tarefa de traduzir perguntas em português brasileiro para SQL, construído sobre microdados reais do Sistema de Informações Hospitalares do SUS (SIH/SUS), recorte do estado de Goiás.

## O que contém

| Arquivo | Conteúdo |
|---|---|
| `data/perguntas_sih.csv` | 20 perguntas em PT-BR com SQL ouro |
| `data/esquema_sqlite.sql` | DDL do esquema no dialeto SQLite |
| `data/esquema_postgres.sql` | DDL do esquema no dialeto PostgreSQL |
| `data/amostra_internacao.csv` | 500 linhas de amostra da tabela fato |
| `scripts/validar_perguntas.py` | executa todo o SQL ouro nos dois bancos |

## Esquema

Quatro tabelas.

- **`internacao`** (2.724.812 linhas, 116 colunas) — uma linha por AIH aprovada, recorte Goiás, competências 2020-01 a 2026-09.
- **`cid10`** (12.451 linhas) — subcategorias da CID-10 com capítulo.
- **`procedimento`** (5.068 linhas) — SIGTAP, competência 2026-11, com complexidade e valores.
- **`municipio`** (5.572 linhas) — código IBGE de 6 dígitos e UF.

Nomes de coluna são os originais do DATASUS, em maiúsculas no arquivo original e minúsculas nos bancos. Tipos seguem a declaração do DBF: `C` vira `TEXT`, `N` sem decimais vira `INTEGER`, `N` com duas casas vira `NUMERIC(16,2)`.

## Perguntas

20 perguntas: 6 fáceis, 8 médias, 6 difíceis.

- Fáceis: contagem, soma, filtro por ano, top-10 por município, média de permanência.
- Médias: junção com `cid10` e `procedimento`, percentual de UTI, mortalidade por município, residentes de outros estados.
- Difíceis: crescimento ano a ano com autojunção por período, faixa etária com `CASE`, comparação entre custo observado e valor de tabela SIGTAP, ranking com filtro de volume.

Todas foram validadas por execução nos dois bancos. Nenhuma retorna conjunto vazio. O mesmo texto de SQL funciona em SQLite e PostgreSQL, porque o recorte evita funções de data específicas de dialeto — a dimensão de tempo está em colunas de texto (`ano_cmpt`, `mes_cmpt`).

## Como usar

```python
import sqlite3, csv

con = sqlite3.connect("sih_go.db")
perguntas = list(csv.DictReader(open("perguntas_sih.csv", encoding="utf-8")))
print(perguntas[0]["pergunta_pt"], "->", con.execute(perguntas[0]["sql_ouro"]).fetchall())
```

Para montar o banco completo, baixe os microdados do SIH em `ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/` (arquivos `RDGO{AA}{MM}.dbc`), descomprima com `pyreaddbc` e carregue conforme os esquemas fornecidos.

## Limitações

1. **A AIH é documento de pagamento, não registro clínico.** Subnotificação e erro de preenchimento existem e não foram corrigidos.
2. **Ambiguidade de município.** `munic_res` é residência do paciente; `munic_mov` é o município do estabelecimento. Todas as perguntas usam residência, declarado no enunciado.
3. **Mortalidade hospitalar baixa por município.** A média fica abaixo de 9% mesmo nos municípios com mais óbitos, o que é esperado em dados de internação geral.
4. **`dias_perm` acima de 30 dias** aparece em 45.651 registros, parte legítima (UTI, longa permanência), parte erro de preenchimento.
5. **Uma coluna muda em 2025-03.** `fonte_orc` não existe nos arquivos anteriores; fica nula neles.

## Licença e citação

Microdados do DATASUS são públicos (Lei 12.527/2011). As perguntas, anotações e esquemas deste conjunto saem em CC BY-SA 4.0.

Ao usar, cite o DATASUS como origem dos dados e este conjunto como origem das perguntas.

## Estado

Anotação inicial, 20 perguntas, um anotador. Expansão prevista com segundo anotador e medida de concordância.
