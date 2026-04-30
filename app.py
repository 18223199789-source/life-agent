import os
import uvicorn
from server import app

# 添加 ModelScope 平台需要的健康检查接口
@app.get("/config")
async def config():
    return {"status": "ok"}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    uvicorn.run(app, host="0.0.0.0", port=port)