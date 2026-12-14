import os

from langchain.chat_models import init_chat_model
from dotenv import load_dotenv

load_dotenv()

def get_model(model_name):
    if model_name == "gemini":
        return init_chat_model(
            model="google_genai:gemini-3.8-flash",
            api_key=os.getenv("GEMINI_API_KEY"),
            configurable_fields="any",
            temperature=os.getenv("GEMINI_TEMPERATURE")
        )

    if model_name == "qwen":
        return init_chat_model(
            model="openai:qwen/qwen3.6-35b-a3b",
            api_key="lmstudio",
            base_url=os.getenv("LMSTUDIO_URL")
        )