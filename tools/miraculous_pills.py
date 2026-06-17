import json
from tools.base_tool import BaseTool


class MiraculousPills(BaseTool):
    """灵丹妙药生成"""

    def generate(self, count=5, grade="天阶", category="疗伤"):
        prompt = f"""请生成{count}种{grade}{category}类灵丹妙药。
每种包含：丹药名、品级、外观、功效、炼制材料、服用效果、副作用。
输出为JSON数组，每个元素包含 name, grade, appearance, effect, ingredients, result, side_effect 字段。"""
        return self._call_llm("你是修真界第一炼丹师，精通丹方配伍与药性调和。", prompt, task="miraculous_pills")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    mp = MiraculousPills(client)
    print(json.dumps(mp.generate(), ensure_ascii=False, indent=2))
