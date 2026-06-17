import json
from tools.base_tool import BaseTool


class AcrosticPoem(BaseTool):
    """藏头诗歌生成"""

    def generate(self, headline="", count=1, style="七言", theme=""):
        prompt = f"""请创作{count}首{style}藏头诗。
主题：{theme if theme else '自由'}
藏头字：{headline if headline else '请自行设定一个有意义的藏头'}
每首诗包含：藏头字、诗歌正文、诗意解析、适用场景。
输出为JSON数组，每个元素包含 headline, poem, analysis, scene 字段。"""
        return self._call_llm("你是唐宋诗词大家，精通格律韵脚，擅长藏头诗创作。", prompt, task="acrostic_poem")


if __name__ == "__main__":
    from agent.core import LLMClient
    from config.config import Config
    cfg = Config()
    client = LLMClient(cfg)
    ap = AcrosticPoem(client)
    print(json.dumps(ap.generate(headline="天下无双"), ensure_ascii=False, indent=2))
