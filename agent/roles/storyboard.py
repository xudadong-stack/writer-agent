import json
from utils.logger import get_logger

logger = get_logger(__name__)


class Storyboard:
    def __init__(self, llm_client, context_manager):
        self.llm = llm_client
        self.cm = context_manager

    def generate_storyboard(self, chapter_plan, narrative_voice_config, emotional_rules, imagery_network, foreshadow_text=None):
        """生成单章分镜脚本"""
        logger.info("分镜师开始工作...")
        prompt = self._build_storyboard_prompt(chapter_plan, narrative_voice_config, emotional_rules, imagery_network, foreshadow_text)
        messages = [
            {"role": "system", "content": "你是一位资深分镜师，将章节规划转化为可执行的拍摄脚本，注重感官细节、节奏控制和情感潜流。"},
            {"role": "user", "content": prompt}
        ]
        response = self.llm.call(
            messages,
            role="storyboard",
            task="storyboard_generate",
            chapter_id=chapter_plan.get("chapter_id")
        )
        logger.info("分镜脚本生成完成")
        return response  # 保持为文本，便于 Writer 理解

    def _build_storyboard_prompt(self, plan, voice_cfg, emotion_rules, imagery_network, foreshadow_text=None):
        pov = plan.get("pov", "未知")
        voice_shift = voice_cfg.get("character_voice_shifts", {}).get(pov, "无特殊偏移")
        base_voice = voice_cfg.get("base_voice", "克制冷静")
        double_emotion_required = emotion_rules.get("rules", {}).get("冲突场景强制双重情感", False)
        images_available = list(imagery_network.get("core_images", {}).keys()) if imagery_network else []

        prompt = f"""
请将以下章节规划转化为详细分镜脚本。

【章节规划】
{json.dumps(plan, ensure_ascii=False, indent=2)}

【叙事声音配置】
- 基础口吻：{base_voice}
- 当前视角（{pov}）的声音特征：{voice_shift}
- 不可靠叙述：如已标注叙事偏见，请在分镜中明确体现

【情感复调规则】
- 冲突场景必须包含双重情感（{double_emotion_required}），并通过矛盾微动作暗示。

【可用的核心意象】
{", ".join(images_available) if images_available else "无预设意象，可自由创造"}

{foreshadow_text if foreshadow_text else ""}

请生成一个分镜脚本，包含以下部分：
1. **场景划分**：将本章拆分为若干场景（1-N），每个场景标明环境、时间、人物。
2. **感官焦点**：每个场景明确指出 2-3 种感官描写（光影、温度、声音、气味等）及关键细节。
3. **动作与节拍**：每个场景的核心动作序列，指出情绪转折点（节拍）。
4. **对话提示**：仅给出对话的关键意图和潜台词，不写完整对话。
5. **意象运用**：在适当场景中插入意象描写，并说明其在本章的含义（如“雪”在本章是“记忆的寒冷”）。
6. **留白与沉默**：标注至少一处有意义的沉默或动作留白，让读者自行填充。
7. **结尾画面**：章节最后一个镜头，需与下一章的钩子衔接。

请用自然语言详细描述，不必是 JSON，但要结构清晰，便于执笔者直接使用。
"""
        return prompt