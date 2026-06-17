import json
from tools.base_tool import BaseTool


class HistoricalFigures(BaseTool):
    """历史人物 - 各时期历史人物资料"""

    def generate(self, era="唐朝", region="中国", count=5):
        prompt = f"""请提供{region}{era}时期的{count}位著名历史人物。
每个包括：姓名、生卒年、身份/称号、主要事迹、历史评价、可作为小说角色的切入点。
输出为JSON数组，每个元素包含 name, years, title, achievements, assessment, fiction_angle 字段。"""
        return self._call_llm("你是一位历史学家，精通中外历史人物与典故。", prompt, task="historical_figures")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    hf = HistoricalFigures(client)
    print(json.dumps(hf.generate(), ensure_ascii=False, indent=2))
