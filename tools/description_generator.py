import json
from tools.base_tool import BaseTool


class DescriptionGenerator(BaseTool):
    """描写神器 - 场景/情感/动作描写生成"""

    def generate(self, scene_type="战斗", style="写实", elements=""):
        prompt = f"""请创作一段{style}风格的{scene_type}描写。
{elements if elements else ''}
要求：语言生动，画面感强，融入五感描写（视觉/听觉/嗅觉/触觉/味觉）。
输出为JSON：{{"description": "...", "keywords": [...], "mood": "..."}}"""
        return self._call_llm("你是一位文学描写大师，擅长用文字构建画面和氛围。", prompt, task="description_generator")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    dg = DescriptionGenerator(client)
    print(json.dumps(dg.generate(), ensure_ascii=False, indent=2))
