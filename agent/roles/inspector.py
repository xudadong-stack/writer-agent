from utils.logger import get_logger

logger = get_logger(__name__)


class Inspector:
    def __init__(self, llm_client, context_manager):
        self.llm = llm_client
        self.cm = context_manager

    def check(self, draft, style_checklist, art_rules=None, character_profiles=None, foreshadow_text=None):
        """返回质检报告，art_rules 为额外艺术规则字典，character_profiles 为角色人设档案"""
        logger.info("质检官开始检查...")
        prompt = self._build_inspection_prompt(draft, style_checklist, art_rules, character_profiles, foreshadow_text)
        messages = [
            {"role": "system", "content": "你是文风质检官，严格但公正。你必须逐项检查，指出具体违规位置并给出修改建议。"},
            {"role": "user", "content": prompt}
        ]
        response = self.llm.call(
            messages,
            role="inspector",
            task="quality_check",
            note="章节质检"
        )
        logger.info("质检完成")
        return response

    def _build_inspection_prompt(self, draft, style_checklist, art_rules=None, character_profiles=None, foreshadow_text=None):
        checklist_text = "\n".join([f"{i+1}. {item}" for i, item in enumerate(style_checklist)])
        art_text = ""
        if art_rules:
            art_text = "\n【额外艺术规则】\n" + "\n".join([f"- {k}: {v}" for k, v in art_rules.items()])

        char_text = ""
        if character_profiles:
            char_lines = []
            for name, data in character_profiles.items():
                traits = "、".join(data.get("traits", []))
                rels = "；".join(f"{r['name']}({r['relation']})" for r in data.get("relationships", []) if r.get("name"))
                char_lines.append(
                    f"【{name}】身份: {data.get('role', '未知')} | 性格: {traits}\n"
                    f"  描述: {data.get('description', '')[:80]}\n"
                    f"  关系: {rels}"
                )
            char_text = "\n\n".join(char_lines)

        prompt = f"""
请基于以下质检清单、艺术规则和角色人设档案，检查下方小说正文。逐项输出"通过"或"违规：<具体位置及理由>"，最后在单独一行给出总体判定，格式严格如下（二选一，不含括号说明）：

总体判定：合格

或

总体判定：需修改（附修改指引）

【质检清单】
{checklist_text}
{art_text}

【角色人设档案（用于检查角色言行是否与人设一致）】
{char_text if char_text else "暂无角色人设档案"}

{foreshadow_text if foreshadow_text else ""}

请在检查时特别注意以下角色一致性要求：
1. 每个角色的言行是否符合其性格特征（traits）和身份（role）？
2. 角色的对话语气、用词是否与身份设定一致？
3. 角色之间的互动关系是否与已有关系描述一致？
4. 若出现角色情绪或态度转变，是否有合理的情节铺垫？

【正文】
{draft}

请严格按格式输出报告，不要遗漏。如发现任何违规，总体判定必须为"需修改"并附修改指引。
"""
        return prompt