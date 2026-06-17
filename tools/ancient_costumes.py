import json
from tools.base_tool import BaseTool


class AncientCostumes(BaseTool):
    """古代服饰生成"""

    def generate(self, count=5, dynasty="唐", gender="女", rank="贵族"):
        prompt = f"""请生成{count}件{dynasty}代{gender}性{rank}服饰。
每件包含：服饰名、材质、颜色/纹样、穿着场合、搭配配件、文化寓意。
输出为JSON数组，每个元素包含 name, material, color_pattern, occasion, accessories, meaning 字段。"""
        return self._call_llm("你是古代服饰研究专家，深谙历代服饰制度与审美。", prompt, task="ancient_costumes")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ac = AncientCostumes(client)
    print(json.dumps(ac.generate(), ensure_ascii=False, indent=2))
