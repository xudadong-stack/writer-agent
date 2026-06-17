import json

class ContextManager:
    def __init__(self, memory, style_manager):
        self.memory = memory
        self.style_mgr = style_manager

    def assemble_writer_context(self, chapter_plan, storyboard, prev_chapter_end="", character_profiles=None):
        rules = self.style_mgr.get_rules_text()
        examples = self.style_mgr.get_few_shot_examples()
        character_states = self.memory.get_character_states()
        prev_text = prev_chapter_end[-300:] if prev_chapter_end else ""

        # 未解伏笔
        unresolved = self.memory.get_unresolved_foreshadowing()
        foreshadow_text = ""
        if unresolved:
            foreshadow_lines = []
            for fid, fdata in unresolved.items():
                foreshadow_lines.append(
                    f"  · #{fid} 伏笔：{fdata.get('hint', '')}（埋设于第{fdata.get('source_chapter', '?')}章，"
                    f"预期揭晓于第{fdata.get('target_chapter', '?')}章）"
                )
            foreshadow_text = (
                "\n【未揭晓伏笔清单（写作时请考虑揭晓或呼应）】\n"
                + "\n".join(foreshadow_lines)
            )

        profiles_text = ""
        if character_profiles:
            profiles_lines = []
            for name, data in character_profiles.items():
                traits = "、".join(data.get("traits", []))
                rels = "；".join(f"{r['name']}({r['relation']})" for r in data.get("relationships", []) if r.get("name"))
                aliases = "、".join(data.get("aliases", []))
                star = "★" if data.get("isMain") else " "
                header = f"{star}【{name}】"
                if aliases:
                    header += f"（{aliases}）"
                lines = [header]
                if data.get("title"):
                    lines.append(f"  头衔: {data['title']}")
                if data.get("role"):
                    lines.append(f"  身份: {data['role']}")
                if data.get("group"):
                    lines.append(f"  分组: {data['group']}")
                lines.append(f"  性格: {traits if traits else '待发掘'}")
                if data.get("appearance"):
                    lines.append(f"  外貌: {data['appearance']}")
                if data.get("background"):
                    lines.append(f"  背景: {data['background'][:120]}")
                if data.get("description"):
                    lines.append(f"  描述: {data['description'][:150]}")
                if rels:
                    lines.append(f"  关系: {rels}")
                profiles_lines.append("\n".join(lines))
            profiles_text = "\n\n".join(profiles_lines)

        context = f"""
【写作规则】
{rules}

【参考示例】
{examples}

【人物人设档案】
{profiles_text if profiles_text else "暂无详细人设"}

【人物当前状态】
{json.dumps(character_states, ensure_ascii=False)}
{foreshadow_text}

【前章结尾片段】
{prev_text}

【分镜脚本】
{storyboard}
"""
        return context
    
    def assemble_inspector_context(self, draft, character_profiles=None):
        checklist = self.style_mgr.get_inspection_checklist()
        profiles_text = ""
        if character_profiles:
            profiles_lines = []
            for name, data in character_profiles.items():
                traits = "、".join(data.get("traits", []))
                rels = "；".join(f"{r['name']}({r['relation']})" for r in data.get("relationships", []) if r.get("name"))
                star = "★" if data.get("isMain") else " "
                lines = [f"{star}【{name}】"]
                if data.get("title"):
                    lines.append(f"  头衔: {data['title']}")
                if data.get("role"):
                    lines.append(f"  身份: {data['role']}")
                lines.append(f"  性格: {traits if traits else '待发掘'}")
                if data.get("appearance"):
                    lines.append(f"  外貌: {data['appearance'][:80]}")
                if data.get("description"):
                    lines.append(f"  描述: {data['description'][:100]}")
                if rels:
                    lines.append(f"  关系: {rels}")
                profiles_lines.append("\n".join(lines))
            profiles_text = "\n".join(profiles_lines)
        return f"质检清单：\n" + "\n".join(f"{i+1}. {item}" for i, item in enumerate(checklist)) + f"\n\n【角色人设档案（用于角色一致性检查）】\n{profiles_text if profiles_text else '暂无详细人设'}\n\n待检查文本：\n{draft}"