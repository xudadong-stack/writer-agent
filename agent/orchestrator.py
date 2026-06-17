import json
import os
import tempfile
import shutil
import threading
from pathlib import Path
from datetime import datetime

from .roles.planner import Planner
from .roles.storyboard import Storyboard
from .roles.writer import Writer
from .roles.inspector import Inspector
from .roles.summarizer import Summarizer
from .project_manager import ProjectManifest
from utils.logger import get_logger


class CancelledError(Exception):
    """Raised when the user cancels an operation."""
    pass

logger = get_logger(__name__)


class NovelSession:
    def __init__(self, project_path, style_manager, memory, cancel_event=None):
        self.project_path = Path(project_path)
        self.style_mgr = style_manager
        self.memory = memory
        
        # 加载项目清单，并用它恢复风格
        self.manifest = ProjectManifest(project_path)
        self.manifest.restore_style(self.style_mgr)

        from agent.core import LLMClient
        self.llm = LLMClient(memory)

        from agent.context_manager import ContextManager
        self.cm = ContextManager(memory, style_manager)

        self.planner = Planner(self.llm, self.cm)
        self.storyboard = Storyboard(self.llm, self.cm)
        self.writer = Writer(self.llm, self.cm)
        self.inspector = Inspector(self.llm, self.cm)
        self.summarizer = Summarizer(self.llm, self.cm)

        self.current_volume = 1
        self.current_chapter = 1

        # 取消事件
        self._cancel_event = cancel_event or threading.Event()
        self._check_counter = 0

    def _check_cancel(self, msg=None):
        """检查是否收到取消信号，若收到则抛出 CancelledError。"""
        self._check_counter += 1
        if self._check_counter % 20 == 0 and self._cancel_event.is_set():
            raise CancelledError(msg or "操作已取消")

    def set_cancel_event(self, event):
        self._cancel_event = event

    @property
    def cancel_event(self):
        return self._cancel_event

    # ==================== 宏观规划 ====================

    def plan_volume(self, num_chapters=5):
        logger.info(f"开始规划接下来 {num_chapters} 章...")
        summaries = self.memory.get_all_summaries()
        character_states = self.memory.get_character_states()
        character_profiles = self._load_character_profiles()
        creative_core = self._load_creative_core()

        theme_config = creative_core.get("theme_gravity", {})
        imagery_network = creative_core.get("imagery_network", {})
        novel_blueprint = creative_core.get("novel_blueprint", {})

        # 加载当前卷的卷核心梗概
        volume_core = None
        volume_file = self.project_path / "volumes" / f"volume_{self.current_volume:02d}.json"
        if volume_file.exists():
            try:
                with open(volume_file, 'r', encoding='utf-8') as f:
                    vol_data = json.load(f)
                volume_core = {
                    "core_summary": vol_data.get("core_summary", ""),
                    "time_span": vol_data.get("time_span", ""),
                    "age_range": vol_data.get("age_range", ""),
                    "total_chapters": vol_data.get("total_chapters", 0),
                    "long_term_plan": vol_data.get("long_term_plan", {}),
                    "key_arcs": vol_data.get("key_arcs", []),
                    "writing_style_commands": vol_data.get("writing_style_commands", []),
                    "prohibitions": vol_data.get("prohibitions", []),
                }
            except Exception:
                pass

        plan = self.planner.generate_volume_plan(
            summaries=summaries,
            character_states=character_states,
            character_profiles=character_profiles,
            theme_config=theme_config,
            imagery_network=imagery_network,
            num_chapters=num_chapters,
            novel_blueprint=novel_blueprint,
            volume_core=volume_core
        )

        if isinstance(plan, dict) and "error" in plan:
            logger.error(f"规划失败: {plan['raw']}")
            return None

        logger.info(f"规划生成完毕，共 {len(plan)} 章")
        return plan

    def plan_outline(self, num_chapters=5):
        """生成大纲并返回，供 GUI 进行交互式修改。"""
        plan = self.plan_volume(num_chapters)
        if not plan:
            return None
        if isinstance(plan, dict) and "error" in plan:
            return plan
        # 为每章补充初始状态
        for ch in plan:
            ch.setdefault("notes", "")
            ch.setdefault("theme_response", "")
            ch.setdefault("imagery_usage", "")
        return plan

    def modify_outline_chapter(self, outline, chapter_idx, field, new_value):
        """修改大纲中指定章节的指定字段。"""
        if 0 <= chapter_idx < len(outline):
            outline[chapter_idx][field] = new_value
            return True
        return False

    def write_all_chapters(self, outline):
        """根据已确认的大纲，依次创作所有章节。返回完成的章节列表。"""
        completed = []
        for ch in outline:
            self._check_cancel(f"创作第{ch['chapter_id']}章时取消")
            result = self.create_chapter(ch)
            if result is None:
                break
            completed.append(result)
            self._check_cancel()
        return completed

    # ==================== 单章创作流水线（含精细交互） ====================

    def create_chapter(self, chapter_plan):
        self._check_cancel()
        ch_id = chapter_plan.get("chapter_id", self.current_chapter)
        ch_title = chapter_plan.get("title", f"第{ch_id}章")
        logger.info(f"===== 开始创作第{ch_id}章：{ch_title} =====")

        creative_core = self._load_creative_core()
        character_profiles = self._load_character_profiles()
        voice_config = creative_core.get("narrative_voice", {})
        emotion_rules = creative_core.get("emotional_polyphony", {})
        imagery_network = creative_core.get("imagery_network", {})

        # ---- 步骤1：分镜循环 ----
        storyboard = None
        while True:
            self._check_cancel(f"第{ch_id}章分镜阶段已取消")
            logger.info("生成分镜脚本...")
            storyboard = self.storyboard.generate_storyboard(
                chapter_plan=chapter_plan,
                narrative_voice_config=voice_config,
                emotional_rules=emotion_rules,
                imagery_network=imagery_network,
                foreshadow_text=self._build_foreshadow_context(ch_id)
            )
            self._display("分镜脚本", storyboard)
            choice = self._menu(
                "分镜操作",
                ["确认并继续", "重新生成分镜", "修改分镜指令", "跳过本章（退出）"]
            )
            if choice == 1:
                break
            elif choice == 2:
                continue
            elif choice == 3:
                logger.info("等待用户输入分镜修改指令...")
                new_instruction = input("请输入修改指令（将传递给分镜师）: ")
                # 简单实现：将新指令追加到原有指令中
                chapter_plan['notes'] = chapter_plan.get('notes', '') + f"\n用户修改要求: {new_instruction}"
                continue
            else:
                logger.info("用户取消分镜，退出本章创作")
                return None

        # ---- 步骤2：写作与初稿确认 ----
        draft = None
        while True:
            self._check_cancel(f"第{ch_id}章写作阶段已取消")
            logger.info("撰写正文中...")
            prev_end = self.memory.get_previous_chapter_end()
            draft = self.writer.write_chapter(
                storyboard=storyboard,
                chapter_plan=chapter_plan,
                prev_end=prev_end,
                character_profiles=character_profiles
            )
            self._display("初稿", draft)
            choice = self._menu(
                "初稿操作",
                ["继续质检", "局部修改（指定段落）", "重新撰写全章", "查看分镜", "保存草稿并退出"]
            )
            if choice == 1:
                break
            elif choice == 2:
                draft = self._paragraph_revise_loop(draft)
                self._display("修改后全文", draft)
                # 继续循环，用户可再次选择操作
            elif choice == 3:
                continue
            elif choice == 4:
                self._display("分镜脚本", storyboard)
                # 再次循环
            else:
                # 保存草稿（不质检，直接保存）
                self._save_chapter(ch_id, ch_title, draft, "草稿", "")
                logger.info("草稿已保存")
                return None

        # ---- 步骤3：质检与修改循环 ----
        style_checklist = self.style_mgr.get_inspection_checklist()
        art_rules = self._build_art_rules(creative_core)

        max_modify_rounds = 3
        for i in range(max_modify_rounds):
            self._check_cancel(f"第{ch_id}章质检阶段已取消")
            logger.info("质量检查中...")
            report = self.inspector.check(draft, style_checklist, art_rules, character_profiles=character_profiles,
                                           foreshadow_text=self._build_foreshadow_context(ch_id))
            self._display("质检报告", report)

            if "合格" in report and "不合格" not in report and "需修改" not in report:
                logger.info("质检通过")
                break

            # 未通过时提供操作选择
            choice = self._menu(
                f"质检未通过（第{i+1}次修改）",
                ["自动修改（整章）", "局部修改（指定段落）", "手动输入修改指令", "忽略质检继续", "重新生成全章"]
            )
            if choice == 1:
                draft = self.writer.revise(draft, report)
            elif choice == 2:
                draft = self._paragraph_revise_loop(draft)
            elif choice == 3:
                logger.info("等待用户输入修改要求...")
                custom_fix = input("请输入修改要求: ")
                draft = self.writer.revise(draft, f"{report}\n用户补充要求: {custom_fix}")
            elif choice == 4:
                logger.warning("用户选择忽略质检警告")
                break
            else:  # 重新生成全章
                logger.info("重新撰写全章...")
                draft = self.writer.write_chapter(
                    storyboard=storyboard,
                    chapter_plan=chapter_plan,
                    prev_end=prev_end,
                    character_profiles=character_profiles
                )
        else:
            logger.warning("多次修改仍未完全合格，请人工介入")

        # ---- 步骤4：梗概与保存 ----
        result = self.summarizer.generate_summary_and_prompt(draft, ch_title)
        summary = result.get("summary", "")
        image_prompt = result.get("image_prompt", "")

        # 自动揭晓指向本章的伏笔
        resolved_count = self.memory.auto_resolve_foreshadowing(ch_id)
        if resolved_count:
            logger.info(f"第{ch_id}章自动揭晓了 {resolved_count} 个伏笔")

        # 提取 plan 中的 hook 作为伏笔
        hook = chapter_plan.get("hook", "").strip()
        if hook:
            target_str = chapter_plan.get("hook_target", "")
            target = int(target_str) if target_str and target_str.isdigit() else ch_id + 3
            self.memory.add_foreshadowing(hook, target)

        self.memory.add_summary(ch_id, summary)

        self._save_chapter(ch_id, ch_title, draft, summary, image_prompt, hook=hook)
        logger.info(f"第{ch_id}章已保存")

        self.current_chapter = ch_id + 1
        return {
            "chapter_id": ch_id,
            "title": ch_title,
            "content": draft,
            "summary": summary,
            "image_prompt": image_prompt
        }

    def _paragraph_revise_loop(self, draft):
        """局部修改循环，返回修改后的全文"""
        logger.info("进入局部修改模式")
        current = draft
        while True:
            logger.info("等待用户输入段落序号...")
            para_index = input("请输入要修改的段落序号（从1开始，输入0结束）: ").strip()
            if para_index == "0" or para_index == "":
                logger.info("用户退出局部修改")
                break
            try:
                idx = int(para_index) - 1
                paragraphs = current.split('\n\n')
                if idx < 0 or idx >= len(paragraphs):
                    print("段落序号无效")
                    continue
                original = paragraphs[idx]
                print(f"当前段落内容:\n{original[:300]}...")
                logger.info("等待用户输入段落修改指令...")
                instruction = input("请输入修改指令: ")
                if not instruction:
                    continue
                # 截取上下文窗口（前后各一段）
                start = max(0, idx-1)
                end = min(len(paragraphs), idx+2)
                context_paragraphs = paragraphs[start:end]
                target_rel_idx = idx - start
                context_text = '\n\n'.join(context_paragraphs)

                new_para = self.writer.revise_paragraph(context_text, target_rel_idx, instruction)
                paragraphs[idx] = new_para
                current = '\n\n'.join(paragraphs)
                print("段落已更新")
                self._display("修改后段落", new_para)
            except Exception as e:
                print(f"修改出错: {e}")
        return current

    # ---- 菜单/显示辅助方法 ----
    def _menu(self, title, options):
        """显示多选项菜单并返回用户选择（从1开始）"""
        fn = getattr(self, "_choice_fn", None)
        if fn is not None:
            idx = fn(title, options)
            if 1 <= idx <= len(options):
                logger.info(f"用户选择: {options[idx-1]}")
                return idx
            logger.info("用户取消选择，默认退出")
            return len(options)
        # CLI fallback
        logger.info(f"请查看{title}并在对话框中选择操作")
        print(f"\n--- {title} ---")
        for i, opt in enumerate(options, 1):
            print(f"{i}. {opt}")
        while True:
            try:
                choice = input("请选择: ").strip()
                if choice == "":
                    idx = len(options)  # 空输入 = 选最后一项（通常为"取消"）
                    break
                num = int(choice)
                if 1 <= num <= len(options):
                    idx = num
                    break
                print(f"请输入1-{len(options)}的数字")
            except ValueError:
                print("请输入数字")
        logger.info(f"用户选择: {options[idx-1]}")
        return idx

    def _display(self, label, text):
        logger.info(f"正在显示{label}...")
        print(f"\n{'='*50}")
        print(f"【{label}】")
        print(f"{'='*50}")
        if len(text) > 2000:
            print(text[:2000] + "\n... (内容过长，已截断，完整内容已保存)")
        else:
            print(text)

    # ---- 读取/跳转支持 ----
    def jump_to_chapter(self, chapter_id):
        """跳转到指定章节（用于重新编辑或查看）"""
        ch = self.load_chapter(chapter_id)
        if ch is None:
            print(f"未找到第{chapter_id}章")
            return
        print(f"已加载第{chapter_id}章: {ch['title']}")
        # 可以将此章节规划重新传入 create_chapter 进行修改
        # 注意：重新编辑时需保持原章节id不变，以免重复
        # 简单实现：提取必要信息作为 chapter_plan 并设置 current_chapter 为 id
        chapter_plan = {
            "chapter_id": ch["id"],
            "volume": ch.get("volume", self.current_volume),
            "title": ch["title"],
            "core_event": f"重新编辑第{ch['id']}章",
            "pov": "",
            "mood": "",
            "hook": ""
        }
        # 调用 create_chapter 会重新生成全章，但会覆盖原文件
        self.current_chapter = ch["id"]  # 保持当前章号不变
        self.create_chapter(chapter_plan)

    # ==================== 顶层入口（增强） ====================
    def run(self):
        print("===== 长篇小说创作系统 =====")
        print(f"项目路径: {self.project_path}")
        print(f"当前风格: {self.style_mgr.current_style.get('name', '未加载')}")

        summaries = self.memory.get_all_summaries()
        if summaries:
            print(f"\n已写章节: {len(summaries)} 章")
            last_id = max(int(k) for k in summaries.keys())
            self.current_chapter = last_id + 1
        else:
            print("\n全新项目，从头开始")
            self.current_chapter = 1

        while True:
            print(f"\n当前准备创作：第{self.current_chapter}章")
            print("命令: plan | write | jump | read | style | import | stats | export | drift | character | foreshadow | quit")
            action = input("> ").strip().lower()

            if action == 'quit':
                self.manifest.save()
                break

            elif action == 'plan':
                plan = self.plan_volume()
                if not plan:
                    continue
                if isinstance(plan, dict) and "error" in plan:
                    print(f"规划失败: {plan.get('raw', '未知错误')}")
                    continue
                print("\n可用章节规划：")
                for ch in plan:
                    print(f"  [{ch['chapter_id']}] {ch['title']}: {ch['core_event']}")
                choice = input("\n输入要创作的章节号（或回车创作下一章）: ").strip()
                if choice:
                    selected = next((ch for ch in plan if str(ch['chapter_id']) == choice), None)
                    if not selected:
                        print("无效的章节号")
                        continue
                else:
                    selected = plan[0]
                self.create_chapter(selected)

            elif action == 'write':
                title = input("章节标题: ").strip()
                core_event = input("核心事件: ").strip()
                pov = input("视角人物: ").strip()
                mood = input("情绪基调: ").strip()
                hook = input("结尾悬念（伏笔，可选）: ").strip()
                hook_target = input("预期揭晓章节号（可选，留空则自动+3）: ").strip()
                chapter_plan = {
                    "chapter_id": self.current_chapter,
                    "volume": self.current_volume,
                    "title": title,
                    "core_event": core_event,
                    "pov": pov,
                    "mood": mood,
                    "hook": hook,
                    "hook_target": hook_target,
                }
                self.create_chapter(chapter_plan)

            elif action == 'jump':
                cid = input("请输入要跳转的章节号: ").strip()
                if cid.isdigit():
                    self.jump_to_chapter(int(cid))
                else:
                    print("请输入数字")

            elif action == 'read':
                cid = input("请输入要阅读的章节号（回车阅读当前最新章）: ").strip()
                if cid == "":
                    cid = self.current_chapter - 1 if self.current_chapter > 1 else 1
                else:
                    cid = int(cid)
                ch = self.load_chapter(cid)
                if ch:
                    print(f"\n=== 第{cid}章 {ch['title']} ===\n{ch['content']}")
                else:
                    print("章节不存在")

            elif action == 'style':
                print("\n--- 风格微调 ---")
                print(f"当前风格: {self.style_mgr.current_style.get('name', '未加载')}")
                print("1. 查看当前规则")
                print("2. 添加/覆盖规则")
                print("3. 添加示例")
                print("4. 从样本学习新风格")
                print("5. 返回")
                sc = input("请选择: ").strip()
                if sc == "1":
                    print(self.style_mgr.get_rules_text())
                elif sc == "2":
                    key = input("规则键名: ").strip()
                    val = input("规则内容: ").strip()
                    if key and val:
                        self.style_mgr.apply_overrides({"rules": {key: val}})
                        self.manifest.capture_style_snapshot(self.style_mgr, f"微调规则: {key}")
                        print("规则已更新")
                elif sc == "3":
                    ex_type = input("示例类型: ").strip()
                    ex_text = input("示例文本: ").strip()
                    if ex_type and ex_text:
                        self.style_mgr.apply_overrides({"examples": [{"type": ex_type, "text": ex_text}]})
                        self.manifest.capture_style_snapshot(self.style_mgr, "新增示例")
                        print("示例已添加")
                elif sc == "4":
                    sample = input("请输入样本文本: ").strip()
                    if sample:
                        new_style = self.style_mgr.learn_from_sample(sample)
                        print(f"已从样本生成风格包: {new_style['name']}")
                        apply = input("是否应用此风格？(y/n): ").strip().lower()
                        if apply == 'y':
                            override_key = input("风格名称标识: ").strip() or "learned_style"
                            self.style_mgr.current_style = new_style
                            self.manifest.capture_style_snapshot(self.style_mgr, f"从样本学习: {override_key}")
                            print("新风格已应用")

            elif action == 'stats':
                summaries = self.memory.get_all_summaries()
                print(f"\n已完成章节数: {len(summaries)}")
                token_stats = self.memory.get_token_stats()
                print(f"LLM调用总次数: {token_stats['total_calls']}")
                print(f"总Token消耗: {token_stats['total_tokens']}")
                print(f"预估总费用: ${token_stats['total_cost']}")
                if token_stats['by_role']:
                    print("\n按角色统计:")
                    for role, data in token_stats['by_role'].items():
                        print(f"  {role}: {data['calls']}次, {data['tokens']} tokens")

            elif action == 'export':
                from agent.exporter import Exporter
                exporter = Exporter(str(self.project_path))
                print("1. 导出 Markdown")
                print("2. 导出 Epub")
                ec = input("请选择: ").strip()
                if ec == "1":
                    path = exporter.export_markdown()
                    if path:
                        print(f"已导出: {path}")
                elif ec == "2":
                    path = exporter.export_epub()
                    if path:
                        print(f"已导出: {path}")
                    else:
                        print("Epub导出需要安装 ebooklib: pip install ebooklib")

            elif action == 'drift':
                summaries = self.memory.get_all_summaries()
                if summaries:
                    last_id = max(int(k) for k in summaries.keys())
                    ch = self.load_chapter(last_id)
                    if ch and ch.get("content"):
                        report = self.style_mgr.detect_drift(ch["content"])
                        print(f"\n风格漂移检测: {report['report']}")
                        for issue in report.get("issues", []):
                            print(f"  - {issue}")
                    else:
                        print("无已写章节可检测")
                else:
                    print("无已写章节可检测")

            elif action == 'foreshadow':
                self._cmd_foreshadow()

            elif action == 'import':
                path = input("请输入要导入的风格文件路径 (.txt/.md/.docx): ").strip()
                if not path:
                    continue
                try:
                    analysis = self.import_and_analyze_style(path)
                    comp = self.style_mgr.compare_with_analysis(analysis)

                    print(f"\n{'='*60}")
                    print(f"【风格分析结果与当前风格对比】")
                    print(f"{'='*60}")
                    print(f"\n新风格: {comp['name']['new']}  →  当前: {comp['name']['current']}")
                    print(f"新描述: {comp['description']['new']}")
                    print(f"当前描述: {comp['description']['current']}")

                    print(f"\n── 规则对比 ──")
                    new_r = comp['rules']['new']
                    conf_r = comp['rules']['conflicts']
                    sim_r = comp['rules']['similar']
                    if new_r:
                        print(f"  [新增规则 {len(new_r)} 条]")
                        for k, v in new_r.items():
                            print(f"    + {v}")
                    if sim_r:
                        print(f"  [与现有规则相似 {len(sim_r)} 条，可覆盖或保留]")
                        for k, v in sim_r.items():
                            print(f"    ≈ 现有: {v['current']}")
                            print(f"      新:  {v['new']}")
                    if conf_r:
                        print(f"  [规则冲突 {len(conf_r)} 条]")
                        for k, v in conf_r.items():
                            print(f"    ! 现有: {v['current']}")
                            print(f"      新:  {v['new']}")
                    if not new_r and not conf_r and not sim_r:
                        print(f"  (无新规则)")

                    print(f"\n── 质检清单对比 ──")
                    new_c = comp['checklist']['new']
                    if new_c:
                        print(f"  [新增 {len(new_c)} 项]")
                        for item in new_c:
                            print(f"    + {item}")
                    else:
                        print(f"  (无新增项)")

                    print(f"\n{'='*60}")

                    choices = {}
                    confirm = input("\n是否应用此风格分析？(y=完整应用, m=逐项选择, n=取消): ").strip().lower()

                    if confirm == 'y':
                        choices = {
                            "name": True, "description": True,
                            "rules": {"action": "replace", "conflicts": {k: "overwrite" for k in conf_r}},
                            "checklist": "replace", "examples": "replace"
                        }
                    elif confirm == 'm':
                        print("\n── 逐项选择 ──")
                        r_choice = input(f"规则 ({len(new_r)}新增, {len(conf_r)}冲突, {len(sim_r)}相似): (r)替换全部 / (m)合并新增 / (s)跳过 [s]: ").strip().lower()
                        if r_choice == "r":
                            choices["rules"] = {"action": "replace"}
                        elif r_choice == "m":
                            choices["rules"] = {"action": "merge", "conflicts": {}}
                            for k, v in conf_r.items():
                                c = input(f"  冲突规则「{v['current'][:40]}...」: (o)覆盖 / (k)保留当前 [k]: ").strip().lower()
                                if c == "o":
                                    choices["rules"]["conflicts"][k] = "overwrite"
                            for k, v in sim_r.items():
                                c = input(f"  相似规则「{v['current'][:40]}...」: (o)覆盖 / (k)保留当前 [k]: ").strip().lower()
                                if c == "o":
                                    choices["rules"]["conflicts"][k] = "overwrite"
                        else:
                            choices["rules"] = {"action": "skip"}

                        c_choice = input(f"质检清单 ({len(new_c)}新增): (r)替换 / (m)合并新增 / (s)跳过 [s]: ").strip().lower()
                        choices["checklist"] = {"r": "replace", "m": "merge"}.get(c_choice, "skip")

                        choices["name"] = True
                        choices["description"] = True

                        for k, v in sim_r.items():
                            if choices.get("rules", {}).get("conflicts", {}).get(k) == "overwrite":
                                pc = input(f"规则「{v['current'][:40]}...」与新规则相似，确认覆盖？(y/n): ").strip().lower()
                                if pc != 'y':
                                    choices["rules"]["conflicts"].pop(k, None)
                    else:
                        print("已取消")
                        continue

                    self.apply_imported_style(analysis, choices)
                    display_name = self.style_mgr.current_style.get("name", "已更新")
                    print(f"风格已更新: {display_name}")
                except Exception as e:
                    print(f"导入失败: {e}")
                    logger.exception("风格导入失败")

            elif action == 'character':
                chars = self.list_characters()
                if not chars:
                    print("\n暂无角色，请先创作章节自动提取，或手动创建")
                else:
                    print(f"\n项目角色 ({len(chars)} 人):")
                    for i, c in enumerate(chars, 1):
                        traits = "、".join(c["traits"][:3]) if c["traits"] else "--"
                        star = "★" if c.get("isMain") else " "
                        group_tag = f" [{c.get('group','')}]" if c.get("group") else ""
                        print(f"  {i}. {star} {c['name']}{group_tag} — {c.get('role','')} — {traits}")

                print("\n角色操作: (v)查看详情 (e)编辑 (d)删除 (c)新建 (x)从已有章节提取 (回车返回)")
                op = input("> ").strip().lower()
                if op == "v":
                    name = input("角色名: ").strip()
                    if name:
                        profile = self.view_character(name)
                        if profile:
                            print(f"\n{'='*50}")
                            print(f"  {profile['name']}")
                            if profile.get("title"):
                                print(f"  头衔: {profile['title']}")
                            print(f"  身份: {profile.get('role', '--')}")
                            if profile.get("aliases"):
                                print(f"  别称: {'、'.join(profile['aliases'])}")
                            if profile.get("group"):
                                print(f"  分组: {profile['group']}")
                            if profile.get("isMain"):
                                print(f"  核心主角: 是")
                            if profile.get("appearance"):
                                print(f"  外貌: {profile['appearance']}")
                            if profile.get("background"):
                                print(f"  背景: {profile['background']}")
                            print(f"  描述: {profile.get('description', '--')}")
                            if profile.get("firstAppearance"):
                                print(f"  首次登场: {profile['firstAppearance']}")
                            traits = profile.get("traits", [])
                            if traits:
                                print(f"  性格: {'、'.join(traits)}")
                            rels = profile.get("relationships", [])
                            if rels:
                                print(f"  关系:")
                                for r in rels:
                                    print(f"    - {r.get('name')} ({r.get('relation', '')})")
                            print(f"{'='*50}")
                        else:
                            print("角色不存在")
                elif op == "e":
                    name = input("要编辑的角色名: ").strip()
                    if name:
                        self.edit_character(name)
                elif op == "d":
                    name = input("要删除的角色名: ").strip()
                    if name:
                        self.delete_character(name)
                elif op == "c":
                    self.create_character()
                elif op == "x":
                    print("正在从已有章节中提取角色...")
                    n = self.extract_all_characters()
                    print(f"提取完成，共处理 {n} 章节")

            elif action == 'foreshadow':
                self._cmd_foreshadow()

            else:
                print("未知命令。可用: plan | write | jump | read | style | import | stats | export | drift | character | foreshadow | quit")

        print("创作会话结束。")

    # ==================== 风格导入与分析 ====================

    def import_and_analyze_style(self, file_path: str) -> dict:
        text = self.style_mgr.read_import_file(file_path)
        if not text.strip():
            raise ValueError("文件内容为空")
        source_name = Path(file_path).stem
        sample = text[:3000] if len(text) > 3000 else text
        print(f"已读取文件: {file_path} ({len(text)} 字符)")
        print(f"正在分析风格...")
        logger.info(f"已读取文件: {file_path} ({len(text)} 字符)，正在分析风格...")
        prompt = f"""请分析以下文本的写作风格，输出严格的 JSON（不要额外解释），格式如下：
{{
  "name": "风格名称（简短，如：王小波式、张爱玲式）",
  "description": "一句话描述该风格的核心特征",
  "rules": {{
    "rule_1": "具体的写作规则1（如：多用短句和口语化表达）",
    "rule_2": "具体的写作规则2",
    "rule_3": "具体的写作规则3",
    "rule_4": "具体的写作规则4"
  }},
  "examples": [
    {{"type": "风格示例", "text": "直接从样本中截取一段最能体现风格特色的文字（50-200字）"}}
  ],
  "inspection_checklist": [
    "质检项1：是否保持了原文的XX特点？",
    "质检项2：是否遵循了XX规则？",
    "质检项3：语气和节奏是否匹配？"
  ]
}}

样本文本：
{sample}"""
        messages = [
            {"role": "system", "content": "你是一位文学风格分析专家，擅长从文本中提炼写作风格规则。"},
            {"role": "user", "content": prompt}
        ]
        response = self.llm.call(
            messages,
            role="style_analyzer",
            task="import_style_analysis",
            note=f"导入分析: {source_name}",
        )
        if "```" in response:
            json_str = response.split("```")[1]
            if json_str.startswith("json"):
                json_str = json_str[4:]
            analysis = json.loads(json_str)
        else:
            analysis = json.loads(response)
        analysis["_source_name"] = source_name
        analysis["_sample_text"] = sample
        return analysis

    def apply_imported_style(self, analysis: dict, choices: dict | None = None):
        source_name = analysis.get("_source_name", "导入分析")
        if choices:
            self.style_mgr.merge_analysis(analysis, choices, source_name)
        else:
            self.style_mgr.merge_analysis(analysis, {
                "name": True, "description": True,
                "rules": {"action": "replace"},
                "checklist": "replace", "examples": "replace"
            }, source_name)
        self.manifest.capture_style_snapshot(self.style_mgr, f"导入风格: {source_name}")
        logger.info(f"导入的风格分析已应用到项目 (来源: {source_name})")

    # ==================== 章节导入流水线（两阶段：GUI 控制交互） ====================

    def import_chapter_inspect(self, file_path: str, chapter_title: str = "",
                                chapter_id: int | None = None,
                                progress_callback: callable = None) -> dict:
        """
        第一阶段：读取文件 + Inspector 质检，返回结果给 GUI 让用户选择处理方式。

        progress_callback: fn(stage_name: str, progress_0to1: float)
        返回 dict { status, content, report, passed, chapter_plan, ... }
        """
        def _progress(stage, pct):
            if progress_callback:
                progress_callback(stage, pct)

        _progress("正在读取文件...", 0.05)
        text = self.style_mgr.read_import_file(file_path)
        if not text.strip():
            return {"status": "error", "error": "文件内容为空"}

        source_name = Path(file_path).stem

        if chapter_id is None:
            chapter_id = self.current_chapter

        if not chapter_title:
            prompt = f"请根据以下章节内容，生成一个简洁的章节标题（不超过15个字），只返回标题本身不要有任何解释：\n\n{text[:1500]}"
            messages = [
                {"role": "system", "content": "你是一位专业的文学编辑，擅长为小说章节创作精炼的标题。"},
                {"role": "user", "content": prompt}
            ]
            raw = self.llm.call(messages, role="orchestrator", task="generate_chapter_title", note="导入章节时生成标题")
            chapter_title = raw.strip().strip('"\'「」『』【】').strip()
            if not chapter_title:
                chapter_title = f"第{chapter_id}章"

        chapter_plan = {
            "chapter_id": chapter_id,
            "volume": self.current_volume,
            "title": chapter_title,
            "core_event": f"导入章节: {source_name}",
            "pov": "",
            "mood": "",
            "hook": ""
        }

        print(f"\n{'='*50}")
        print(f"【导入的章节: {chapter_title}】")
        print(f"来源文件: {Path(file_path).name} ({len(text)} 字符)")
        print(f"{'='*50}")
        print(text[:2000] + ("\n... (内容过长，已截断)" if len(text) > 2000 else ""))

        style_checklist = self.style_mgr.get_inspection_checklist()
        creative_core = self._load_creative_core()
        character_profiles = self._load_character_profiles()
        art_rules = self._build_art_rules(creative_core)

        print(f"\n{'='*50}")
        print("【质检中...】")
        _progress("质检中...", 0.10)
        print(f"{'='*50}")
        report = self.inspector.check(text, style_checklist, art_rules, character_profiles=character_profiles)
        self._display("质检报告", report)

        passed = "合格" in report and "不合格" not in report and "需修改" not in report
        if passed:
            print("✓ 质检通过，章节符合项目风格规范")
            _progress("质检通过", 0.50)
        else:
            print("✗ 质检未通过，请选择处理方式（在对话框中操作）")
            _progress("质检未通过", 0.50)

        return {
            "status": "inspection_done",
            "content": text,
            "report": report,
            "passed": passed,
            "chapter_plan": chapter_plan,
            "file_path": file_path,
        }

    def import_chapter_complete(self, text: str, chapter_plan: dict, action: str,
                                report: str = "",
                                progress_callback: callable = None) -> dict | None:
        """
        第二阶段：根据用户选择执行修改并保存。

        action: "save" | "auto_revise" | "ignore"
        progress_callback: fn(stage_name: str, progress_0to1: float)
        返回保存后的章节信息 dict，或 None（出错时）。
        """
        def _progress(stage, pct):
            if progress_callback:
                progress_callback(stage, pct)

        ch_id = chapter_plan["chapter_id"]
        ch_title = chapter_plan["title"]

        if action == "auto_revise":
            print("正在自动修改...")
            _progress("正在自动修改...", 0.55)
            text = self.writer.revise(text, report)
            print("\n【修改后文本】")
            print(text[:2000] + ("\n... (内容过长，已截断)" if len(text) > 2000 else ""))

        print("正在生成章节梗概...")
        _progress("正在生成梗概...", 0.75)
        result = self.summarizer.generate_summary_and_prompt(text, ch_title)
        summary = result.get("summary", "")
        image_prompt = result.get("image_prompt", "")

        _progress("正在保存章节...", 0.90)
        self.memory.add_summary(ch_id, summary)

        self._save_chapter(ch_id, ch_title, text, summary, image_prompt)
        print(f"✓ 第{ch_id}章「{ch_title}」已导入并保存")

        self.current_chapter = ch_id + 1

        _progress("导入完成", 1.0)

        return {
            "chapter_id": ch_id,
            "title": ch_title,
            "content": text,
            "summary": summary,
            "image_prompt": image_prompt
        }

    # ---- 以下为已有的保存/读取/恢复方法（保持不变） ----
    def _load_creative_core(self):
        creative_path = self.project_path / "creative_core"
        configs = {}
        if creative_path.exists():
            for file in creative_path.glob("*.json"):
                with open(file, 'r', encoding='utf-8') as f:
                    configs[file.stem] = json.load(f)
        return configs

    def _build_art_rules(self, creative_core):
        rules = {}
        emotion_cfg = creative_core.get("emotional_polyphony", {})
        if emotion_cfg.get("rules", {}).get("冲突场景强制双重情感"):
            rules["情感复调"] = "冲突场景是否包含双重情感并通过矛盾微动作表现？"
        imagery_cfg = creative_core.get("imagery_network", {})
        if imagery_cfg:
            rules["意象运用"] = "使用的核心意象是否与规划含义一致或有意义演进？避免单调重复。"
        rules["留白适当"] = "是否存在过度解释导致余味不足？关键情绪点是否留给读者空间？"
        rhythm_cfg = creative_core.get("rhythm_patterns", {})
        if rhythm_cfg:
            rules["叙述节奏"] = "紧张场景后是否插入舒缓段落？句长分布是否符合场景类型？"
        return rules

    def _build_foreshadow_context(self, current_chapter_id):
        """构建分镜阶段需要嵌入的伏笔上下文文本"""
        unresolved = self.memory.get_unresolved_foreshadowing()
        if not unresolved:
            return ""
        lines = ["【未揭晓伏笔清单（分镜时请考虑铺垫或揭晓）】"]
        for fid, fdata in unresolved.items():
            hint = fdata.get("hint", "")
            target = fdata.get("target_chapter", "?")
            source = fdata.get("source_chapter", "?")
            label = "（本章应揭晓）" if target == current_chapter_id else ""
            lines.append(f"  · #{fid}：{hint}（埋设于第{source}章，预期第{target}章揭晓）{label}")
        return "\n".join(lines)

    def _load_character_profiles(self):
        characters_dir = self.project_path / "characters"
        profiles = {}
        if characters_dir.exists():
            for f in characters_dir.glob("*.json"):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        data = json.load(fp)
                        name = data.get("name", f.stem)
                        profiles[name] = data
                except Exception:
                    pass
        return profiles

    def _merge_character_data(self, existing, new_data):
        """将新提取的角色数据合并到已有数据中，支持新老字段格式"""
        name = new_data.get("name", "").strip()
        old = existing.get(name, {})
        merged = dict(old)

        merged["name"] = name

        for field in ("description", "appearance", "background", "title", "role"):
            new_val = new_data.get(field) or ""
            old_val = old.get(field) or ""
            merged[field] = new_val if new_val and new_val != old_val else (old_val or new_val)

        aliases = set(old.get("aliases", []))
        for a in new_data.get("aliases", []):
            if a.strip():
                aliases.add(a.strip())
        merged["aliases"] = sorted(aliases)

        merged["isMain"] = new_data.get("isMain", old.get("isMain", False))

        if new_data.get("group"):
            merged["group"] = new_data["group"]

        if new_data.get("firstAppearance"):
            merged["firstAppearance"] = new_data["firstAppearance"]

        old_traits = set(old.get("traits", []))
        for t in new_data.get("traits", []):
            if t.strip():
                old_traits.add(t.strip())
        merged["traits"] = sorted(old_traits)

        old_rels = {}
        for r in old.get("relationships", []):
            rn = r.get("name", "").strip()
            if rn:
                old_rels[rn] = r
        for r in new_data.get("relationships", []):
            rn = r.get("name", "").strip()
            if rn:
                if rn in old_rels:
                    old_rels[rn]["relation"] = r.get("relation", old_rels[rn].get("relation", ""))
                else:
                    old_rels[rn] = {"name": rn, "relation": r.get("relation", "")}
        merged["relationships"] = list(old_rels.values())

        return merged

    def _extract_and_save_characters(self, content):
        characters_dir = self.project_path / "characters"
        characters_dir.mkdir(parents=True, exist_ok=True)

        existing = {}
        for f in characters_dir.glob("*.json"):
            try:
                with open(f, 'r', encoding='utf-8') as fp:
                    data = json.load(fp)
                    existing[data.get("name", f.stem)] = data
            except Exception:
                pass

        existing_summaries = {}
        for n, d in existing.items():
            parts = []
            if d.get("appearance") or d.get("description"):
                parts.append(f"外貌/描述: {(d.get('appearance') or d.get('description', ''))[:100]}")
            if d.get("background"):
                parts.append(f"背景: {d['background'][:100]}")
            if d.get("traits"):
                parts.append(f"性格: {'、'.join(d['traits'][:4])}")
            if d.get("role"):
                parts.append(f"身份: {d['role']}")
            if d.get("aliases"):
                parts.append(f"别称: {'、'.join(d['aliases'])}")
            existing_summaries[n] = "\n".join(parts)

        prompt = f"""你是一位资深文学分析专家，擅长从小说章节中提取和更新人物档案。
请分析以下章节内容，提取其中出现的所有角色信息，返回严格 JSON 数组（不要额外解释）。

每个角色对象支持以下字段（请尽量填充）：
- name（必填，姓名）
- aliases（数组，该角色的其他称呼/称谓）
- title（头衔，如"太宗皇帝"）
- role（在故事中的角色身份）
- group（分组，如：li/李氏、donggong/东宫、court/朝堂、external/外部势力）
- isMain（布尔，是否核心主角）
- description（综合描述，文白风格）
- appearance（外貌描写：身形、面容、特征）
- background（背景故事：出身、经历）
- traits（数组，性格特征）
- firstAppearance（首次登场描述）
- relationships（数组，每项包含 name 和 relation，如 {{"name": "李承乾", "relation": "父子"}}）

重要规则：
1. 如果角色已在已有信息中，请结合已有信息和新章节内容更新，不要丢失已有特征
2. 别称（aliases）需合并新旧称呼
3. 关系（relationships）需合并新旧关系
4. 只返回 JSON 数组，不要 markdown 包裹
5. 内容若不足以填充某字段，可留空字符串或空数组

已有角色信息：
{json.dumps(existing_summaries, ensure_ascii=False)}

章节内容：
{content[:4000]}
"""
        messages = [
            {"role": "system", "content": "你是一位专业的文学分析专家，擅长从文本中提取和更新人物档案。"},
            {"role": "user", "content": prompt}
        ]
        try:
            response = self.llm.call(
                messages,
                role="character_analyzer",
                task="extract_characters",
                note="从章节中提取角色特征"
            )
            cleaned = response.strip()
            if "```" in cleaned:
                cleaned = cleaned.split("```")[0]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
            elif cleaned.startswith("json"):
                cleaned = cleaned[4:]
            characters = json.loads(cleaned) if isinstance(cleaned, str) else cleaned
            if isinstance(characters, dict):
                characters = [characters]

            saved_names = set()
            for ch in characters:
                name = ch.get("name", "").strip()
                if not name:
                    continue
                existing[name] = self._merge_character_data(existing, ch)
                saved_names.add(name)

            for name, data in existing.items():
                fpath = characters_dir / f"{name}.json"
                with open(fpath, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)

                state_parts = []
                if data.get("traits"):
                    state_parts.append(f"性格: {'、'.join(data['traits'][:3])}")
                if data.get("role"):
                    state_parts.append(f"身份: {data['role']}")
                if data.get("appearance") or data.get("description"):
                    desc = data.get("appearance") or data.get("description", "")
                    state_parts.append(f"描述: {desc[:80]}")
                state_text = "；".join(state_parts) if state_parts else "出场"
                self.memory.update_character_state(name, state_text)

            if saved_names:
                logger.info(f"角色特征已更新: {', '.join(sorted(saved_names))}")
        except Exception as e:
            logger.error(f"角色特征提取失败: {e}")

    def _save_chapter(self, ch_id, title, content, summary, image_prompt="", hook=""):
        volume_dir = self.project_path / "volumes"
        volume_dir.mkdir(parents=True, exist_ok=True)
        volume_file = volume_dir / f"volume_{self.current_volume:02d}.json"

        if volume_file.exists():
            try:
                with open(volume_file, 'r', encoding='utf-8') as f:
                    volume_data = json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"卷文件损坏，尝试从备份恢复: {e}")
                volume_data = self._recover_volume(volume_file)
        else:
            volume_data = {
                "volume": self.current_volume,
                "title": f"卷{self.current_volume:02d}",
                "chapters": []
            }

        chapter_obj = {
            "id": ch_id,
            "volume": self.current_volume,
            "title": title,
            "label": title.replace("第", "").replace("章", "").strip(),
            "summary": summary,
            "imagePrompt": image_prompt,
            "hook": hook,
            "content": content
        }

        existing_ids = {ch["id"] for ch in volume_data["chapters"]}
        if ch_id in existing_ids:
            for i, ch in enumerate(volume_data["chapters"]):
                if ch["id"] == ch_id:
                    volume_data["chapters"][i] = chapter_obj
                    break
        else:
            volume_data["chapters"].append(chapter_obj)

        volume_data["chapters"].sort(key=lambda x: x["id"])

        try:
            fd, tmp_path = tempfile.mkstemp(suffix='.json', prefix='volume_', dir=volume_dir)
            with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
                json.dump(volume_data, tmp, ensure_ascii=False, indent=2)
            if volume_file.exists():
                backup_path = volume_file.with_suffix('.json.bak')
                shutil.copy2(volume_file, backup_path)
            shutil.move(tmp_path, volume_file)
            logger.info(f"卷文件已保存: {volume_file}")
        except OSError as e:
            logger.error(f"写入卷文件失败: {e}")
            raise

        chapters_dir = self.project_path / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        md_path = chapters_dir / f"chapter_{ch_id:02d}.md"
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(content)

        self._extract_and_save_characters(content)

    def load_volume(self, volume_number=None):
        if volume_number is None:
            volume_number = self.current_volume
        volume_file = self.project_path / "volumes" / f"volume_{volume_number:02d}.json"
        if not volume_file.exists():
            logger.error(f"卷文件不存在: {volume_file}")
            return None
        try:
            with open(volume_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"读取卷文件失败: {e}")
            return self._recover_volume(volume_file)

    def list_chapters(self):
        """返回所有章节的简要列表 [{id, title, summary, volume}, ...]"""
        volumes_dir = self.project_path / "volumes"
        if not volumes_dir.exists():
            return []
        chapters = []
        for volume_file in sorted(volumes_dir.glob("volume_*.json")):
            try:
                with open(volume_file, 'r', encoding='utf-8') as f:
                    vol_data = json.load(f)
                for ch in vol_data.get("chapters", []):
                    chapters.append({
                        "id": ch["id"],
                        "title": ch.get("title", f"第{ch['id']}章"),
                        "summary": ch.get("summary", ""),
                        "volume": vol_data.get("volume", 1),
                    })
            except Exception:
                continue
        return chapters

    def load_chapter(self, chapter_id):
        volumes_dir = self.project_path / "volumes"
        if not volumes_dir.exists():
            return None
        for volume_file in sorted(volumes_dir.glob("volume_*.json")):
            try:
                with open(volume_file, 'r', encoding='utf-8') as f:
                    vol_data = json.load(f)
                for ch in vol_data["chapters"]:
                    if ch["id"] == chapter_id:
                        return ch
            except Exception:
                continue
        return None

    def update_chapter_content(self, chapter_id: int, new_content: str, new_title: str = None) -> bool:
        """更新已有章节的内容（和可选标题），保留原摘要。"""
        ch = self.load_chapter(chapter_id)
        if not ch:
            raise ValueError(f"章节不存在: 第{chapter_id}章")
        title = new_title or ch.get("title", f"第{chapter_id}章")
        summary = ch.get("summary", "")
        image_prompt = ch.get("imagePrompt", "")
        self._save_chapter(chapter_id, title, new_content, summary, image_prompt)
        logger.info(f"第{chapter_id}章内容已更新")
        return True

    def verify_chapter_style(self, chapter_id: int,
                              progress_callback: callable = None) -> dict:
        """对已有章节运行 Inspector 质检，返回报告。"""
        ch = self.load_chapter(chapter_id)
        if not ch:
            return {"status": "error", "error": "章节不存在"}
        text = ch.get("content", "")
        style_checklist = self.style_mgr.get_inspection_checklist()
        creative_core = self._load_creative_core()
        art_rules = self._build_art_rules(creative_core)

        if progress_callback:
            progress_callback("正在质检...", 0.3)
        report = self.inspector.check(text, style_checklist, art_rules, foreshadow_text=self._build_foreshadow_context(chapter_id))
        passed = "合格" in report and "不合格" not in report and "需修改" not in report
        if progress_callback:
            progress_callback("质检完成" if passed else "发现风格问题", 1.0)

        return {
            "status": "ok",
            "report": report,
            "passed": passed,
            "content": text,
            "chapter_id": chapter_id,
        }

    def fix_chapter_style(self, chapter_id: int, report: str,
                           progress_callback: callable = None,
                           save: bool = True) -> str | None:
        """根据质检报告自动修改章节内容，返回新内容。

        Args:
            chapter_id: 章节ID
            report: 质检报告
            progress_callback: 进度回调
            save: 是否直接保存到磁盘（默认True）。False时仅返回新内容供预览。
        """
        ch = self.load_chapter(chapter_id)
        if not ch:
            return None
        text = ch.get("content", "")
        if progress_callback:
            progress_callback("正在自动修改...", 0.3)
        fixed = self.writer.revise(text, report)
        if save:
            self.update_chapter_content(chapter_id, fixed)
        if progress_callback:
            progress_callback("修改完成", 1.0)
        return fixed

    def delete_chapter(self, chapter_id: int) -> bool:
        """删除指定章节，并将后续章节的ID向前顺移。"""
        ch = self.load_chapter(chapter_id)
        if not ch:
            logger.error(f"删除失败: 第{chapter_id}章不存在")
            return False

        volume_num = ch.get("volume", self.current_volume)
        volume_file = self.project_path / "volumes" / f"volume_{volume_num:02d}.json"
        if not volume_file.exists():
            logger.error(f"卷文件不存在: {volume_file}")
            return False

        try:
            with open(volume_file, 'r', encoding='utf-8') as f:
                volume_data = json.load(f)
        except Exception as e:
            logger.error(f"读取卷文件失败: {e}")
            return False

        chapters = volume_data.get("chapters", [])
        before = len(chapters)
        chapters = [ch for ch in chapters if ch["id"] != chapter_id]
        if len(chapters) == before:
            logger.warning(f"卷中未找到第{chapter_id}章")
            return False

        old_ids = [ch["id"] for ch in chapters if ch["id"] > chapter_id]

        for ch in chapters:
            if ch["id"] > chapter_id:
                ch["id"] -= 1

        chapters.sort(key=lambda x: x["id"])
        volume_data["chapters"] = chapters

        try:
            fd, tmp_path = tempfile.mkstemp(suffix='.json', prefix='volume_', dir=volume_file.parent)
            with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
                json.dump(volume_data, tmp, ensure_ascii=False, indent=2)
            if volume_file.exists():
                backup_path = volume_file.with_suffix('.json.bak')
                shutil.copy2(volume_file, backup_path)
            shutil.move(tmp_path, volume_file)
        except OSError as e:
            logger.error(f"写入卷文件失败: {e}")
            return False

        chapters_dir = self.project_path / "chapters"
        old_md = chapters_dir / f"chapter_{chapter_id:02d}.md"
        if old_md.exists():
            old_md.unlink()

        for old_id in old_ids:
            new_id = old_id - 1
            old_path = chapters_dir / f"chapter_{old_id:02d}.md"
            new_path = chapters_dir / f"chapter_{new_id:02d}.md"
            if old_path.exists():
                old_path.rename(new_path)

        self.memory.remove_and_renumber(chapter_id)

        if self.current_chapter > chapter_id:
            self.current_chapter -= 1

        logger.info(f"第{chapter_id}章已删除，后续章节ID已顺移")
        return True

    # ==================== 角色管理 ====================

    def _cmd_foreshadow(self):
        """伏笔查看和管理"""
        print("\n===== 伏笔管理 =====")
        while True:
            unresolved = self.memory.get_foreshadowing(include_resolved=False)
            all_f = self.memory.get_foreshadowing(include_resolved=True)

            print(f"\n未解伏笔: {len(unresolved)} 个  |  总伏笔: {len(all_f)} 个")

            if unresolved:
                print("\n【未解伏笔列表】")
                for fid in sorted(unresolved.keys(), key=int):
                    f = unresolved[fid]
                    hint = f.get("hint", "")
                    target = f.get("target_chapter", "?")
                    source = f.get("source_chapter", "?")
                    print(f"  #{fid}（第{source}章→第{target}章）: {hint[:60]}")
            if all_f:
                print("\n【已揭晓伏笔】")
                for fid in sorted(all_f.keys(), key=int):
                    f = all_f[fid]
                    if f.get("resolved"):
                        hint = f.get("hint", "")
                        target = f.get("target_chapter", "?")
                        resolved_at = f.get("resolved_at_chapter", "?")
                        print(f"  #{fid}（第{resolved_at}章揭晓）: {hint[:60]}")

            print("\n操作: (r)揭晓伏笔  (a)手动添加伏笔  (回车返回)")
            op = input("> ").strip().lower()

            if op == "":
                break
            elif op == "r":
                target_id = input("请输入要揭晓的伏笔编号（#号后的数字）: ").strip()
                if target_id:
                    ch_id = input(f"揭晓于第几章（默认当前章 {self.current_chapter}）: ").strip()
                    ch_id = int(ch_id) if ch_id else self.current_chapter
                    if self.memory.resolve_foreshadowing(target_id, ch_id):
                        print(f"✓ 伏笔 #{target_id} 已标记为已揭晓")
                    else:
                        print(f"伏笔 #{target_id} 不存在")
            elif op == "a":
                hint = input("伏笔描述: ").strip()
                target_str = input("预期揭晓章节号: ").strip()
                if hint and target_str and target_str.isdigit():
                    fid = self.memory.add_foreshadowing(hint, int(target_str))
                    print(f"✓ 伏笔已添加（#{fid}）")
                else:
                    print("伏笔描述和预期揭晓章节号不能为空")

    def _cmd_foreshadow_cli(self):
        """CLI 快捷伏笔管理入口"""
        self._cmd_foreshadow()

    # ==================== 角色管理 ====================

    def extract_all_characters(self, progress_callback=None):
        volumes_dir = self.project_path / "volumes"
        if not volumes_dir.exists():
            logger.warning("无卷文件，无法提取角色")
            return 0

        volume_files = sorted(volumes_dir.glob("volume_*.json"))
        count = 0
        for vf in volume_files:
            try:
                with open(vf, 'r', encoding='utf-8') as f:
                    vol = json.load(f)
            except Exception as e:
                logger.error(f"读取卷文件失败: {vf.name} - {e}")
                continue
            for ch in vol.get("chapters", []):
                content = ch.get("content", "")
                if not content:
                    continue
                self._extract_and_save_characters(content)
                count += 1
                if progress_callback:
                    progress_callback(f"第{ch.get('id', '?')}章", count)
            logger.info(f"已处理卷文件: {vf.name}")

        logger.info(f"从 {count} 章节中提取角色完成")
        return count

    def list_characters(self):
        characters_dir = self.project_path / "characters"
        if not characters_dir.exists():
            return []
        result = []
        for f in sorted(characters_dir.glob("*.json")):
            try:
                with open(f, 'r', encoding='utf-8') as fp:
                    data = json.load(fp)
                result.append({
                    "name": data.get("name", f.stem),
                    "title": data.get("title", ""),
                    "role": data.get("role", ""),
                    "group": data.get("group", ""),
                    "isMain": data.get("isMain", False),
                    "traits": data.get("traits", []),
                    "file": f.name
                })
            except Exception:
                pass
        return result

    def view_character(self, name):
        fpath = self.project_path / "characters" / f"{name}.json"
        if not fpath.exists():
            return None
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return None

    def edit_character(self, name):
        fpath = self.project_path / "characters" / f"{name}.json"
        if not fpath.exists():
            print(f"角色不存在: {name}")
            return False
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            print(f"读取角色档案失败: {e}")
            return False

        print(f"\n--- 编辑角色: {name} ---")
        print("直接回车保持原值不变")

        new_name = input(f"姓名 [{data.get('name', '')}]: ").strip()
        if new_name:
            data["name"] = new_name

        new_title = input(f"头衔 [{data.get('title', '')}]: ").strip()
        if new_title:
            data["title"] = new_title

        new_role = input(f"身份 [{data.get('role', '')}]: ").strip()
        if new_role:
            data["role"] = new_role

        new_aliases = input(f"别称（顿号分隔）[{', '.join(data.get('aliases', []))}]: ").strip()
        if new_aliases:
            data["aliases"] = [a.strip() for a in new_aliases.replace(",", "、").split("、") if a.strip()]

        new_group = input(f"分组（li/李氏 donggong/东宫 court/朝堂 external/外部）[{data.get('group', '')}]: ").strip()
        if new_group:
            data["group"] = new_group

        is_main = data.get("isMain", False)
        main_input = input(f"是否主角 (y/n) [{'y' if is_main else 'n'}]: ").strip().lower()
        if main_input in ("y", "n"):
            data["isMain"] = main_input == "y"

        new_desc = input(f"描述 [{data.get('description', '')[:50]}...]: ").strip()
        if new_desc:
            data["description"] = new_desc

        new_appearance = input(f"外貌 [{data.get('appearance', '')[:50]}...]: ").strip()
        if new_appearance:
            data["appearance"] = new_appearance

        new_background = input(f"背景 [{data.get('background', '')[:50]}...]: ").strip()
        if new_background:
            data["background"] = new_background

        print(f"当前性格特征: {'、'.join(data.get('traits', []))}")
        new_traits = input("性格特征（用顿号分隔，覆盖输入）: ").strip()
        if new_traits:
            data["traits"] = [t.strip() for t in new_traits.replace(",", "、").split("、") if t.strip()]

        print(f"当前关系:")
        for r in data.get("relationships", []):
            print(f"  - {r.get('name', '')} ({r.get('relation', '')})")
        rels_input = input("关系（格式: 人物名(关系)，用顿号分隔多项，覆盖输入）: ").strip()
        if rels_input:
            parts = rels_input.replace("，", "、").replace(",", "、").split("、")
            new_rels = []
            for p in parts:
                p = p.strip()
                if not p:
                    continue
                if "(" in p and p.endswith(")"):
                    rname, _, rrel = p.partition("(")
                    rrel = rrel.rstrip(")")
                    new_rels.append({"name": rname.strip(), "relation": rrel.strip()})
                else:
                    new_rels.append({"name": p, "relation": ""})
            data["relationships"] = new_rels

        if new_name and new_name != name:
            old_path = fpath
            fpath = self.project_path / "characters" / f"{new_name}.json"
            try:
                old_path.unlink()
            except Exception:
                pass

        try:
            with open(fpath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            state_parts = []
            if data.get("traits"):
                state_parts.append(f"性格: {'、'.join(data['traits'][:3])}")
            if data.get("role"):
                state_parts.append(f"身份: {data['role']}")
            if data.get("appearance") or data.get("description"):
                desc = data.get("appearance") or data.get("description", "")
                state_parts.append(f"描述: {desc[:80]}")
            self.memory.update_character_state(data["name"], "；".join(state_parts))
            print(f"角色 {data['name']} 已更新")
            return True
        except Exception as e:
            print(f"保存失败: {e}")
            return False

    def delete_character(self, name):
        fpath = self.project_path / "characters" / f"{name}.json"
        if not fpath.exists():
            print(f"角色不存在: {name}")
            return False
        confirm = input(f"确认删除角色「{name}」？(y/N): ").strip().lower()
        if confirm != "y":
            print("已取消")
            return False
        try:
            fpath.unlink()
            print(f"角色 {name} 已删除")
            return True
        except Exception as e:
            print(f"删除失败: {e}")
            return False

    def create_character(self):
        print("\n--- 创建新角色 ---")
        name = input("姓名: ").strip()
        if not name:
            print("姓名不能为空")
            return False
        fpath = self.project_path / "characters" / f"{name}.json"
        if fpath.exists():
            print(f"角色 {name} 已存在")
            return False

        data = {
            "name": name,
            "title": input("头衔: ").strip(),
            "role": input("身份: ").strip(),
            "aliases": [],
            "group": "",
            "isMain": False,
            "description": input("描述: ").strip(),
            "appearance": input("外貌: ").strip(),
            "background": input("背景: ").strip(),
            "traits": [],
            "relationships": []
        }

        aliases_str = input("别称（顿号分隔）: ").strip()
        if aliases_str:
            data["aliases"] = [a.strip() for a in aliases_str.replace(",", "、").split("、") if a.strip()]

        main_input = input("是否主角 (y/n): ").strip().lower()
        data["isMain"] = main_input == "y"

        traits_str = input("性格特征（用顿号分隔）: ").strip()
        if traits_str:
            data["traits"] = [t.strip() for t in traits_str.replace(",", "、").split("、") if t.strip()]

        rels_str = input("关系（格式: 人物名(关系)，多项用顿号分隔）: ").strip()
        if rels_str:
            parts = rels_str.replace("，", "、").replace(",", "、").split("、")
            for p in parts:
                p = p.strip()
                if not p:
                    continue
                if "(" in p and p.endswith(")"):
                    rname, _, rrel = p.partition("(")
                    rrel = rrel.rstrip(")")
                    data["relationships"].append({"name": rname.strip(), "relation": rrel.strip()})
                else:
                    data["relationships"].append({"name": p, "relation": ""})

        try:
            with open(fpath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            state_parts = []
            if data.get("traits"):
                state_parts.append(f"性格: {'、'.join(data['traits'][:3])}")
            if data.get("role"):
                state_parts.append(f"身份: {data['role']}")
            self.memory.update_character_state(name, "；".join(state_parts))
            print(f"角色 {name} 已创建")
            return True
        except Exception as e:
            print(f"保存失败: {e}")
            return False

    def _recover_volume(self, volume_file):
        backup_path = volume_file.with_suffix('.json.bak')
        if backup_path.exists():
            with open(backup_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.warning(f"已从备份恢复: {backup_path}")
            return data
        else:
            logger.error("备份文件不存在，无法恢复，返回空卷结构")
            return {
                "volume": self.current_volume,
                "title": f"卷{self.current_volume:02d}",
                "chapters": []
            }

    def load_novel_blueprint(self):
        """加载小说核心设定"""
        creative_core = self._load_creative_core()
        return creative_core.get("novel_blueprint", {})

    def save_novel_blueprint(self, data: dict):
        """保存小说核心设定"""
        bp_path = self.project_path / "creative_core" / "novel_blueprint.json"
        bp_path.parent.mkdir(parents=True, exist_ok=True)
        with open(bp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("小说核心设定已保存")

    def load_volume_meta(self, volume_num=None):
        """加载指定卷的元数据（卷核心梗概），不含章节列表"""
        if volume_num is None:
            volume_num = self.current_volume
        volume_file = self.project_path / "volumes" / f"volume_{volume_num:02d}.json"
        if not volume_file.exists():
            return None
        try:
            with open(volume_file, 'r', encoding='utf-8') as f:
                vol_data = json.load(f)
        except Exception:
            return None
        return {
            "volume": vol_data.get("volume", volume_num),
            "title": vol_data.get("title", f"卷{volume_num:02d}"),
            "core_summary": vol_data.get("core_summary", ""),
            "time_span": vol_data.get("time_span", ""),
            "age_range": vol_data.get("age_range", ""),
            "total_chapters": vol_data.get("total_chapters", 0),
            "long_term_plan": vol_data.get("long_term_plan", {}),
            "industrial_pillars": vol_data.get("industrial_pillars", []),
            "key_arcs": vol_data.get("key_arcs", []),
            "writing_style_commands": vol_data.get("writing_style_commands", []),
            "prohibitions": vol_data.get("prohibitions", []),
        }

    def save_volume_meta(self, volume_num: int, meta: dict):
        """保存卷核心梗概到卷文件头部"""
        volume_file = self.project_path / "volumes" / f"volume_{volume_num:02d}.json"
        if not volume_file.exists():
            vol_data = {"volume": volume_num, "title": f"卷{volume_num:02d}", "chapters": []}
        else:
            try:
                with open(volume_file, 'r', encoding='utf-8') as f:
                    vol_data = json.load(f)
            except Exception:
                vol_data = {"volume": volume_num, "title": f"卷{volume_num:02d}", "chapters": []}

        vol_data["title"] = meta.get("title", vol_data.get("title", f"卷{volume_num:02d}"))
        vol_data["core_summary"] = meta.get("core_summary", "")
        vol_data["time_span"] = meta.get("time_span", "")
        vol_data["age_range"] = meta.get("age_range", "")
        vol_data["total_chapters"] = meta.get("total_chapters", 0)
        vol_data["long_term_plan"] = meta.get("long_term_plan", {})
        vol_data["industrial_pillars"] = meta.get("industrial_pillars", [])
        vol_data["key_arcs"] = meta.get("key_arcs", [])
        vol_data["writing_style_commands"] = meta.get("writing_style_commands", [])
        vol_data["prohibitions"] = meta.get("prohibitions", [])

        fd, tmp_path = tempfile.mkstemp(suffix='.json', prefix='volume_', dir=volume_file.parent)
        with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
            json.dump(vol_data, tmp, ensure_ascii=False, indent=2)
        if volume_file.exists():
            backup_path = volume_file.with_suffix('.json.bak')
            shutil.copy2(volume_file, backup_path)
        shutil.move(tmp_path, volume_file)
        logger.info(f"卷{volume_num}核心梗概已保存")