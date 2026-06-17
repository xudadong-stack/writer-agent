import json
from tools.base_tool import BaseTool


class WesternPlaceNames(BaseTool):
    """西方地名生成"""

    def generate(self, count=5, style="中世纪", terrain="王国"):
        prompt = f"""请生成{count}个{style}风格的西方{terrain}地名。
每个包含：地名、类型（王国/城堡/森林/河流等）、命名渊源、地理描述、相关历史事件。
输出为JSON数组，每个元素包含 name, type, origin, description, history 字段。"""
        return self._call_llm("你是西方奇幻地理学家，通晓大陆上每一寸土地的名称与历史。", prompt, task="western_place_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    wpn = WesternPlaceNames(client)
    print(json.dumps(wpn.generate(), ensure_ascii=False, indent=2))
