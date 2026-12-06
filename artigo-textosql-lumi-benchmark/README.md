# artigo-textosql-lumi-benchmark

Benchmark de text-to-SQL em português brasileiro, com foco no modelo **Lumi-4B** (CEIA/UFG) comparado a modelos gerais e a modelos ajustados para text-to-SQL.

Formato-alvo: artigo SBC.

## Hipótese central

O pré-treinamento continuado em português do Lumi-4B produz vantagem em text-to-SQL sobre modelos de porte igual treinados majoritariamente em inglês, tanto em cenário zero-shot quanto após ajuste fino com o mesmo conjunto de dados em PT-BR.

## Perguntas de pesquisa

1. Qual o desempenho do Lumi-4B em text-to-SQL PT-BR comparado a modelos de porte equivalente (3B–7B)?
2. A vantagem do pré-treino em português se mantém após ajuste fino controlado com os mesmos dados e a mesma compute?
3. Quais categorias de erro concentram as falhas de cada família de modelo?

## Como rodar no Colab

Requisitos: Colab com GPU (A100 40 GB para o teto de 32B; T4 ou L4 para 3B–7B).

1. Abra `benchmark_colab_final.ipynb` no Drive, com GPU ligada.
2. Na célula de configuração, escolha `MODELO` (chave do dicionário `MODELOS`).
3. Rode todas as células em ordem.

O notebook baixa o Spider direto no `/content` (~200 MB) e cria sozinho a árvore
`dados/`, `resultados/bruto/` e `resultados/tabelas/` no Drive.

Um modelo por sessão. Parâmetros: `MODELO`, `SEED`, `N_SHOTS`, `LIMITE`, `THINKING`.

Depois de rodar os modelos, abra `analise_resultados.ipynb` (não precisa de GPU).

## Modelos

| Chave | Repositório | Papel |
|---|---|---|
| `lumi-4b` | `ceia-research/lumi-4b` | objeto do estudo |
| `lumi-4b-ft` | seu checkpoint LoRA mergeado | braço de fine-tune |
| `qwen-coder-32b` | `Qwen/Qwen2.5-Coder-32B-Instruct` | teto de referência (A100) |
| `qwen-coder-7b` | `Qwen/Qwen2.5-Coder-7B-Instruct` | teto no T4 |
| `qwen25-7b` | `Qwen/Qwen2.5-7B-Instruct` | comparação geral |
| `llama32-3b` | `meta-llama/Llama-3.2-3B-Instruct` | comparação, gated |
| `gemma2-2b` | `google/gemma-2-2b-it` | comparação geral |
| `tucano-2b` | a confirmar | comparação PT-BR |

## Detalhes do Lumi que o código já trata

- Arquitetura `nemotron_h` (híbrida Mamba-2 + atenção). O código custom do repositório importa `mamba_ssm` no topo do módulo e falha no Colab sem o pacote. O notebook carrega com `trust_remote_code=False`, usando a implementação nativa do `transformers`, que tem trilha PyTorch pura.
- O chat template tem `enable_thinking=True` por padrão. O README do modelo exige desligar nesta release. O notebook passa `enable_thinking=False` e remove blocos `<think>` da saída.
- `pad_token` não definido no tokenizer: o notebook usa `eos_token` (`<|im_end|>`).
- Licença: o card do Hugging Face não declara licença; o README do modelo traz `license: TODO`. Confirmar com o CEIA antes de publicar pesos ajustados.

## Dados

- Bancos: Spider 1.0, 166 bancos de treino/dev e 206 de teste, baixados pelo notebook.
- Perguntas PT-BR: tradução do Spider (`Marchanjo/spider-pt`), partição dev, 1.034 instâncias.
- Piloto: 20 perguntas em `dados/perguntas.csv`, 19 bancos distintos, 7 fáceis / 8 médias / 5 difíceis, todos os SQL ouro validados por execução.
- Partição de teste PT-BR disponível em `Boakpe/spider-test-portuguese` (`test_pt-br.json`).

Licença do Spider: CC BY-SA 4.0. Trabalho derivado herda a mesma licença.

## Estrutura

```
README.md              este arquivo
dados/perguntas.csv    piloto de 20 perguntas sobre o Spider dev PT-BR
dados/perguntas_piloto_sintetico.csv  piloto offline, banco próprio sintético
dados/esquemas/        DDL por banco e tables.json do Spider
dados/dbs/             SQLite (fora do git, baixado no Colab)
scripts/benchmark_colab.ipynb         execução
scripts/analise_resultados.ipynb      EX, EM, IC, taxonomia, LaTeX
resultados/bruto/      JSONL incremental por modelo e seed
resultados/tabelas/    CSV, LaTeX e figuras
artigo/                main.tex (formato SBC)
```

## Estado atual

- [x] Estrutura e notebooks.
- [x] Spider e tradução PT-BR instalados e validados.
- [x] Piloto de 20 perguntas com SQL ouro verificado.
- [ ] Primeira execução do Lumi no Colab.
- [ ] Baselines de porte igual.
- [ ] Ajuste fino controlado.
- [ ] Redação em formato SBC.

## Aviso

Nenhum modelo foi executado ainda. Os números do artigo devem vir dos scripts
desta pasta, com seed e versão registradas.
