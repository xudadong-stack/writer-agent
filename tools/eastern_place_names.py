import json
from tools.base_tool import BaseTool


class EasternPlaceNames(BaseTool):
    """东方地名生成"""

    def generate(self, count=5, style="仙侠", region="中原"):
        prompt = f"""请生成{count}个{region}{style}风格的东方地名（山川、城池、洞府等）。
每个包含：地名、类型（山/河/城/谷/洞天等）、命名含义、地理描述、相关传说。
输出为JSON数组，每个元素包含 name, type, meaning, description, legend 字段。"""
        return self._call_llm("你是山水地理名家，通晓东方各地的风土地名。", prompt, task="eastern_place_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    epn = EasternPlaceNames(client)
    print(json.dumps(epn.generate(), ensure_ascii=False, indent=2))
