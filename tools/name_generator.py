import json
from tools.base_tool import BaseTool


class NameGenerator(BaseTool):
    """取名神器 - 智能角色命名"""

    def generate(self, count=5, gender="男", genre="仙侠", style="古典"):
        prompt = f"""请生成{count}个{genre}风格{gender}性角色名，风格：{style}。
每个名字输出格式：
- 姓名
- 含义解释
- 适用场景/角色类型
输出为JSON数组，每个元素包含 name, meaning, scene 字段。"""
        return self._call_llm("你是一位取名大师，精通古今中外各种风格的名字创作。", prompt, task="name_generator")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ng = NameGenerator(client)
    print(json.dumps(ng.generate(), ensure_ascii=False, indent=2))
