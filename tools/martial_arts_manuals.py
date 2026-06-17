import json
from tools.base_tool import BaseTool


class MartialArtsManuals(BaseTool):
    """武功秘籍生成"""

    def generate(self, count=5, style="内功", grade="绝世"):
        prompt = f"""请生成{count}部{grade}级{style}类武功秘籍。
每部包含：秘籍名、功法类型、修炼要求、核心招式/心法、最高境界、适合角色。
输出为JSON数组，每个元素包含 name, type, requirement, core_technique, peak_realm, suitable_for 字段。"""
        return self._call_llm("你是武林至尊，通晓天下武功，自创无数绝世功法。", prompt, task="martial_arts_manuals")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    mm = MartialArtsManuals(client)
    print(json.dumps(mm.generate(), ensure_ascii=False, indent=2))
