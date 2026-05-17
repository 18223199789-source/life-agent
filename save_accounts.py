import json

accounts = {
    "accounts": [
        {"username": "explorer", "password": "explorer2024", "persona": "人生探索者 - 小叶", "description": "产品经理考虑转行开咖啡店，有丰富生活和消费记录"},
        {"username": "thinker", "password": "thinker2024", "persona": "深度思考者 - 阿哲", "description": "研究AI与意识本质，在学术和产业间抉择"},
        {"username": "dreamer", "password": "dreamer2024", "persona": "诗意生活家 - 小梦", "description": "画画、插花、烤面包，用艺术感知生活"},
    ],
    "url": "http://localhost:7860",
    "note": "deepseek apikey: YOUR_DEEPSEEK_API_KEY"
}

with open("test_accounts.json", "w", encoding="utf-8") as f:
    json.dump(accounts, f, ensure_ascii=False, indent=2)

print("Test accounts saved!")
for a in accounts["accounts"]:
    print(f"  {a['username']} / {a['password']} - {a['persona']}")
