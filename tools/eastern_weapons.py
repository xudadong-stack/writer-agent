import json
from tools.base_tool import BaseTool


class EasternWeapons(BaseTool):
    """东方武器生成"""

    def generate(self, count=5, category="剑", style="古典"):
        prompt = f"""请生成{count}件{style}风格{category}类东方武器。
每件包含：武器名、外形描述、材质、历史由来、持有者、特殊能力。
输出为JSON数组，每个元素包含 name, appearance, material, history, owner, ability 字段。"""
        return self._call_llm("你是兵器谱的撰写者，对东方兵器了如指掌。", prompt, task="eastern_weapons")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ew = EasternWeapons(client)
    print(json.dumps(ew.generate(), ensure_ascii=False, indent=2))
