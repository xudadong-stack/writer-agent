import json
from tools.base_tool import BaseTool


class EasternPersonNames(BaseTool):
    """东方人名生成"""

    def generate(self, count=5, dynasty="唐", gender="男", style="文雅"):
        prompt = f"""请生成{count}个{dynasty}代{gender}性{style}风格的名字。
每个包含：姓名、字（可选）、号（可选）、含义解释、适合的角色类型。
输出为JSON数组，每个元素包含 name, style_name, alias, meaning, suitable_for 字段。"""
        return self._call_llm("你是古代姓名学大家，深谙五行八字与音韵格律。", prompt, task="eastern_person_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    epn = EasternPersonNames(client)
    print(json.dumps(epn.generate(), ensure_ascii=False, indent=2))
