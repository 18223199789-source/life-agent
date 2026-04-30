from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

# 创建嵌入函数实例（首次运行会自动下载约80MB模型）
embed_fn = ONNXMiniLM_L6_V2()

def embed_text(text: str) -> list:
    return embed_fn([text])[0].tolist()