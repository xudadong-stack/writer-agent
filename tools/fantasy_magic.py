import json
from tools.base_tool import BaseTool


class FantasyMagic(BaseTool):
    """奇幻魔法生成"""

    def generate(self, count=5, school="元素", level="高阶"):
        prompt = f"""请生成{count}个{school}系{level}魔法。
每个包含：魔法名、施法方式、消耗、效果描述、适用场景、咏唱咒文（可选）。
输出为JSON数组，每个元素包含 name, casting, cost, effect, scene, incantation 字段。"""
        return self._call_llm("你是大魔导师，通晓各类魔法的原理与咒语。", prompt, task="fantasy_magic")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    fm = FantasyMagic(client)
    print(json.dumps(fm.generate(), ensure_ascii=False, indent=2))
