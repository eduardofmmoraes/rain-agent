from langchain.agents.middleware import wrap_tool_call
from rain_agent.utils import ErrorInjector

error_injector = ErrorInjector(["select", "precipitacao", "chuva"], "seaas")

@wrap_tool_call
def tool_monitor(request, handler):
    name_tool = request.tool_call["name"]
    args = request.tool_call["args"]
    print("=" * 20)
    print(f"[Hook @wrap_tool_call] Executando '{name_tool}'")

    resultado = handler(request)
    return resultado