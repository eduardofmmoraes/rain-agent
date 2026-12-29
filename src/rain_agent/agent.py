import matplotlib
matplotlib.use("Agg")

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from rain_agent.tools import bar_plot, update_data, execute_query, pie_plot
from rain_agent.middlewares import tool_monitor
from rain_agent.states import DataFrameState

def build_agent(model):
    sql_schema = """
DB Schema:
    Tables:
        chuva(id: integer, local: text, data: timestamp, precipitacao_mm: real)
    """

    agent = create_agent(
        model=model,
        tools=[bar_plot, update_data, execute_query, pie_plot],
        system_prompt=(
            "Você é um especialista em POSTGRES. Sempre que requisitado, você converte linguagem natural em consulta SQL. Se achar adequado, a depender da consulta, gere um gráfico."
            f"{sql_schema}"
            "por padrão, monte a consulta para que o eixo x do gráfico seja a data"
        ),
        checkpointer=InMemorySaver(),
        middleware=[tool_monitor],
        state_schema=DataFrameState
    )

    return agent