from dotenv import load_dotenv
import os
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8082
load_dotenv()

LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL")
LLM_MODEL = os.getenv("LLM_MODEL")