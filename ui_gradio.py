import gradio as gr
from agent_core import LifeAgentV2
import re
from datetime import datetime, timedelta
import json as json_lib

agent = LifeAgentV2()

# ================= 背景音乐播放器 =================
BGM_HTML = """
<div style="position: fixed; bottom: 16px; left: 16px; z-index: 1000; opacity:0.6;">
    <button id="bgm-toggle" style="
        background: rgba(255,255,255,0.7); border: none; cursor: pointer; color: #8C7A6B;
        font-size: 20px; width: 36px; height: 36px; border-radius: 50%;
        box-shadow: 0 1px 4px rgba(0,0,0,0.05); display: flex; align-items: center; justify-content: center;
        transition: all 0.2s;
    " title="背景音乐">♪</button>
    <audio id="bgm-audio" loop preload="none" src="/file=bgm.mp3"></audio>
</div>
<script>
(function() {
    const btn = document.getElementById('bgm-toggle');
    const audio = document.getElementById('bgm-audio');
    let playing = false;
    const saved = localStorage.getItem('bgm-playing');
    if (saved === 'true') {
        audio.play().then(() => { playing = true; btn.textContent = '♫'; }).catch(() => {});
    }
    btn.addEventListener('click', () => {
        if (playing) {
            audio.pause();
            btn.textContent = '♪';
            playing = false;
            localStorage.setItem('bgm-playing', 'false');
        } else {
            audio.play().then(() => {
                btn.textContent = '♫';
                playing = true;
                localStorage.setItem('bgm-playing', 'true');
            }).catch(() => {});
        }
    });
})();
</script>
"""

# ================= 卡片渲染 =================
def build_memory_cards(events):
    if not events:
        return "<div style='text-align:center; color:#aaa; padding:60px 0; font-size:16px;'>你的记忆档案还是空的<br>记录下今天的第一笔吧</div>"

    cards = ""
    for ev in events:
        draft = (ev.get("draft") or ev.get("text") or "")[:100]
        if len(draft) >= 100:
            draft += "…"
        date = ev["timestamp"][:10] if ev.get("timestamp") else ""
        tags = ev.get("tags", [])
        emotion = ev.get("emotion", "")
        media_paths = ev.get("media_paths", []) or []
        color_map = {"正面": "#D4A373", "负面": "#9D8189", "中性": "#C2B8A8"}
        bar_color = color_map.get(emotion, "#E0D6C8")
        try:
            ev_date = datetime.fromisoformat(date)
            days_ago = (datetime.now() - ev_date).days
            if days_ago == 0:
                time_ago = "今天"
            elif days_ago == 1:
                time_ago = "昨天"
            elif days_ago < 30:
                time_ago = f"{days_ago}天前"
            elif days_ago < 365:
                time_ago = f"{days_ago // 30}个月前"
            else:
                time_ago = f"{days_ago // 365}年前"
        except:
            time_ago = ""
        tag_html = ""
        for t in tags[:3]:
            tag_html += f'<span style="display:inline-block; background:#F3EFE9; color:#6B5E53; padding:1px 8px; margin:2px; border-radius:3px; font-size:11px;">{t}</span>'
        if len(tags) > 3:
            tag_html += f'<span style="display:inline-block; background:#EFEBE5; color:#8C7A6B; padding:1px 6px; margin:2px; border-radius:3px; font-size:11px;">+{len(tags)-3}</span>'
        media_note = ""
        if len(media_paths) > 0:
            media_note = f'<span style="position:absolute; right:8px; bottom:8px; font-size:11px; color:#aaa;">〔图·{len(media_paths)}〕</span>'

        cards += f"""
        <div class="memory-card" style="
            position:relative;
            background: #FFFCF7; border-radius: 4px; padding: 18px 20px 14px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.04);
            transition: all 0.25s ease;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            border-left: 3px solid {bar_color};
            cursor: default;
        ">
            <div>
                <div style="display:flex; justify-content:space-between; align-items: baseline; margin-bottom: 8px;">
                    <span style="font-family: 'JetBrains Mono', monospace; font-size: 13px; color: #8C7A6B;">{date}</span>
                    <span style="font-size: 11px; color: #B7A99A;">{time_ago}</span>
                </div>
                <div style="font-family: 'Noto Serif SC', Georgia, serif; font-size: 15px; line-height: 1.8; color: #3A3A3A; font-weight: 300;">
                    {draft}
                </div>
            </div>
            <div style="margin-top: 10px; display: flex; flex-wrap: wrap;">{tag_html}</div>
            {media_note}
        </div>
        """
    return f'<div class="memory-grid">{cards}</div>'

