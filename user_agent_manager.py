import os
from agent_core import LifeAgentV2
from storage.user_db import UserDB

class UserAgentManager:
    def __init__(self):
        self._agents = {}
        self.user_db = UserDB()

    def get_agent(self, user_id: int) -> LifeAgentV2:
        llm_config = self.user_db.get_llm_config(user_id)
        profile_data = self.user_db.get_profile(user_id)
        existing = self._agents.get(user_id)
        if existing is None or existing.llm_config != llm_config:
            self._agents[user_id] = LifeAgentV2(user_id, llm_config, profile_data)
        return self._agents[user_id]

    def invalidate_agent(self, user_id: int):
        if user_id in self._agents:
            del self._agents[user_id]

agent_manager = UserAgentManager()