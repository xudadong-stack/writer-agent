import json
from tools.base_tool import BaseTool


class DynastyFeatures(BaseTool):
    """朝代特点 - 中国历代王朝特征"""

    def generate(self, dynasty="唐朝", aspects="政治经济文化军事"):
        prompt = f"""请详细描述{dynasty}的{aspects}特征。
每个方面包括：核心特点、代表性事件/人物、对后世影响、适合小说创作的切入点。
输出为JSON对象，键为方面名，值为包含 feature, events, influence, fiction_angle 的对象。"""
        return self._call_llm("你是一位中国古代史专家，对历代典章制度、社会风貌有深入研究。", prompt, task="dynasty_features")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    df = DynastyFeatures(client)
    print(json.dumps(df.generate(), ensure_ascii=False, indent=2))