# ================= 情感日历 HTML =================
def emotion_calendar_html(days=28):
    timeline = agent.get_emotion_timeline(days)
    if not timeline:
        return "<div style='color:#aaa; text-align:center; padding:20px;'>暂无情绪数据</div>"
    color_map = {"正面": "#D4A373", "负面": "#9D8189", "中性": "#C2B8A8", "neutral": "#C2B8A8"}
    today = datetime.now().date()
    all_dates = [(today - timedelta(days=i)).isoformat() for i in range(days-1, -1, -1)]
    cells = ""
    timeline_dict = {e["date"]: e for e in timeline}
    for date in all_dates:
        ev = timeline_dict.get(date)
        if ev:
            emotion = ev["emotion"] or "中性"
            color = color_map.get(emotion, "#C2B8A8")
            tooltip = f"{date}: {emotion}"
        else:
            color = "#F0EBE3"
            tooltip = date
        cells += f'<div style="width:20px; height:20px; background:{color}; margin:2px; border-radius:3px;" title="{tooltip}"></div>'
    html = f"""
    <div style="display:flex; flex-wrap:wrap; align-items:center; gap:4px;">{cells}</div>
    <div style="margin-top:8px; font-size:12px; color:#aaa;">
        <span style="background:#D4A373; width:10px; height:10px; display:inline-block; border-radius:2px;"></span> 正面
        <span style="background:#9D8189; width:10px; height:10px; display:inline-block; border-radius:2px; margin-left:8px;"></span> 负面
        <span style="background:#C2B8A8; width:10px; height:10px; display:inline-block; border-radius:2px; margin-left:8px;"></span> 中性
    </div>
    """
    return html

# ================= 记录页 =================
def chat_with_agent(message, history):
    if not message.strip():
        return history, message
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": "…"})
    try:
        reply = agent.process_message(message)
    except Exception as e:
        reply = f"出错了：{e}"
    history[-1]["content"] = reply
    return history, ""

def handle_action(action, history):
    if not history:
        history = []
    if action == "确认保存":
        reply = agent._handle_with_draft("确认")
    elif action == "取消":
        reply = agent._handle_with_draft("取消")
    elif action == "修改草稿":
        reply = "请直接在聊天框输入修改意见"
    else:
        reply = ""
    history.append({"role": "assistant", "content": reply})
    return history

# ================= 浏览页编辑相关函数 =================
def get_memory_options(filter_tag=""):
    events = agent.get_all_events()
    if filter_tag:
        events = [e for e in events if filter_tag in e.get("tags", [])]
    options = [f"{ev['id']:04d} | {ev['timestamp'][:10]} | {(ev.get('draft') or ev['text'])[:40]}" for ev in reversed(events)]
    return gr.update(choices=options)

def load_memory(selected):
    if not selected:
        return "", "", None
    try:
        ev_id = int(selected.split("|")[0].strip())
    except:
        return "", "", None
    ev = agent.get_event_detail(ev_id)
    if ev:
        return ev.get("draft", ev["text"]), ", ".join(ev.get("tags", [])), ev_id
    return "", "", None

def save_memory(text, tags_str, ev_id):
    if not ev_id:
        gr.Warning("请先选择一条记忆")
        return "请先选择一条记忆", get_memory_options(), text, tags_str, ev_id
    tags = [t.strip() for t in tags_str.split(",") if t.strip()]
    agent.update_event(ev_id, new_draft=text, new_tags=tags)
    gr.Info("修改已保存")
    return "已保存", get_memory_options(), text, tags_str, ev_id

def delete_memory(ev_id):
    if not ev_id:
        return get_memory_options(), "", "", None
    agent.delete_event(ev_id)
    gr.Info("记忆已删除")
    return get_memory_options(), "", "", None

# ================= 里程碑相关 =================
def load_milestone_text():
    return agent.get_milestones_markdown()

def save_milestones(md_text):
    data = agent.parse_milestones_markdown(md_text)
    agent.update_milestones(data)
    return "里程碑已保存"

def regenerate_milestones():
    agent.generate_life_milestones()
    return agent.get_milestones_markdown()

# ================= 历史上的今天 =================
def today_in_history():
    events = agent.brain.get_today_in_history()
    if not events:
        return "<div style='color:#aaa; text-align:center;'>今天没有旧日记忆</div>"
    html = ""
    for ev in events:
        date = ev["timestamp"][:10]
        text = (ev.get("draft") or ev.get("text", ""))[:100]
        html += f"<p style='margin-bottom:16px;'><b style='font-family: monospace;'>{date}</b><br><span style='color:#555;'>{text}</span></p>"
    return html

