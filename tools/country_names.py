import json
from tools.base_tool import BaseTool


class CountryNames(BaseTool):
    """国家名称生成"""

    def generate(self, count=5, style="东方奇幻", inspiration="先秦"):
        prompt = f"""请生成{count}个{style}风格的国家名，灵感来源于{inspiration}时代。
每个包含：国名、国名含义、地理特征、政治体制、文化特色、首都名称。
输出为JSON数组，每个元素包含 name, meaning, geography, government, culture, capital 字段。"""
        return self._call_llm("你是世界构建师，擅长为奇幻世界设计合理的国度。", prompt, task="country_names")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    cn = CountryNames(client)
    print(json.dumps(cn.generate(), ensure_ascii=False, indent=2))
