import sqlite3
from pathlib import Path

import pandas as pd

from matplotlib import pyplot as plt
from langchain.tools import tool, ToolRuntime
from langchain.messages import ToolMessage
from langgraph.types import Command

from rain_agent.database.data_load import BANCO, baixar_chuva, salvar
from rain_agent.states import DataFrameState

GRAFICO = Path(__file__).resolve().parent / "plot" / "grafico.png"

@tool
def execute_query(query: str, runtime: ToolRuntime[None, DataFrameState]):
    """Executa a query gerada no banco de dados
    
    Args:
        query: query gerada
    """
    try:
        with sqlite3.connect(BANCO) as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            data = cursor.fetchall()
            columns = [d[0] for d in cursor.description]

        df = pd.DataFrame(data, columns=columns)
        if df.empty: return "A consulta não retornou dados"

        return Command(update={
            "data": df.to_dict("records"),
            "messages": [ToolMessage(
                content="Consulta feita no banco.",
                tool_call_id=runtime.tool_call_id
            )]
        })
    except sqlite3.Error as e:
        return e

@tool
def bar_plot(x_column: str, y_column: list[str], runtime: ToolRuntime[None, DataFrameState]) -> str:
    """Gera um gráfico de barras
    
    Args:
        x_column: coluna da tabela para ser o eixo x
        y_column: lista com as colunas da tabela para ser o eixo y
    """

    result = pd.DataFrame(runtime.state.get("data"))

    ax = result.plot.bar(x=x_column, y=y_column)
    fig = ax.get_figure()
    fig.tight_layout()
    GRAFICO.parent.mkdir(exist_ok=True)
    fig.savefig(GRAFICO)
    plt.close(fig)

    return "Gráfico preparado com sucesso."

@tool
def update_data(local: str = "salvador", start_date: str = "2025-01-01", end_date: str = "2025-12-31"):
    """Atualiza o banco de dados com dados da api do openmeteo. 
    Cria o banco caso ele não exista
    
    Args:
        local: local das medições (em pt-br e tudo minúsculo)
        start_date: início do período que deseja baixar
        end_date: final do período que deseja baixar
    """
    linhas = baixar_chuva(local=local, start_date=start_date, end_date=end_date)
    salvar(linhas)

    return "Banco atualizado com sucesso."