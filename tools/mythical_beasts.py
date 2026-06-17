import json
from tools.base_tool import BaseTool


class MythicalBeasts(BaseTool):
    """仙禽异兽生成"""

    def generate(self, count=5, grade="神兽", habitat="昆仑"):
        prompt = f"""请生成{count}种栖息于{habitat}的{grade}级仙禽异兽。
每种包含：名称、外形描述、习性、天赋能力、相关传说、可获取的素材/内丹效果。
输出为JSON数组，每个元素包含 name, appearance, habits, ability, legend, drops 字段。"""
        return self._call_llm("你是《山海经》的现代传人，通晓天下异兽。", prompt, task="mythical_beasts")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    mb = MythicalBeasts(client)
    print(json.dumps(mb.generate(), ensure_ascii=False, indent=2))
