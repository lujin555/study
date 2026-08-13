import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# 默认只监听本机；需要局域网访问时通过环境变量覆盖
SERVER_HOST = os.getenv("SERVER_HOST", "127.0.0.1")
SERVER_PORT = int(os.getenv("SERVER_PORT", "8082"))
DB_PATH = os.getenv("CHATBOT_DB_PATH", str(BASE_DIR / "chatbot.db"))
DOCS_DIR = os.getenv("CHATBOT_DOCS_DIR", str(BASE_DIR / "docs"))

LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")

# 开发/演示模式：设为 1 时不请求真实模型，返回模拟流式回复
MOCK_LLM = os.getenv("CHATBOT_MOCK_LLM") == "1"