# ================= 探索页（问题回答） =================
def explore_question(question):
    """处理探索页提问，返回干净的 HTML 答案"""
    if not question.strip():
        return "<p style='color:#aaa; text-align:center;'>输入一个问题，唤醒你的记忆</p>"
    raw = agent.explore_answer(question)
    # 去除大部分表情符号和特殊符号，保留中英文、标点
    clean = re.sub(r'[^\w\s\u4e00-\u9fff.,!?;:()，。！？；：“”‘’—…・·-]', '', raw)
    return f"<div style='font-size: 16px; line-height: 1.8; color: #3A3A3A; padding: 10px 0;'>{clean}</div>"

# ================= 实体网络编辑 =================
def load_entity_text():
    return agent.get_entity_network_markdown()

def save_entity(md_text):
    net = agent.parse_entity_markdown_to_network(md_text)
    agent.update_entity_network(net)
    return "实体网络已保存"

def regenerate_entity():
    agent.generate_entity_network()
    return agent.get_entity_network_markdown()

# ================= 全局样式 =================
CUSTOM_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@300;400&family=JetBrains+Mono&display=swap');

body, .gradio-container {
    background: #FAF7F2;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
    color: #2C2416;
    margin: 0;
    background-image: url("data:image/svg+xml,%3Csvg width='100' height='100' viewBox='0 0 100 100' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.65' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)' opacity='0.03'/%3E%3C/svg%3E");
}

h1, h2, h3 {
    font-weight: 400;
    color: #3A332A;
    letter-spacing: 0.02em;
}

.gr-button {
    background: #3A332A !important;
    border: none !important;
    color: #F5EFE6 !important;
    border-radius: 6px !important;
    font-size: 14px !important;
    padding: 8px 18px !important;
    font-weight: 400;
    transition: background 0.2s;
}
.gr-button:hover {
    background: #5A4F42 !important;
}

.gr-textbox textarea, .gr-textbox input {
    background: #FFFCF7 !important;
    border: 1px solid #E0D6C8 !important;
    border-radius: 6px !important;
    font-family: "Noto Serif SC", Georgia, serif;
    font-size: 15px !important;
    color: #3A3A3A !important;
    padding: 10px 14px !important;
}

.gr-chatbot {
    background: transparent !important;
    border: none !important;
    border-radius: 8px;
}

.memory-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 14px;
    padding: 8px 0;
}
.memory-card:hover {
    box-shadow: 0 4px 12px rgba(0,0,0,0.06);
    transform: translateY(-2px);
}

