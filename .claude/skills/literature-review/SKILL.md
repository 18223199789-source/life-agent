# 文献综述与机制梳理 Skill

当用户提出以下需求时触发：
- "帮我梳理XX主题的文献"
- "找XX的影响机制"
- "XX领域有哪些实证研究"
- "这些论文的机制变量/方法/数据是什么"
- "帮我做文献综述"
- "对比这几篇论文"

---

## 核心工作流

### 阶段 1︎ 多源检索

同时从多个来源搜索：

1. **Semantic Scholar 搜索**（首选，覆盖面最广，包含经济学文献）
   - 用 `s2_search` 搜索核心关键词（英文翻译用户的中文关键词）
   - 对每个关键词变体分别搜索，如：
     - "urban-rural income gap mechanism"
     - "urban-rural income disparity China"
     - "digital village rural income"
     - "fiscal decentralization urban-rural inequality"
   - 每轮搜索取 top 20，按引用量排序

2. **arXiv 搜索**（补充最新 working paper）
   - 用 `arxiv_search` 搜最新论文，按时间倒序
   - 关注近 2 年的 preprint

3. **引用链追踪**（定位核心文献）
   - 对搜到的每篇高引论文，用 `s2_get_citations` 找谁引用了它
   - 用 `s2_get_references` 找它引用了谁
   - 识别出"种子论文"（被引最多、最相关的 3-5 篇）

### 阶段 2︎ 机制提取

对每篇核心论文，结构化提取：

| 维度 | 提取内容 |
|------|----------|
| **研究问题** | 一句话概括 |
| **解释变量 X** | 核心自变量是什么 |
| **被解释变量 Y** | 因变量（城乡收入差距的度量方式） |
| **机制变量 M** | 中介变量/机制路径 |
| **调节变量** | 异质性分析的维度 |
| **数据来源** | CFPS/CHFS/省级面板/县级面板/年份跨度 |
| **实证方法** | DID/IV/RDD/空间杜宾/中介效应/门槛回归/fsQCA |
| **内生性处理** | 工具变量/安慰剂检验/Heckman/PSM |
| **核心结论** | 机制方向、显著性、效应量 |
| **研究空白** | 作者自己提到的 limitation |

### 阶段 3︎ 横向对比

生成文献对比矩阵：

```
| 论文 | X → M → Y 路径 | 方法 | 数据 | 效应方向 | 亮点 |
|------|----------------|------|------|----------|------|
| A    | 数字乡村→农业技术进步→缩小差距 | 空间杜宾 | 省级2011-2021 | 负向显著 | 空间溢出 |
| B    | 财政分权→城市偏向→扩大差距 | 固定效应 | CFPS 2014-2018 | 正向显著 | 微观机制 |
| ...  | ...            | ...  | ...  | ...      | ...  |
```

### 阶段 4︎ 空白发现

基于对比矩阵，自动识别：
- **机制空白**：哪些可能的机制路径还没人做
- **方法空白**：哪些内生性处理方法该领域还没用
- **数据空白**：哪些数据库还没被充分利用
- **交叉空白**：哪些机制 × 方法的组合是全新的

### 阶段 5︎ 深度阅读（可选）

对标记为"核心"的论文：
- 用 `read_pdf` 或 `document_qa` 精读全文
- 重点读：机制讨论部分、内生性处理、稳健性检验
- 提取可直接引用的句子和数据

---

## 关键词翻译映射（中文 → 英文）

| 中文 | 英文检索词 |
|------|-----------|
| 城乡收入差距 | urban-rural income gap/inequality/disparity |
| 数字乡村 | digital village/rural digitalization |
| 财政分权 | fiscal decentralization |
| 土地流转 | land transfer/circulation |
| 新型城镇化 | new-type urbanization |
| 乡村振兴 | rural revitalization |
| 电商进农村 | rural e-commerce |
| 平台经济 | platform economy |
| 农业产业集聚 | agricultural industrial agglomeration |
| 劳动力转移 | rural labor transfer/migration |
| 农业科技进步 | agricultural technology progress |
| 公共基本服务 | basic public services |
| 中介效应 | mediation effect/mechanism |
| 调节效应 | moderation effect |
| 空间溢出 | spatial spillover |
| 双重差分 | difference-in-differences (DID) |
| 工具变量 | instrumental variable (IV) |
| 断点回归 | regression discontinuity (RDD) |

---

## 注意事项

- **引用真实性**：Semantic Scholar 返回的都是真实论文，引用自带 DOI/Corpus ID，不要造假
- **不要只看摘要**：对关键论文用 `read_pdf` 或 `document_qa` 深入阅读机制讨论部分
- **注意学科交叉**：城乡收入差距问题涉及经济学、公共管理、农业经济、区域科学，跨库搜索
- **时间敏感**：优先 2024-2026 年的文献，但奠基性论文（高引）不受时间限制
- **中文文献**：Semantic Scholar 对中文期刊覆盖有限，提醒用户可能需要补充知网检索
