import matplotlib
matplotlib.use("Agg")

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from rain_agent.model_factory import get_model
from rain_agent.tools import bar_plot, update_data, execute_query, pie_plot
from rain_agent.middlewares import tool_monitor
from rain_agent.states import DataFrameState

def choose_model(names):
    for model in names:
        try:
            llm = get_model(model)
            llm.invoke("Responda apenas ok.")
            print(f"Modelo utilizado: {model}")
            return llm
        except Exception as e:
            print(f"Modelo {model} indisponível.")
    raise SystemExit("Nenhum modelo disponível")

def main():
    sql_schema = """
DB Schema:
    Tables:
        chuva(id: integer, local: text, data: timestamp, precipitacao_mm: real)
    """

    sql_llm = choose_model(["qwen", "gemini"])

    agent = create_agent(
        model=sql_llm,
        tools=[bar_plot, update_data, execute_query, pie_plot],
        system_prompt=(
            "Você é um especialista em SQLITE. Sempre que requisitado, você converte linguagem natural em consulta SQL. Se achar adequado, a depender da consulta, gere um gráfico."
            f"{sql_schema}"
            "por padrão, monte a consulta para que o eixo x do gráfico seja a data"
        ),
        checkpointer=InMemorySaver(),
        middleware=[tool_monitor],
        state_schema=DataFrameState
    )

    config = {"configurable": {"thread_id": "conversa_1"}}
    while True:
        nl_query = input(".: ")
        if nl_query == "exit": break

        result = agent.invoke({"messages": [{"role": "user", "content": nl_query}]}, config)
        print(f"Agent: {result["messages"][-1].content}")

if __name__ == "__main__":
    main()