#bgm-toggle:hover { opacity: 0.9; }
footer { display: none !important; }
"""

# ================= UI 组装 =================
with gr.Blocks(css=CUSTOM_CSS, title="人生档案馆", head=BGM_HTML) as demo:
    gr.HTML("""<div style="text-align:center; margin: 20px 0 30px;">
        <h1 style="font-family:'Noto Serif SC', serif; font-weight:300; font-size:2.5em; margin-bottom: 5px;">人生档案馆</h1>
        <p style="color:#8C7A6B; font-size:14px;">每一刻，都是孤本</p>
    </div>""")

    # ---------- 记录 ----------
    with gr.Tab("记录"):
        chatbot = gr.Chatbot(height=450, elem_id="main-chat", type="messages")
        with gr.Row():
            msg_input = gr.Textbox(show_label=False, placeholder="今天发生了什么？")
            send_btn = gr.Button("发送", variant="primary")
        with gr.Row():
            confirm_btn = gr.Button("确认保存", size="sm")
            cancel_btn = gr.Button("取消", size="sm")
            modify_btn = gr.Button("修改草稿", size="sm")

        send_btn.click(chat_with_agent, [msg_input, chatbot], [chatbot, msg_input])
        msg_input.submit(chat_with_agent, [msg_input, chatbot], [chatbot, msg_input])
        confirm_btn.click(lambda h: handle_action("确认保存", h), chatbot, chatbot)
        cancel_btn.click(lambda h: handle_action("取消", h), chatbot, chatbot)
        modify_btn.click(lambda h: handle_action("修改草稿", h), chatbot, chatbot)

    # ---------- 浏览 ----------
    with gr.Tab("浏览"):
        with gr.Row():
            filter_input = gr.Textbox(show_label=False, placeholder="按标签筛选")
            filter_btn = gr.Button("筛选", size="sm")
            clear_btn = gr.Button("全部", size="sm")
        cards_html = gr.HTML(build_memory_cards(agent.get_all_events()))
        filter_btn.click(lambda t: build_memory_cards([e for e in agent.get_all_events() if t in e.get("tags", [])]),
                         inputs=filter_input, outputs=cards_html)
        clear_btn.click(lambda: build_memory_cards(agent.get_all_events()), outputs=cards_html)

        # 编辑区
        with gr.Accordion("编辑记忆", open=False):
            memory_dropdown = gr.Dropdown(label="选择一条记忆", choices=[], interactive=True)
            edit_text = gr.Textbox(label="描述", lines=5)
            edit_tags = gr.Textbox(label="标签（逗号分隔）")
            with gr.Row():
                save_btn = gr.Button("保存修改", variant="primary")
                delete_btn = gr.Button("删除记忆", variant="stop")
            edit_status = gr.Markdown()
            current_id = gr.State(None)

            demo.load(lambda: get_memory_options(), outputs=memory_dropdown)
            memory_dropdown.change(fn=load_memory, inputs=memory_dropdown, outputs=[edit_text, edit_tags, current_id])
            save_btn.click(fn=save_memory, inputs=[edit_text, edit_tags, current_id],
                           outputs=[edit_status, memory_dropdown, edit_text, edit_tags, current_id])
            delete_btn.click(fn=delete_memory, inputs=[current_id],
                            outputs=[memory_dropdown, edit_text, edit_tags, current_id])

        # 情绪色谱
        with gr.Accordion("情绪色谱", open=False):
            emotion_html = gr.HTML(emotion_calendar_html)
            emotion_refresh = gr.Button("刷新色谱", size="sm")
            emotion_refresh.click(fn=lambda: emotion_calendar_html(), outputs=emotion_html)

        # 人生里程碑
        with gr.Accordion("人生里程碑", open=False):
            milestone_text = gr.Textbox(label="里程碑（Markdown）", lines=10)
            with gr.Row():
                milestone_refresh_btn = gr.Button("AI 重新生成", size="sm")
                milestone_save_btn = gr.Button("保存里程碑", variant="primary")
            milestone_status = gr.Markdown()
            demo.load(load_milestone_text, outputs=milestone_text)
            milestone_refresh_btn.click(fn=regenerate_milestones, outputs=milestone_text)
            milestone_save_btn.click(fn=save_milestones, inputs=milestone_text, outputs=milestone_status)

    # ---------- 探索 ----------
    with gr.Tab("探索"):
        explore_q = gr.Textbox(show_label=False, placeholder="问一个关于你的问题…")
        explore_btn = gr.Button("唤醒记忆")
        explore_ans = gr.HTML()
        explore_btn.click(explore_question, explore_q, explore_ans)
        explore_q.submit(explore_question, explore_q, explore_ans)

        with gr.Accordion("实体网络", open=False):
            entity_text = gr.Textbox(label="网络（Markdown）", lines=8)
            with gr.Row():
                entity_refresh_btn = gr.Button("AI 重新生成", size="sm")
                entity_save_btn = gr.Button("保存网络", variant="primary")
            entity_status = gr.Markdown()
            demo.load(load_entity_text, outputs=entity_text)
            entity_refresh_btn.click(fn=regenerate_entity, outputs=entity_text)
            entity_save_btn.click(fn=save_entity, inputs=entity_text, outputs=entity_status)

    # ---------- 往日 ----------
    with gr.Tab("往日"):
        today_md = gr.HTML(today_in_history())
        refresh_btn = gr.Button("刷新")
        refresh_btn.click(today_in_history, outputs=today_md)

    # ---------- 设置 ----------
    with gr.Tab("设置"):
        gr.Markdown("### 数据管理")
        with gr.Row():
            export_md_btn = gr.Button("导出 Markdown")
            export_json_btn = gr.Button("导出 JSON")
        export_file = gr.File(interactive=False)
        export_md_btn.click(agent.export_markdown, outputs=export_file)
        export_json_btn.click(agent.export_json, outputs=export_file)
        gr.Markdown("---")
        import_file = gr.File(label="导入 JSON 记忆文件", file_types=[".json"])
        import_btn = gr.Button("开始导入")
        import_msg = gr.Markdown()
        import_btn.click(agent.import_json_file, import_file, import_msg)

if __name__ == "__main__":
    demo.queue()
    demo.launch(server_name="127.0.0.1", server_port=7860)