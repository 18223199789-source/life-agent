import os
from agent_core import LifeAgentV2
from storage.user_db import UserDB

class UserAgentManager:
    def __init__(self):
        self._agents = {}
        self.user_db = UserDB()

    def get_agent(self, user_id: int) -> LifeAgentV2:
        # 每次从数据库获取最新配置
        llm_config = self.user_db.get_llm_config(user_id)
        existing = self._agents.get(user_id)
        # 如果 Agent 不存在，或配置已改变，则重新创建
        if existing is None or existing.llm_config != llm_config:
            self._agents[user_id] = LifeAgentV2(user_id, llm_config)
        return self._agents[user_id]

    def invalidate_agent(self, user_id: int):
        if user_id in self._agents:
            del self._agents[user_id]

agent_manager = UserAgentManager()