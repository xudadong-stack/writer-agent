import json
from tools.base_tool import BaseTool


class SectNames(BaseTool):
    """门派势力生成"""

    def generate(self, count=5, category="正道", style="仙侠"):
        prompt = f"""请生成{count}个{style}风格{category}门派势力。
每个包含：门派名、所在位置、立派宗旨、主要功法、势力范围、代表人物。
输出为JSON数组，每个元素包含 name, location, purpose, techniques, territory, representative 字段。"""
        return self._call_llm("你是修真世界的百晓生，通晓天下宗门势力分布。", prompt, task="sect_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    sn = SectNames(client)
    print(json.dumps(sn.generate(), ensure_ascii=False, indent=2))
