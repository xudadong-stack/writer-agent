import json
from utils.logger import get_logger

logger = get_logger(__name__)


class Planner:
    def __init__(self, llm_client, context_manager):
        self.llm = llm_client
        self.cm = context_manager

    def generate_volume_plan(self, summaries, character_states, theme_config, imagery_network, num_chapters=5, character_profiles=None, novel_blueprint=None, volume_core=None):
        """生成长达 num_chapters 的章节规划（通常每卷开始前调用）"""
        logger.info("规划师开始生成章节规划...")
        prompt = self._build_planning_prompt(summaries, character_states, theme_config, imagery_network, num_chapters, character_profiles, novel_blueprint, volume_core)
        messages = [
            {"role": "system", "content": "你是一位长篇小说规划师，擅长设计章节结构、掌控叙事节奏、呼应主题与意象。"},
            {"role": "user", "content": prompt}
        ]
        response = self.llm.call(
            messages,
            role="planner",
            task="volume_plan",
            note="生成多章规划"
        )
        logger.info("章节规划生成完成")
        return self._parse_plan(response)

    def _build_planning_prompt(self, summaries, character_states, theme_config, imagery_network, num_chapters, character_profiles=None, novel_blueprint=None, volume_core=None):
        # 组装上下文，极简输入，仅用梗概和状态卡
        summaries_text = json.dumps(summaries, ensure_ascii=False) if summaries else "暂无已写章节"
        states_text = json.dumps(character_states, ensure_ascii=False) if character_states else "暂无角色状态"
        themes = theme_config.get("primary_themes", []) if theme_config else []
        images = list(imagery_network.get("core_images", {}).keys()) if imagery_network else []

        profiles_text = ""
        if character_profiles:
            profiles_lines = []
            for name, data in character_profiles.items():
                traits = "、".join(data.get("traits", [])) if data.get("traits") else "待发展"
                rels = "；".join(f"{r['name']}({r['relation']})" for r in data.get("relationships", []) if r.get("name"))
                profiles_lines.append(
                    f"【{name}】身份: {data.get('role', '未知')} | 性格: {traits}\n"
                    f"  描述: {data.get('description', '')[:100]}\n"
                    f"  关系: {rels if rels else '暂无'}"
                )
            profiles_text = "\n\n".join(profiles_lines)

        # 小说核心设定
        blueprint_text = ""
        if novel_blueprint:
            parts = []
            if novel_blueprint.get("five_questions"):
                parts.append(f"五个追问：{'、'.join(novel_blueprint['five_questions'])}")
            if novel_blueprint.get("seven_lines"):
                lines_desc = "；".join(f"{l['name']}（{l['description']}）" for l in novel_blueprint["seven_lines"])
                parts.append(f"七条并行线：{lines_desc}")
            if novel_blueprint.get("ten_volumes"):
                vol_desc = " → ".join(f"{v['name']}({v['chapter_range']})" for v in novel_blueprint["ten_volumes"])
                parts.append(f"十卷结构：{vol_desc}")
            if novel_blueprint.get("character_dynamics"):
                cd = novel_blueprint["character_dynamics"]
                parts.append(f"李世民：{cd.get('li_shimin_role', '')}")
                parts.append(f"李泰：{cd.get('li_tai_role', '')}")
                if cd.get("only_antagonist"):
                    parts.append(f"唯一反派：{cd['only_antagonist']}")
            if novel_blueprint.get("ending_philosophy"):
                parts.append(f"结局哲学：{novel_blueprint['ending_philosophy']}")
            if novel_blueprint.get("creation_principles"):
                parts.append("创作原则：" + "；".join(novel_blueprint["creation_principles"]))
            blueprint_text = "\n".join(parts)

        # 当前卷核心梗概
        volume_text = ""
        if volume_core:
            parts = []
            if volume_core.get("core_summary"):
                parts.append(f"卷核心主题：{volume_core['core_summary']}")
            if volume_core.get("time_span"):
                parts.append(f"时间跨度：{volume_core['time_span']}")
            if volume_core.get("age_range"):
                parts.append(f"主角年龄：{volume_core['age_range']}")
            if volume_core.get("long_term_plan"):
                ltp = "；".join(f"第{i+1}年：{v}" for i, (k, v) in enumerate(volume_core['long_term_plan'].items()))
                parts.append(f"长期进程：{ltp}")
            if volume_core.get("key_arcs"):
                parts.append("关键故事线：\n" + "\n".join(f"  - {a}" for a in volume_core["key_arcs"]))
            if volume_core.get("writing_style_commands"):
                parts.append("写作风格指令：\n" + "\n".join(f"  - {c}" for c in volume_core["writing_style_commands"]))
            if volume_core.get("prohibitions"):
                parts.append("禁令：\n" + "\n".join(f"  - {p}" for p in volume_core["prohibitions"]))
            volume_text = "\n".join(parts)

        prompt = f"""
当前已完成章节梗概（按 ID）：
{summaries_text}

角色人设档案（规划时需考虑角色的性格和成长弧光）：
{profiles_text if profiles_text else "暂无详细角色人设"}

主要人物当前状态：
{states_text}

核心主题（每章需尽量回应至少一个）：
{", ".join(themes) if themes else "待定"}

核心意象（新章可规划含义演进）：
{", ".join(images) if images else "无"}

{"【小说全局核心设定】" if blueprint_text else ""}
{blueprint_text}

{"【当前卷核心梗概】" if volume_text else ""}
{volume_text}

请为接下来的 {num_chapters} 章生成规划。每章需包含：
- chapter_id（从现有最大ID+1开始）
- title（暂定章节名）
- core_event（一句话核心事件）
- pov（主要视角人物）
- mood（情绪基调，如“压抑中暗藏希望”）
- theme_response（如何回应核心主题）
- imagery_usage（可选：如何使用或演化某个核心意象）
- hook（结尾悬念或期待）
- notes（可选：需注意的伏笔、情感复调机会等）

输出为严格 JSON 数组，格式：
[
  {{
    "chapter_id": ...,
    "title": "...",
    "core_event": "...",
    "pov": "...",
    "mood": "...",
    "theme_response": "...",
    "imagery_usage": "...",
    "hook": "...",
    "notes": "..."
  }},
  ...
]
仅输出 JSON，不添加解释。
"""
        return prompt

    def _parse_plan(self, response):
        try:
            # 尝试清理可能的代码块标记
            if "```" in response:
                json_str = response.split("```")[1]
                if json_str.startswith("json"):
                    json_str = json_str[4:]
            else:
                json_str = response
            plan = json.loads(json_str)
            return plan
        except json.JSONDecodeError:
            # 简单回退：返回原始文本，由用户自行处理
            return {"error": "规划解析失败", "raw": response}