import json
from tools.base_tool import BaseTool


class NaturalTreasures(BaseTool):
    """天材地宝生成"""

    def generate(self, count=5, grade="仙品", category="灵植"):
        prompt = f"""请生成{count}种{grade}{category}类天材地宝。
每种包含：名称、外形描述、生长环境、采集难度、功效用途、炼化方法。
输出为JSON数组，每个元素包含 name, appearance, environment, difficulty, effect, refinement 字段。"""
        return self._call_llm("你是天地灵物的鉴赏家，通晓各类天材地宝的产地与功效。", prompt, task="natural_treasures")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    nt = NaturalTreasures(client)
    print(json.dumps(nt.generate(), ensure_ascii=False, indent=2))
