# Life Agent — 你的 AI 生活伴侣

一个会记住你、理解你、偶尔想起你的 AI 伴侣系统。支持 QQ Bot 和 Web 双端对话。

**核心理念**：你不在的时候它在积累，你来了它知道该说什么。

## 特性

- **五层记忆系统**：事实存储 → 片段理解 → 每日固化 → 每周模式 → 人格画像，全链路自动运行
- **智能检索**：BM25 关键词 + ChromaDB 向量语义 + 实体关系图谱三通道融合
- **14 种可切换人格**：槽位系统支持运行时切换和自定义 prompt 编辑
- **主动触达**：非定时器，概率驱动——越久没聊越想你，凌晨不打扰
- **QQ + Web 双端**：共享同一记忆系统，QQ Bot (NapCatQQ/OneBot11) 集成

## 快速开始

```bash
# 1. 安装依赖
pip install fastapi uvicorn chromadb spacy requests websocket-client
python -m spacy download zh_core_web_sm

# 2. 配置 DeepSeek API Key
# 浏览器打开 http://127.0.0.1:7860 → 设置 → LLM 配置 → 填入你的 API Key

# 3. 一键启动
python start_all.py
```

单独启动：
```bash
python server.py      # Web API (7860)
python qq_bridge.py   # QQ 桥接 (需要 NapCatQQ)
```

## 架构

```
QQ/Web → FastAPI → 聊天引擎
                    ├── 记忆检索 (BM25 + ChromaDB + EntityGraph)
                    ├── L1→L5 记忆固化管线
                    ├── 14 人格槽位系统
                    └── 主动触达引擎
```

## 技术栈

Python / FastAPI / SQLite / ChromaDB / spaCy / OneBot11 / Vanilla JS

## 项目结构

```
agent_core.py          — 核心引擎
server.py              — 77 个 API 路由
agent/
  hybrid_retriever.py  — 混合检索引擎
  entity_graph.py      — 实体关系图谱
  memory_consolidator.py — 五层记忆固化
  personality_loader.py  — 人格系统
  outreach.py          — 主动触达
  episode_extractor.py — 片段理解
qq_bridge.py           — QQ 桥接器
start_all.py           — 一键启动 + 保活
```

## License

MIT
