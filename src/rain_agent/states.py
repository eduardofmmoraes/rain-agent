from langchain.agents import AgentState

class DataFrameState(AgentState):
    data: list[dict]
    plot: bytes | None