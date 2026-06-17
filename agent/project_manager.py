import json
from pathlib import Path
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)

class ProjectManifest:
    """负责项目清单（project_manifest.json）的读写与风格状态管理"""

    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.manifest_path = self.project_path / "project_manifest.json"
        self.data = self._load_or_create()
        if not self.manifest_path.exists():
            self.save()

    def _load_or_create(self):
        if self.manifest_path.exists():
            with open(self.manifest_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        else:
            return {
                "project_name": self.project_path.name,
                "created_at": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
                "style": {
                    "base_style": "",
                    "overrides": {},
                    "evolution": [],
                    "snapshot": {}
                },
                "volume_plan": {},
                "reading_progress": {"current_chapter": 1, "current_position": 0}
            }

    def save(self):
        self.data["last_updated"] = datetime.now().isoformat()
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        logger.debug("项目清单已保存")

    # --- 风格恢复 ---
    def restore_style(self, style_manager):
        """使用清单中的风格快照或基础风格恢复 StyleManager"""
        style_info = self.data.get("style", {})
        snapshot = style_info.get("snapshot")
        if snapshot and snapshot.get("name"):  # 有完整快照则优先使用
            style_manager.load_from_snapshot(snapshot)
            logger.info(f"风格已从项目快照恢复：{snapshot.get('name')}（项目配置内嵌）")
            return

        base = style_info.get("base_style")
        if base:
            style_manager.load_style(base)
            # 应用历史微调
            overrides = style_info.get("overrides", {})
            if overrides:
                style_manager.apply_overrides(overrides)
            logger.info(f"风格已恢复：{base}（含用户微调）")
        else:
            logger.warning("项目清单中无风格记录，将使用默认风格")

    # --- 风格更新（微调时调用） ---
    def capture_style_snapshot(self, style_manager, change_description=""):
        """将当前 StyleManager 的状态保存到清单，并记录演化"""
        snapshot = style_manager.get_snapshot()
        overrides = style_manager.last_overrides or {}
        self.data["style"]["base_style"] = snapshot.get("name", "")
        self.data["style"]["overrides"] = overrides
        self.data["style"]["snapshot"] = snapshot
        if change_description:
            self.data["style"]["evolution"].append({
                "timestamp": datetime.now().isoformat(),
                "change": change_description,
                "snapshot": snapshot
            })
        self.save()

    def get_style_overrides(self):
        return self.data.get("style", {}).get("overrides", {})