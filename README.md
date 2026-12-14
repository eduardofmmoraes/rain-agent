# rain-agent

Agente que responde perguntas sobre chuva em linguagem natural. Ele traduz a pergunta em SQL, consulta um banco SQLite com dados diários de precipitação do [Open-Meteo](https://open-meteo.com/) e, quando faz sentido, gera um gráfico de barras.

```
.: quanto choveu por mês em salvador em 2025?
Agent: O mês mais chuvoso foi ...
```

## Como funciona

```mermaid
flowchart LR
    U[Pergunta no terminal] --> A[Agente LangChain<br/>Qwen via LM Studio]
    A -- update_data --> OM[Open-Meteo<br/>geocoding + histórico] --> DB[(database/db.sqlite3)]
    A -- execute_query --> DB
    DB -- linhas --> S[Estado do agente<br/>campo data]
    A -- bar_plot --> S --> G[plot/grafico.png]
    A --> R[Resposta no terminal]
```

1. `main.py` lê a pergunta e chama o agente (`create_agent`) com memória da conversa (`InMemorySaver`).
2. O LLM recebe o schema da tabela `chuva` no prompt de sistema e escolhe uma ferramenta:

| Ferramenta | O que faz |
| --- | --- |
| `update_data` | Busca as coordenadas do local, baixa a chuva diária do período e grava no banco (`INSERT OR REPLACE`). Cria o banco se ele não existir. |
| `execute_query` | Roda a SQL gerada no SQLite e guarda o resultado no estado do agente (`DataFrameState.data`). Erros de SQL voltam ao LLM, que corrige a consulta. |
| `bar_plot` | Lê os dados do estado e salva um gráfico de barras em `plot/grafico.png`. |

3. Toda chamada de ferramenta passa pelo middleware `tool_monitor`, que imprime no terminal qual ferramenta está rodando.

### Injeção de erros

`middlewares.py` corrompe de propósito as três primeiras consultas de `execute_query` (troca `select`, `precipitacao` e `chuva` por uma palavra inválida). Serve para testar se o agente se recupera de SQL quebrada. Para desligar, passe uma lista vazia ao `ErrorInjector`:

```python
error_injector = ErrorInjector([], "seaas")
```

## Requisitos

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (recomendado) ou pip
- Um modelo de linguagem:
  - **Padrão:** [LM Studio](https://lmstudio.ai/) rodando localmente com o modelo `qwen/qwen3.6-35b-a3b` carregado e o servidor ligado.
  - **Alternativa:** uma chave da API do Gemini (veja [Trocar de modelo](#trocar-de-modelo)).

## Instalação

```bash
git clone git@github.com:eduardofmmoraes/rain-agent.git
cd rain-agent
uv sync
```

Com pip:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Configuração

Crie um arquivo `.env` na raiz do projeto:

```env
LMSTUDIO_URL="http://localhost:1234/v1"

# Só se for usar o Gemini
GEMINI_API_KEY="sua-chave"
GEMINI_TEMPERATURE=1.0

# Opcional: rastreamento no LangSmith
LANGSMITH_TRACING=false
LANGSMITH_API_KEY="sua-chave"
```

| Variável | Obrigatória | Uso |
| --- | --- | --- |
| `LMSTUDIO_URL` | sim, com o modelo padrão | Endereço do servidor do LM Studio (API compatível com OpenAI). |
| `GEMINI_API_KEY` | só com Gemini | Chave da API do Google Gemini. |
| `GEMINI_TEMPERATURE` | não | Temperatura do Gemini. |
| `LANGSMITH_*` | não | Com `LANGSMITH_TRACING=true`, as perguntas, as consultas SQL e as respostas são enviadas ao LangSmith. |

O `.env` está no `.gitignore` e não deve ser commitado.

## Uso

```bash
uv run rain-agent
```

Ou, com o ambiente ativado: `rain-agent` ou `python -m rain_agent.main`.

Na primeira vez o banco está vazio, então comece pedindo os dados:

```
.: baixe os dados de chuva de salvador de 2025
.: qual foi o dia mais chuvoso?
.: faça um gráfico da chuva por mês
.: exit
```

Digite `exit` para sair. O gráfico mais recente fica em `src/rain_agent/plot/grafico.png`.

## Banco de dados

SQLite em `src/rain_agent/database/db.sqlite3`, com uma tabela:

| Coluna | Tipo | Conteúdo |
| --- | --- | --- |
| `id` | INTEGER | Chave primária |
| `local` | TEXT | Nome do local em minúsculas, como devolvido pela geocodificação |
| `data` | TEXT | Dia no formato `AAAA-MM-DD` |
| `precipitacao_mm` | REAL | Chuva total do dia em mm (`NULL` sem medição) |

O par `(local, data)` é único: baixar o mesmo período de novo atualiza as linhas em vez de duplicá-las.

## Trocar de modelo

Em `src/rain_agent/main.py`, troque:

```python
sql_llm = get_model("qwen")
```

por `get_model("gemini")`. Os modelos disponíveis ficam em `model_factory.py`.

## Estrutura

```
src/rain_agent/
├── main.py            # loop do terminal e criação do agente
├── model_factory.py   # Qwen (LM Studio) ou Gemini
├── tools.py           # update_data, execute_query, bar_plot
├── states.py          # DataFrameState: estado do agente com os dados da consulta
├── middlewares.py     # tool_monitor: log e injeção de erros
├── utils.py           # ErrorInjector
├── database/
│   ├── data_load.py   # Open-Meteo → SQLite
│   └── db.sqlite3     # gerado, fora do git
└── plot/
    └── grafico.png    # gerado, fora do git
```

## Limitações

- A memória da conversa fica só na RAM: some ao sair do programa.
- Cada gráfico sobrescreve o anterior.
- O agente só conhece a tabela `chuva` e só faz gráficos de barras.

## Projetos futuros

### Novos tipos de gráfico

Duas ferramentas novas, ao lado do `bar_plot`:

| Ferramenta | Gráfico | Exemplo de pergunta |
| --- | --- | --- |
| `pie_plot` | Pizza | "qual a participação de cada estação do ano na chuva de 2025?" |
| `scatter_plot` | Dispersão | "a chuva de salvador acompanha a de recife dia a dia?" |

As duas vão seguir o padrão do `bar_plot`: ler os dados que o `execute_query` guardou no estado do agente e salvar a imagem em `plot/`.

### Escolha automática do gráfico

Hoje o agente decide se gera um gráfico olhando só para a pergunta. A ideia é que ele passe a escolher o tipo de gráfico olhando também para os dados que voltaram do banco:

| Formato do resultado | Gráfico |
| --- | --- |
| Uma coluna de data ou categoria e uma ou mais colunas numéricas | Barras |
| Poucas categorias (até ~6) cujos valores são partes de um total | Pizza |
| Duas colunas numéricas, comparando uma com a outra | Dispersão |

## Licença

[MIT](LICENSE)
