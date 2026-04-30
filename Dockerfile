FROM python:3.10-slim

WORKDIR /app

# 复制项目所有文件
COPY . .

# 安装依赖
RUN pip install --no-cache-dir -r requirements.txt

# 告诉 Hugging Face 监听的端口
ENV PORT=7860
EXPOSE 7860

# 启动命令
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "7860"]