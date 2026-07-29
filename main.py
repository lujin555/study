from fastapi import FastAPI
from openai import OpenAI
from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

# 必须最先定义app！！
app = FastAPI(title="DeepSeek对话接口")

# 初始化大模型客户端
client = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

# 对话函数
def chat_with_llm(user_msg: str):
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": user_msg}]
    )
    return response.choices[0].message.content

# 接口
@app.post("/chat")
async def chat(message: str):
    try:
        res = chat_with_llm(message)
        return {"code":200, "data":res}
    except Exception as e:
        return {"code":500, "msg":str(e)}

# 启动入口，放在文件最后
if __name__ == "__main__":
    import uvicorn
    from config import SERVER_HOST, SERVER_PORT
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT)