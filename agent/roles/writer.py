from utils.logger import get_logger

logger = get_logger(__name__)


class Writer:
    def __init__(self, llm_client, context_manager):
        self.llm = llm_client
        self.cm = context_manager
    
    def write_chapter(self, storyboard, chapter_plan, prev_end="", character_profiles=None):
        logger.info("执笔者开始撰写正文...")
        context = self.cm.assemble_writer_context(chapter_plan, storyboard, prev_end, character_profiles)
        messages = [
            {"role": "system", "content": "你是执笔者，严格按照规则和分镜脚本撰写小说正文。"},
            {"role": "user", "content": f"请根据以下上下文撰写章节：\n{context}"}
        ]
        draft = self.llm.call(messages, role="writer", task="chapter_write", 
                              chapter_id=chapter_plan.get("id"))
        logger.info("正文撰写完成")
        return draft

    def revise(self, draft: str, report: str) -> str:
        """根据质检报告修改草稿"""
        logger.info("执笔者开始修改正文...")
        rules = self.cm.style_mgr.get_rules_text()
        messages = [
            {"role": "system", "content": "你是文字修改专家。根据质检报告修改下方正文，保留原文核心情节和结构，仅修正不符合风格规则的部分。直接输出修改后的全文。"},
            {"role": "user", "content": f"【写作规则】\n{rules}\n\n【质检报告】\n{report}\n\n【正文】\n{draft}"}
        ]
        revised = self.llm.call(messages, role="writer", task="chapter_revise")
        logger.info("正文修改完成")
        return revised

    def revise_paragraph(self, context_text: str, target_idx: int, instruction: str) -> str:
        """修改指定段落"""
        logger.info("执笔者开始修改指定段落...")
        paragraphs = context_text.split('\n\n')
        target = paragraphs[target_idx] if target_idx < len(paragraphs) else ""
        messages = [
            {"role": "system", "content": "你是文字修改专家。根据用户指令修改指定段落，保持上下文风格一致。仅输出修改后的段落本体。"},
            {"role": "user", "content": f"【上下文】\n{context_text}\n\n【目标段落】\n{target}\n\n【修改指令】\n{instruction}"}
        ]
        revised = self.llm.call(messages, role="writer", task="paragraph_revise")
        logger.info("段落修改完成")
        return revised