# 1. 使用轻量级的官方 Python 3.10 镜像作为基础
FROM python:3.10-slim

# 2. 设置工作目录
WORKDIR /app

# 3. 复制依赖文件并安装（利用 Docker 缓存机制，加快后续构建速度）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. 复制项目的所有代码到容器中
COPY . .

# 5. 声明运行时端口
EXPOSE 7860

# 6. 设置启动命令，启动你的 FastAPI 应用
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "7860"]