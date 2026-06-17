import json
from tools.base_tool import BaseTool


class CommonDescriptions(BaseTool):
    """常用描写 - 按场景分类的描写素材库"""

    def generate(self, category="环境", sub_category="雨景", count=5):
        prompt = f"""请提供{count}条「{category} - {sub_category}」的常用描写。
每条包括：描写句、适用氛围、关键词。
输出为JSON数组，每个元素包含 sentence, mood, keywords 字段。"""
        return self._call_llm("你是一位写作素材专家，擅长整理各类场景的经典描写句式。", prompt, task="common_descriptions")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    cd = CommonDescriptions(client)
    print(json.dumps(cd.generate(), ensure_ascii=False, indent=2))
