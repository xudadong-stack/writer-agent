import json
from tools.base_tool import BaseTool


class WesternPersonNames(BaseTool):
    """西方人名生成"""

    def generate(self, count=5, gender="男", region="英格兰", era="中世纪"):
        prompt = f"""请生成{count}个{era}{region}{gender}性西方人名。
每个包含：名、姓、昵称、名字含义、适合的角色类型/身份。
输出为JSON数组，每个元素包含 first_name, last_name, nickname, meaning, suitable_for 字段。"""
        return self._call_llm("你是西方姓名学专家，通晓各语系人名的渊源与演变。", prompt, task="western_person_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    wpn = WesternPersonNames(client)
    print(json.dumps(wpn.generate(), ensure_ascii=False, indent=2))
