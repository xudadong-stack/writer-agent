from utils.logger import get_logger

logger = get_logger(__name__)


class Summarizer:
    def __init__(self, llm_client, context_manager):
        self.llm = llm_client
        self.cm = context_manager

    def generate_summary_and_prompt(self, chapter_content, chapter_title=""):
        """返回 {'summary': ..., 'image_prompt': ...}"""
        logger.info("编辑开始生成章节梗概...")
        prompt = self._build_summary_prompt(chapter_content, chapter_title)
        messages = [
            {"role": "system", "content": "你是一位专业的文学编辑，擅长提炼故事核心并用简洁优美的语言概括。"},
            {"role": "user", "content": prompt}
        ]
        response = self.llm.call(
            messages,
            role="summarizer",
            task="chapter_summary",
            note="梗概与图像提示生成"
        )
        # 解析 response，期望格式：
        # SUMMARY: ... 
        # IMAGE_PROMPT: ...
        summary, image_prompt = self._parse_response(response)
        logger.info("章节梗概生成完成")
        return {"summary": summary, "image_prompt": image_prompt}

    def _build_summary_prompt(self, content, title):
        return f"""
请阅读以下小说章节（标题：{title}），完成两项任务：

1. **一句话梗概**：用 1-2 句话概括本章核心事件，语言风格需与小说文风一致（若小说为古风，梗概也应用精炼文白）。以 "SUMMARY: " 开头。
2. **图像生成提示词**：为本章创作一段用于 AI 绘图的英文或中文提示词，要求：
   - 捕捉本章最具代表性的场景或意象
   - 包含视觉细节：光线、色彩、氛围、角色动作
   - 适合生成古风/历史小说插画
   以 "IMAGE_PROMPT: " 开头。

章节内容：
{content[:3000]}  # 限制输入长度，避免超token
"""
    
    def _parse_response(self, text):
        summary = ""
        image_prompt = ""
        for line in text.split('\n'):
            if line.startswith("SUMMARY:"):
                summary = line.replace("SUMMARY:", "").strip()
            elif line.startswith("IMAGE_PROMPT:"):
                image_prompt = line.replace("IMAGE_PROMPT:", "").strip()
        return summary, image_prompt