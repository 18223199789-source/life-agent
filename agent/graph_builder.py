import networkx as nx
import json
import logging

logger = logging.getLogger(__name__)

class GraphBuilder:
    def __init__(self, path="graph.json"):
        self.graph = nx.Graph()
        self.path = path
        self.load()

    def add_entities(self, event_id, entities: list):
        for ent in entities:
            if isinstance(ent, str):
                name = ent.strip()
                if not name:
                    continue
                etype = "person"
                node_id = f"{etype}:{name}"
                if not self.graph.has_node(node_id):
                    self.graph.add_node(node_id, type=etype, name=name)
            elif isinstance(ent, dict):
                etype = ent.get('type', 'person')
                name = ent.get('name', '')
                if not name:
                    continue
                node_id = f"{etype}:{name}"
                if not self.graph.has_node(node_id):
                    self.graph.add_node(node_id, type=etype, name=name)
            else:
                continue
            self.graph.add_edge(f"event:{event_id}", node_id, relation='involves')
        self.save()

    def remove_event(self, event_id):
        """移除事件节点及其关联（如果实体成为孤立节点可选择性删除）"""
        node = f"event:{event_id}"
        if self.graph.has_node(node):
            self.graph.remove_node(node)
            self.save()
        else:
            logger.warning(f"Event node {node} not found in graph")

    def get_context_for_event(self, event_id):
        node = f"event:{event_id}"
        if not self.graph.has_node(node):
            return []
        neighbors = list(self.graph.neighbors(node))
        context = []
        for n in neighbors:
            ntype = self.graph.nodes[n].get('type')
            if ntype != 'event':
                events = [nbr for nbr in self.graph.neighbors(n) if nbr.startswith('event:')]
                context.append({
                    'entity': n,
                    'related_events': events
                })
        return context

    def save(self):
        data = nx.node_link_data(self.graph)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load(self):
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.graph = nx.node_link_graph(data)
        except (FileNotFoundError, json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Graph load failed ({e}), starting with empty graph")
            self.graph = nx.Graph()
            self.save()
        except Exception as e:
            logger.error(f"Unexpected error loading graph: {e}")
            self.graph = nx.Graph()
            self.save()