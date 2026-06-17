import json
from pathlib import Path
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)

class MemorySystem:
    def __init__(self, memory_dir: str):
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def _load_json(self, filename):
        path = self.memory_dir / filename
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def _save_json(self, filename, data):
        path = self.memory_dir / filename
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def add_summary(self, chapter_id: int, summary: str):
        summaries = self._load_json("chapter_summaries.json")
        summaries[str(chapter_id)] = summary
        self._save_json("chapter_summaries.json", summaries)
        logger.info(f"梗概已保存: 第{chapter_id}章")

    def get_all_summaries(self):
        return self._load_json("chapter_summaries.json")

    def get_previous_chapter_end(self):
        summaries = self.get_all_summaries()
        if not summaries:
            return ""
        last_id = max(int(k) for k in summaries.keys())
        ch_path = self.memory_dir.parent / "volumes" / f"volume_01.json"
        if ch_path.exists():
            with open(ch_path, 'r', encoding='utf-8') as f:
                vol = json.load(f)
            for ch in vol.get("chapters", []):
                if ch["id"] == last_id:
                    return ch["content"][-500:]
        return ""

    def update_character_state(self, name: str, state: str):
        states = self._load_json("character_states.json")
        states[name] = {"state": state, "updated": datetime.now().isoformat()}
        self._save_json("character_states.json", states)

    def get_character_states(self):
        return self._load_json("character_states.json")

    def update_plot_line(self, name: str, progress: str):
        plots = self._load_json("plot_lines.json")
        if name not in plots:
            plots[name] = {"entries": []}
        plots[name]["entries"].append({
            "timestamp": datetime.now().isoformat(),
            "progress": progress
        })
        self._save_json("plot_lines.json", plots)

    def get_plot_lines(self):
        return self._load_json("plot_lines.json")

    def track_imagery(self, image_name: str, chapter_id: int, meaning: str):
        images = self._load_json("imagery_tracking.json")
        if image_name not in images:
            images[image_name] = {"appearances": []}
        images[image_name]["appearances"].append({
            "chapter": chapter_id,
            "meaning": meaning
        })
        self._save_json("imagery_tracking.json", images)

    def get_imagery_tracking(self):
        return self._load_json("imagery_tracking.json")

    def add_foreshadowing(self, hint: str, target_chapter: int):
        foreshadow = self._load_json("foreshadowing.json")
        new_id = str(len(foreshadow) + 1)
        foreshadow[new_id] = {
            "hint": hint,
            "target_chapter": target_chapter,
            "source_chapter": self._get_next_chapter_id(),
            "resolved": False
        }
        self._save_json("foreshadowing.json", foreshadow)
        logger.info(f"伏笔已添加（#{new_id}）：目标第{target_chapter}章 — {hint[:50]}")
        return new_id

    def get_unresolved_foreshadowing(self):
        data = self._load_json("foreshadowing.json")
        return {k: v for k, v in data.items() if not v.get("resolved")}

    def get_foreshadowing(self, include_resolved=False):
        """获取所有伏笔，用于展示和管理"""
        data = self._load_json("foreshadowing.json")
        if not include_resolved:
            return {k: v for k, v in data.items() if not v.get("resolved")}
        return data

    def resolve_foreshadowing(self, foreshadow_id: str, chapter_id: int):
        """标记指定伏笔为已揭晓"""
        data = self._load_json("foreshadowing.json")
        if foreshadow_id not in data:
            logger.warning(f"伏笔 #{foreshadow_id} 不存在")
            return False
        data[foreshadow_id]["resolved"] = True
        data[foreshadow_id]["resolved_at_chapter"] = chapter_id
        self._save_json("foreshadowing.json", data)
        logger.info(f"伏笔 #{foreshadow_id} 已揭晓（第{chapter_id}章）")
        return True

    def get_foreshadowing_for_target(self, chapter_id: int):
        """获取目标指向指定章节的所有未解伏笔"""
        data = self._load_json("foreshadowing.json")
        return {k: v for k, v in data.items()
                if not v.get("resolved") and v.get("target_chapter") == chapter_id}

    def auto_resolve_foreshadowing(self, chapter_id: int):
        """自动揭晓目标指向当前章节的所有伏笔"""
        to_resolve = self.get_foreshadowing_for_target(chapter_id)
        for fid in to_resolve:
            self.resolve_foreshadowing(fid, chapter_id)
        if to_resolve:
            logger.info(f"第{chapter_id}章自动揭晓了 {len(to_resolve)} 个伏笔")
        return len(to_resolve)

    def _get_next_chapter_id(self):
        """获取下一章编号（用于标记伏笔埋设的源章节）"""
        summaries = self._load_json("chapter_summaries.json")
        if summaries:
            return max(int(k) for k in summaries.keys()) + 1
        return 1

    def update_emotional_arc(self, chapter_id: int, emotions: dict):
        arcs = self._load_json("emotional_arcs.json")
        arcs[str(chapter_id)] = {
            "emotions": emotions,
            "timestamp": datetime.now().isoformat()
        }
        self._save_json("emotional_arcs.json", arcs)

    def get_emotional_arcs(self):
        return self._load_json("emotional_arcs.json")

    def update_theme_progress(self, theme: str, chapter_id: int, progress: str):
        themes = self._load_json("theme_progress.json")
        if theme not in themes:
            themes[theme] = {"milestones": []}
        themes[theme]["milestones"].append({
            "chapter": chapter_id,
            "progress": progress
        })
        self._save_json("theme_progress.json", themes)

    def get_theme_progress(self):
        return self._load_json("theme_progress.json")

    def log_token_usage(self, record: dict):
        path = self.memory_dir / "token_usage.jsonl"
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    MEMORY_FILES = [
        "chapter_summaries.json", "character_states.json",
        "plot_lines.json", "imagery_tracking.json", "foreshadowing.json",
        "emotional_arcs.json", "theme_progress.json",
        "subtext.json", "rhythm_records.json",
    ]

    def clear_all_memory(self):
        removed = 0
        for name in self.MEMORY_FILES:
            path = self.memory_dir / name
            if path.exists():
                path.unlink()
                removed += 1
        token_path = self.memory_dir / "token_usage.jsonl"
        if token_path.exists():
            token_path.unlink()
            removed += 1
        logger.info(f"会话记忆已清除，共移除 {removed} 个文件")
        return removed

    def clear_token_usage(self):
        path = self.memory_dir / "token_usage.jsonl"
        if path.exists():
            path.unlink()
            logger.info("Token 使用记录已清除")
        else:
            logger.info("无 Token 记录需要清除")

    def get_token_usage_path(self):
        return str(self.memory_dir / "token_usage.jsonl")

    def get_daily_token_total(self, date_str):
        path = self.memory_dir / "token_usage.jsonl"
        total = 0
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        if rec.get("timestamp", "").startswith(date_str):
                            total += rec.get("total_tokens", 0)
                    except json.JSONDecodeError:
                        continue
        return total

    def get_token_stats(self):
        path = self.memory_dir / "token_usage.jsonl"
        stats = {"total_calls": 0, "total_tokens": 0, "total_cost": 0.0, "by_role": {}}
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    stats["total_calls"] += 1
                    stats["total_tokens"] += rec.get("total_tokens", 0)
                    stats["total_cost"] += rec.get("estimated_cost", 0)
                    role = rec.get("role", "unknown")
                    if role not in stats["by_role"]:
                        stats["by_role"][role] = {"calls": 0, "tokens": 0}
                    stats["by_role"][role]["calls"] += 1
                    stats["by_role"][role]["tokens"] += rec.get("total_tokens", 0)
        stats["total_cost"] = round(stats["total_cost"], 6)
        return stats

    def save_subtext(self, chapter_id: int, subtext: str):
        st = self._load_json("subtext.json")
        st[str(chapter_id)] = subtext
        self._save_json("subtext.json", st)

    def get_subtext(self):
        return self._load_json("subtext.json")

    def save_rhythm_record(self, chapter_id: int, rhythm_note: str):
        rr = self._load_json("rhythm_records.json")
        rr[str(chapter_id)] = rhythm_note
        self._save_json("rhythm_records.json", rr)

    def get_rhythm_records(self):
        return self._load_json("rhythm_records.json")

    def remove_and_renumber(self, deleted_id: int):
        """删除指定章节ID在内存中的所有记录，并将更高ID的章节向前移动一位。"""
        mappings = self._load_json("chapter_summaries.json")
        if str(deleted_id) in mappings:
            del mappings[str(deleted_id)]
        new_mappings = {}
        for k in sorted(mappings.keys(), key=int):
            old_id = int(k)
            if old_id > deleted_id:
                new_mappings[str(old_id - 1)] = mappings[k]
            else:
                new_mappings[k] = mappings[k]
        self._save_json("chapter_summaries.json", new_mappings)

        for fname in ("emotional_arcs.json", "subtext.json", "rhythm_records.json"):
            data = self._load_json(fname)
            if str(deleted_id) in data:
                del data[str(deleted_id)]
            new_data = {}
            for k in sorted(data.keys(), key=int):
                old_id = int(k)
                if old_id > deleted_id:
                    new_data[str(old_id - 1)] = data[k]
                else:
                    new_data[k] = data[k]
            self._save_json(fname, new_data)

        imagery = self._load_json("imagery_tracking.json")
        for img_name, img_data in imagery.items():
            for app in img_data.get("appearances", []):
                if app.get("chapter", 0) > deleted_id:
                    app["chapter"] -= 1
        self._save_json("imagery_tracking.json", imagery)

        foreshadow = self._load_json("foreshadowing.json")
        for _, f_data in foreshadow.items():
            tc = f_data.get("target_chapter", 0)
            if tc > deleted_id:
                f_data["target_chapter"] = tc - 1
        self._save_json("foreshadowing.json", foreshadow)

        themes = self._load_json("theme_progress.json")
        for _, t_data in themes.items():
            for ms in t_data.get("milestones", []):
                if ms.get("chapter", 0) > deleted_id:
                    ms["chapter"] -= 1
        self._save_json("theme_progress.json", themes)

    def save_full_state(self):
        pass
