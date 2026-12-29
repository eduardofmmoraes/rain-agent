# rain-agent

API com um agente que responde perguntas sobre chuva em linguagem natural. Ele traduz a pergunta em SQL, consulta um banco PostgreSQL com dados diários de precipitação do [Open-Meteo](https://open-meteo.com/) e, quando faz sentido, gera um gráfico de barras ou de pizza.

```http
POST /query/agent
{"query": "qual foi o mês mais chuvoso em salvador em 2025?"}
```

```json
{"text": "O mês mais chuvoso em Salvador em 2025 foi maio, com 312,2 mm.", "plot": null}
```

## Como funciona

```mermaid
flowchart LR
    C[Cliente HTTP] -- pergunta --> F[API FastAPI<br/>POST /query/agent]
    F --> A[Agente LangChain<br/>Qwen ou Gemini]
    A -- update_data --> OM[Open-Meteo<br/>geocoding + histórico] --> DB[(PostgreSQL<br/>tabela chuva)]
    A -- execute_query --> DB
    DB -- linhas --> S[Estado do agente<br/>campos data e plot]
    S -- data --> P[bar_plot / pie_plot]
    A --> P
    P -- PNG --> S
    A -- texto --> F
    S -- plot --> F
    F -- text + plot em base64 --> C
```

1. Ao iniciar, `main.py` escolhe o primeiro modelo disponível (Qwen e, se ele falhar, Gemini) e cria o agente uma única vez.
2. A cada pedido, a API repassa a pergunta ao agente, que mantém a memória da conversa (`InMemorySaver`).
3. O LLM recebe o schema da tabela `chuva` no prompt de sistema e escolhe uma ferramenta:

| Ferramenta | O que faz |
| --- | --- |
| `execute_query` | Roda a SQL gerada no PostgreSQL, em modo somente leitura, e guarda o resultado no estado do agente (`DataFrameState.data`). Erros de SQL voltam ao LLM, que corrige a consulta. |
| `bar_plot` | Lê os dados do estado e gera um gráfico de barras em PNG (`DataFrameState.plot`). |
| `pie_plot` | Lê os dados do estado e gera um gráfico de pizza em PNG (`DataFrameState.plot`). |
| `update_data` | Busca as coordenadas do local, baixa a chuva diária do período no Open-Meteo e grava no banco. |

4. Toda chamada de ferramenta passa pelo middleware `tool_monitor`, que imprime no terminal qual ferramenta está rodando.
5. A API devolve o texto da resposta e o gráfico, se houver. A imagem fica em memória; nada é salvo em disco.

Dois cuidados no `execute_query`:

- **Somente leitura:** a consulta roda em uma transação `read only`, e o PostgreSQL recusa qualquer comando que altere o banco, mesmo que o LLM o gere.
- **Amostra para o LLM:** com mais de 20 linhas, o modelo recebe só as 20 primeiras. O resultado completo fica no estado, de onde os gráficos leem.

## Requisitos

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (recomendado) ou pip
- Um banco PostgreSQL, local ou hospedado, como o [Supabase](https://supabase.com/)
- Pelo menos um modelo de linguagem:
  - **Padrão:** [LM Studio](https://lmstudio.ai/) rodando localmente com o modelo `qwen/qwen3.6-35b-a3b` carregado e o servidor ligado.
  - **Reserva:** uma chave da API do Gemini, usada quando o Qwen não responde ao iniciar.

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
DATABASE_URL="postgresql://usuario:senha@host:5432/banco"

LMSTUDIO_URL="http://localhost:1234/v1"

# Modelo reserva
GEMINI_API_KEY="sua-chave"

# Opcional: rastreamento no LangSmith
LANGSMITH_TRACING=false
LANGSMITH_API_KEY="sua-chave"
```

| Variável | Obrigatória | Uso |
| --- | --- | --- |
| `DATABASE_URL` | sim | Conexão com o PostgreSQL. |
| `LMSTUDIO_URL` | para usar o Qwen | Endereço do servidor do LM Studio (API compatível com OpenAI). |
| `GEMINI_API_KEY` | para usar o Gemini | Chave da API do Google Gemini. |
| `LANGSMITH_*` | não | Com `LANGSMITH_TRACING=true`, as perguntas, as consultas SQL e as respostas são enviadas ao LangSmith. |

O `.env` está no `.gitignore` e não deve ser commitado.

## Uso

Com a tabela criada e os dados carregados (veja [Banco de dados](#banco-de-dados)), inicie a API:

```bash
uv run uvicorn rain_agent.main:app
```

Se instalou com pip, ative o ambiente e use o mesmo comando sem o `uv run`.

Ela fica em `http://127.0.0.1:8000`, com documentação interativa em [`/docs`](http://127.0.0.1:8000/docs). Se nenhum modelo estiver disponível, o servidor não inicia.

O comando `uv run rain-agent` também inicia a API, mas em `0.0.0.0`, o que a deixa acessível para toda a rede local.

### `POST /query/agent`

Pedido, com o cabeçalho `Content-Type: application/json`:

| Campo | Tipo | Conteúdo |
| --- | --- | --- |
| `query` | string | Pergunta em linguagem natural |

Resposta:

| Campo | Tipo | Conteúdo |
| --- | --- | --- |
| `text` | string | Resposta do agente |
| `plot` | string ou `null` | Gráfico em PNG, codificado em base64, ou `null` se nenhum foi gerado |

| Status | Significado |
| --- | --- |
| `200` | Pergunta respondida |
| `422` | Pedido fora do formato: falta o campo `query` ou o cabeçalho JSON |
| `500` | Falha ao processar, por exemplo um local que o Open-Meteo não encontra |

Exemplo com `curl`:

```bash
curl -X POST http://127.0.0.1:8000/query/agent \
  -H "Content-Type: application/json" \
  -d '{"query": "qual foi o mês mais chuvoso em salvador em 2025?"}'
```

Exemplo em Python, salvando o gráfico:

```python
import base64

import requests

resposta = requests.post(
    "http://127.0.0.1:8000/query/agent",
    json={"query": "faça um gráfico da chuva por mês em salvador em 2025"},
).json()

print(resposta["text"])
if resposta["plot"]:
    with open("grafico.png", "wb") as arquivo:
        arquivo.write(base64.b64decode(resposta["plot"]))
```

O arquivo `request.http` traz um pedido pronto para clientes HTTP de editor, como o REST Client do VS Code.

## Banco de dados

O agente consulta uma única tabela:

```sql
create table chuva (
    id bigint generated by default as identity primary key,
    local text not null,
    data date not null,
    precipitacao_mm double precision check (precipitacao_mm >= 0),
    unique (local, data)
);
```

| Coluna | Conteúdo |
| --- | --- |
| `local` | Nome do local em minúsculas, como devolvido pela geocodificação |
| `data` | Dia da medição |
| `precipitacao_mm` | Chuva total do dia em mm (`NULL` sem medição) |

Se a tabela ficar em um serviço que expõe o banco por uma API pública, como o Supabase, ative o RLS nela.

### Carregar os dados

Este script baixa um local do Open-Meteo e grava no banco. Rode com `uv run python carregar.py`:

```python
import os

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values

from rain_agent.database.data_load import baixar_chuva

load_dotenv()
linhas = baixar_chuva("salvador", "2025-01-01", "2025-12-31")

with psycopg2.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
    execute_values(
        cur,
        """
        insert into chuva (local, data, precipitacao_mm) values %s
        on conflict (local, data) do update
        set precipitacao_mm = excluded.precipitacao_mm
        """,
        linhas,
    )
```

Como o par `(local, data)` é único, baixar o mesmo período de novo atualiza as linhas em vez de duplicá-las.

## Trocar de modelo

A ordem de preferência fica em `src/rain_agent/main.py`:

```python
agent = build_agent(choose_model(["qwen", "gemini"]))
```

Cada modelo é testado ao iniciar, e o primeiro que responder é usado até o servidor ser encerrado. Os modelos disponíveis ficam em `model_factory.py`.

## Estrutura

```
src/rain_agent/
├── main.py            # API FastAPI e escolha do modelo
├── agent.py           # build_agent: prompt, ferramentas e memória
├── model_factory.py   # Qwen (LM Studio) ou Gemini
├── tools.py           # update_data, execute_query, bar_plot, pie_plot
├── states.py          # DataFrameState: dados da consulta e gráfico
├── middlewares.py     # tool_monitor: log das ferramentas
├── utils.py           # ErrorInjector: injeta erros em SQL, para testes
└── database/
    └── data_load.py   # baixa a chuva do Open-Meteo
evals/
└── casos.json         # perguntas com SQL de referência e resultado esperado
```

## Projetos futuros

### Novos tipos de gráfico

Uma ferramenta nova, ao lado do `bar_plot` e `pie_plot`:

| Ferramenta | Gráfico | Exemplo de pergunta |
| --- | --- | --- |
| `scatter_plot` | Dispersão | "a chuva de salvador acompanha a de recife dia a dia?" |

Ela irá seguir o padrão de `bar_plot` e `pie_plot`: ler os dados que o `execute_query` guardou no estado do agente e gravar a imagem em `DataFrameState.plot`.

## Licença

[MIT](LICENSE)
