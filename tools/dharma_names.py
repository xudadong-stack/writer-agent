import json
from tools.base_tool import BaseTool


class DharmaNames(BaseTool):
    """法号尊称生成"""

    def generate(self, count=5, category="僧", style="禅宗"):
        prompt = f"""请生成{count}个{style}{category}人的法号/尊称。
每个包含：法号、法号含义、适用人物类型、所属宗门/流派、辈分。
输出为JSON数组，每个元素包含 name, meaning, suitable_for, sect, generation 字段。"""
        return self._call_llm("你是佛门高僧，通晓各宗派法号制度与辈分排列。", prompt, task="dharma_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    dn = DharmaNames(client)
    print(json.dumps(dn.generate(), ensure_ascii=False, indent=2))
