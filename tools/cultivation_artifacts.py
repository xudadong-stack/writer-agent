import json
from tools.base_tool import BaseTool


class CultivationArtifacts(BaseTool):
    """修真法宝生成"""

    def generate(self, count=5, grade="灵器", style="东方玄幻"):
        prompt = f"""请生成{count}件{style}风格的{grade}级修真法宝。
每件包含：法宝名、外形描述、品级、功效、来历传说。
输出为JSON数组，每个元素包含 name, appearance, grade, effect, legend 字段。"""
        return self._call_llm("你是修真世界中的炼器宗师，通晓各类法宝的炼制之法。", prompt, task="cultivation_artifacts")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ca = CultivationArtifacts(client)
    print(json.dumps(ca.generate(), ensure_ascii=False, indent=2))
