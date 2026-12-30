import pandas as pd
import base64
import uvicorn

from rain_agent.agent import build_agent
from rain_agent.model_factory import get_model
from fastapi import FastAPI
from pydantic import BaseModel

class AgentQuery(BaseModel):
    query: str

class AgentResponse(BaseModel):
    text: str
    plot: str | None
    tool_callings: list | None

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

agent = build_agent(choose_model(["qwen", "gemini"]))
app = FastAPI()

@app.post("/query/agent")
def query(query: AgentQuery) -> AgentResponse:
    config = {"configurable": {"thread_id": "conversa_1"}}
    result = agent.invoke({"messages": [{"role": "user", "content": query.query}], 
                           "plot": None}, config)
    plot = result.pop("plot")
    messages = result["messages"]
    last_human_id = len(messages) - 1
    while messages[last_human_id].type != "human": last_human_id -= 1
    tool_calls = []
    [[tool_calls.append(call["name"]) for call in msg.tool_calls] 
     for msg in result["messages"][last_human_id:] if getattr(msg, "tool_calls", None)]
    
    return AgentResponse(
        text=result["messages"][-1].text, 
        plot=base64.b64encode(plot).decode() if plot else None,
        tool_callings=tool_calls
    )

def main():
    uvicorn.run(app, host="0.0.0.0", port=8000)