import json
from tools.base_tool import BaseTool


class PlotTropes(BaseTool):
    """套路爽点 - 网文套路与爽点素材"""

    def generate(self, genre="玄幻", trope_type="升级", count=5):
        prompt = f"""请提供{count}个{genre}小说中「{trope_type}」类套路/爽点。
每个包括：套路名称、核心逻辑、适用阶段、经典范例。
输出为JSON数组，每个元素包含 name, logic, stage, example 字段。"""
        return self._call_llm("你是一位网文套路分析专家，深谙各类小说的爽点设计与节奏把控。", prompt, task="plot_tropes")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    pt = PlotTropes(client)
    print(json.dumps(pt.generate(), ensure_ascii=False, indent=2))
