import json
from tools.base_tool import BaseTool


class CharacterArchetypes(BaseTool):
    """角色人设 - 经典角色原型与设定"""

    def generate(self, archetype_type="主角", genre="仙侠", count=3):
        prompt = f"""请设计{count}个{genre}小说的{archetype_type}人设。
每个包括：角色名、性格特质、背景故事、核心动机、成长弧光、适合的剧情线。
输出为JSON数组，每个元素包含 name, traits, background, motivation, arc, storylines 字段。"""
        return self._call_llm("你是一位资深角色设计师，擅长创造立体鲜活的人物设定。", prompt, task="character_archetypes")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ca = CharacterArchetypes(client)
    print(json.dumps(ca.generate(), ensure_ascii=False, indent=2))
