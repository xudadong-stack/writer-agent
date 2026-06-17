import json
from tools.base_tool import BaseTool


class WesternWeapons(BaseTool):
    """西方武器生成"""

    def generate(self, count=5, category="剑", style="中世纪"):
        prompt = f"""请生成{count}件{style}风格{category}类西方武器。
每件包含：武器名、外形描述、材质、历史传说、拥有者、特殊属性。
输出为JSON数组，每个元素包含 name, appearance, material, legend, owner, attribute 字段。"""
        return self._call_llm("你是西部大陆的武器大师，通晓各类西方兵器的历史与传说。", prompt, task="western_weapons")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ww = WesternWeapons(client)
    print(json.dumps(ww.generate(), ensure_ascii=False, indent=2))
