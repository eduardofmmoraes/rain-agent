import sqlite3
from pathlib import Path
import os
import pandas as pd
import io
import psycopg2 as pg

from matplotlib import pyplot as plt
from langchain.tools import tool, ToolRuntime
from langchain.messages import ToolMessage
from langgraph.types import Command

from rain_agent.database.data_load import baixar_chuva, salvar
from rain_agent.states import DataFrameState
from decimal import Decimal

GRAFICO = Path(__file__).resolve().parent / "plot"
LIMIT_NO_MESSAGE = 20

MISSING_COLUMNS_MESSAGE = lambda missing_columns, tool_name, result: "Essas colunas não aparecem nos dados retornados utilizando a consulta mais recente: [" + ", ".join(missing_columns) + "]. Colunas disponíveis: [" + ", ".join(result.columns) + f"]. Caso alguma coluna disponível sirva para o gráfico desejado, olhe nas colunas disponíveis e chame a tool {tool_name} com essa coluna no lugar da coluna faltante. Caso nenhuma coluna disponível sirva, construa uma nova query SQL e utilize a tool execute_query para executá-la."

ALLOWED_COMMANDS = {
    sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE,
}

def only_read(action, *_):
    return sqlite3.SQLITE_OK if action in ALLOWED_COMMANDS else sqlite3.SQLITE_DENY

@tool
def execute_query(query: str, runtime: ToolRuntime[None, DataFrameState]):
    """Executa a query gerada no banco de dados
    
    Args:
        query: query gerada
    """
    
    try:
        # with sqlite3.connect(BANCO) as conn:
        #     conn.set_authorizer(only_read)
        #     cursor = conn.cursor()
            # cursor.execute(query)
            # data = cursor.fetchall()
            # columns = [d[0] for d in cursor.description]

        # df = pd.DataFrame(data, columns=columns)
        # response = supabase.table("chuva").

        with pg.connect(os.environ.get("DATABASE_URL")) as conn:
            conn.set_session(readonly=True)
            cursor = conn.cursor()
            cursor.execute(query)
            data = cursor.fetchall()
            columns = [d[0] for d in cursor.description]
        df = pd.DataFrame(data, columns=columns)

        if df.empty: return Command(update={
            "data": [],
            "messages": [ToolMessage(
                content="A consulta não retornou dados",
                tool_call_id=runtime.tool_call_id
            )]
        })

        message_df = df.head(LIMIT_NO_MESSAGE).to_markdown(index=False)
        message = ""
        if df.shape[0] <= LIMIT_NO_MESSAGE:
            message += f"Abaixo estão os dados retornados:\n{message_df}\n\n"
        else:
            message += f"Abaixo estão as amostras dos dados retornados\n{message_df}\n\nEssas amostras podem ser usadas para perguntas em que o resultado dependa exclusivamente dos valores presentes nas amostras. Essas amostras não podem ser usadas para conclusões que dependam do conjunto completo. Caso precise do conjunto completo, faça uma nova requisição ao banco utilizando a tool execute_query, adicionando a nova operação que depende do conjunto completo à query anterior"

        return Command(update={
            "data": df.to_dict("records"),
            "messages": [ToolMessage(
                content=message,
                tool_call_id=runtime.tool_call_id
            )]
        })
    except pg.Error as e:
        return Command(update={
            "data": [],
            "messages": [ToolMessage(
                content=f"o primeiro erro identificado na query foi: {str(e)}. verifique se a query não contem mais erros e modifique a query para corrigir todos, sem mudar o que a query quer consultar",
                tool_call_id=runtime.tool_call_id
            )]
        })

@tool
def bar_plot(x_column: str, y_columns: list[str], plot_title: str, runtime: ToolRuntime[None, DataFrameState]) -> str:
    """Gera um gráfico de barras

    Rules:
        a consulta do banco mais recente tem que ter retornado algum dado, contendo tanto x_column quanto todas as colunas de y_columns
    
    Args:
        x_column: coluna da tabela para ser o eixo x
        y_columns: lista com as colunas da tabela para ser o eixo y
        plot_title: título do gráfico
    """

    result = pd.DataFrame(runtime.state.get("data"))
    result = result.map(lambda v: float(v) if isinstance(v, Decimal) else v)

    if result.empty: return Command(update={
        "plot": None,
        "messages": [ToolMessage(
            content="sem dados para plotar. utilize a tool execute_query para fazer uma nova consulta antes de gerar o gráfico.",
            tool_call_id=runtime.tool_call_id
        )]
    })

    missing_columns = []
    for col in [*y_columns, x_column]:
        if col not in result.columns: missing_columns.append(col)

    if len(missing_columns) > 0: return Command(update={
        "plot": None,
        "messages": [ToolMessage(
            content=MISSING_COLUMNS_MESSAGE(missing_columns, "bar_plot", result),
            tool_call_id=runtime.tool_call_id
        )]
    })

    ax = result.plot.bar(x=x_column, y=y_columns, title=plot_title)
    fig = ax.get_figure()
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")

    return Command(update={
        "plot": buffer.getvalue(),
        "messages": [ToolMessage(
            content="Gráfico gerado com sucesso.",
            tool_call_id=runtime.tool_call_id
        )]
    })

@tool
def pie_plot(label_column: str, size_column: str, plot_name: str, plot_title: str, runtime: ToolRuntime[None, DataFrameState]) -> str:
    """Gera um gráfico de pizza

    Rules:
        a consulta do banco mais recente tem que ter retornado algum dado, contendo tanto label_column quanto size_column
    
    Args:
        label_column: coluna da tabela contendo as labels do gráfico de pizza
        size_column: coluna da tabela contendo os tamanhos das partes do gráfico de pizza
        plot_name: nome do gráfico
        plot_title: título do gráfico
    """

    result = pd.DataFrame(runtime.state.get("data"))
    result = result.map(lambda v: float(v) if isinstance(v, Decimal) else v)

    if result.empty: return Command(update={
        "plot": None,
        "messages": [ToolMessage(
            content="sem dados para plotar. utilize a tool execute_query para fazer uma nova consulta antes de gerar o gráfico.",
            tool_call_id=runtime.tool_call_id
        )]
    })

    missing_columns = []
    for col in [label_column, size_column]:
        if col not in result.columns: missing_columns.append(col)

    if len(missing_columns) > 0: return Command(update={
        "plot": None,
        "messages": [ToolMessage(
            content=MISSING_COLUMNS_MESSAGE(missing_columns, "pie_plot", result),
            tool_call_id=runtime.tool_call_id
        )]
    })

    ax = result.set_index(label_column).plot.pie(y=size_column, title=plot_title)
    fig = ax.get_figure()
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")

    return Command(update={
        "plot": buffer.getvalue(),
        "messages": [ToolMessage(
            content="Gráfico gerado com sucesso.",
            tool_call_id=runtime.tool_call_id
        )]
    })

@tool
def update_data(local: str = "salvador", start_date: str = "2025-01-01", end_date: str = "2025-12-31"):
    """Apenas caso a tool execute_query seja executada e algum os dados requisitados não estejam presentes no banco, 
    atualiza o banco de dados com request dos dados faltantes para a api do openmeteo
    
    Args:
        local: local das medições (em pt-br e tudo minúsculo)
        start_date: início do período que deseja baixar
        end_date: final do período que deseja baixar
    """
    linhas = baixar_chuva(local=local, start_date=start_date, end_date=end_date)
    salvar(linhas)

    return "Banco atualizado com sucesso."