from storage.event_db import EventDB
from datetime import datetime
import uuid

class SessionManager:
    def __init__(self, db: EventDB):
        self.db = db

    def create(self, title="新对话"):
        conv_id = datetime.now().strftime("%Y%m%d%H%M%S") + "_" + uuid.uuid4().hex[:6]
        self.db.create_conversation(conv_id, title)
        return conv_id

    def list_sessions(self):
        return self.db.get_conversations()

    def get_history(self, conv_id):
        msgs = self.db.get_messages(conv_id)
        return [{"role": m["role"], "content": m["content"]} for m in msgs]

    def add_message(self, conv_id, role, content):
        return self.db.add_message(conv_id, role, content)

    def delete(self, conv_id):
        self.db.delete_conversation(conv_id)

    def update_title(self, conv_id, title):
        self.db.update_conversation_title(conv_id, title)