import json
import copy
from pathlib import Path
from utils.logger import get_logger

logger = get_logger(__name__)


class StyleManager:
    def __init__(self, styles_dir="styles"):
        self.styles_dir = Path(styles_dir)
        self.current_style = None
        self.last_overrides = {}
        self._anchor_style = None

    def load_style(self, style_name: str):
        path = self.styles_dir / f"{style_name}.json"
        with open(path, 'r', encoding='utf-8') as f:
            self.current_style = json.load(f)
        self._anchor_style = copy.deepcopy(self.current_style)
        logger.info(f"风格已加载: {style_name} ({path.resolve()})")

    def load_from_snapshot(self, snapshot: dict):
        self.current_style = copy.deepcopy(snapshot)
        self._anchor_style = copy.deepcopy(snapshot)
        name = snapshot.get("name", "未命名")
        logger.info(f"风格已从项目快照恢复: {name}")

    def list_styles(self):
        return sorted(f.stem for f in self.styles_dir.glob("*.json"))

    def apply_overrides(self, overrides: dict):
        if "rules" in overrides:
            self.current_style["rules"].update(overrides["rules"])
        if "examples" in overrides:
            self.current_style["examples"].extend(overrides["examples"])
        if "inspection_checklist" in overrides:
            self.current_style["inspection_checklist"] = overrides["inspection_checklist"]
        self.last_overrides = overrides
        logger.info("风格微调已应用")

    def get_rules_text(self):
        return "\n".join(f"- {v}" for v in self.current_style.get("rules", {}).values())

    def get_few_shot_examples(self):
        exs = self.current_style.get("examples", [])
        return "\n\n".join(f"【{ex['type']}】\n{ex['text']}" for ex in exs)

    def get_inspection_checklist(self):
        return self.current_style.get("inspection_checklist", [])

    def get_snapshot(self):
        return copy.deepcopy(self.current_style)

    def save_style(self, style_name: str, style_data: dict):
        """保存新风格到 JSON 文件"""
        if not style_name.strip():
            raise ValueError("风格名称不能为空")
        path = self.styles_dir / f"{style_name.strip()}.json"
        style_data["name"] = style_name.strip()
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(style_data, f, ensure_ascii=False, indent=2)
        logger.info(f"风格已保存: {style_name} ({path})")
        return path

    def detect_drift(self, sample_text: str):
        if not self._anchor_style or not sample_text:
            return {"drifted": False, "report": "无锚点风格或样本为空"}
        rules = self._anchor_style.get("rules", {})
        issues = []
        for key, rule_text in rules.items():
            if "感官" in rule_text and len(sample_text) > 200:
                senses = ["看", "听", "闻", "触", "味", "光", "声", "香", "暖", "冷"]
                if not any(s in sample_text for s in senses):
                    issues.append(f"可能缺少感官描写 (规则: {key})")
        return {
            "drifted": len(issues) > 0,
            "issues": issues,
            "report": "存在风格漂移" if issues else "风格一致"
        }

    def read_import_file(self, file_path: str) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")
        suffix = path.suffix.lower()
        if suffix in (".txt", ".md"):
            text = path.read_text(encoding="utf-8")
            text = text.replace('\\n', '\n')
            return text
        elif suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, str):
                return data
            if isinstance(data, dict):
                chapters = data.get("chapters")
                if isinstance(chapters, list) and chapters:
                    texts = [ch.get("content", "") for ch in chapters if ch.get("content")]
                    if texts:
                        return "\n\n".join(texts)
                return json.dumps(data, ensure_ascii=False, indent=2)
            return str(data)
        elif suffix == ".docx":
            try:
                from docx import Document
                doc = Document(str(path))
                return "\n".join(p.text for p in doc.paragraphs)
            except ImportError:
                raise ImportError("请先安装 python-docx: pip install python-docx")
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .txt .md .json .docx")

    def learn_from_sample(self, sample_text: str, author_name="用户样本"):
        new_style = {
            "name": f"从{author_name}学习",
            "description": f"基于{author_name}的样本文本自动生成的风格包",
            "rules": {
                "rule_learned_1": "保持原文的句长节奏和用词习惯",
                "rule_learned_2": "延续原文的感官密度和情感温度",
                "rule_learned_3": "保留原文特有的修辞偏好"
            },
            "examples": [{"type": "学习样本", "text": sample_text[:500]}],
            "inspection_checklist": [
                "句长分布是否与原文风格一致？",
                "用词偏好是否与原文相似？",
                "情感表达的密度是否匹配？"
            ]
        }
        logger.info(f"已从样本学习并生成风格包: {new_style['name']}")
        return new_style

    def compare_with_analysis(self, analysis: dict) -> dict:
        current_rules = self.current_style.get("rules", {})
        new_rules = analysis.get("rules", {})
        new_rule_keys = {}
        conflict_rules = {}
        similar_rules = {}
        for k, v in new_rules.items():
            if k in current_rules:
                if current_rules[k] == v:
                    continue
                conflict_rules[k] = {"current": current_rules[k], "new": v}
            else:
                match = self._find_similar_rule(v, current_rules)
                if match:
                    similar_rules[match] = {"current": current_rules[match], "new": v}
                else:
                    new_rule_keys[k] = v

        current_checklist = self.current_style.get("inspection_checklist", [])
        new_checklist = analysis.get("inspection_checklist", [])
        new_checklist_items = [i for i in new_checklist if i not in current_checklist]
        overlap_checklist = [i for i in new_checklist if i in current_checklist]

        return {
            "rules": {"new": new_rule_keys, "conflicts": conflict_rules, "similar": similar_rules},
            "checklist": {"new": new_checklist_items, "overlap": overlap_checklist},
            "name": {"current": self.current_style.get("name", ""), "new": analysis.get("name", "")},
            "description": {"current": self.current_style.get("description", ""), "new": analysis.get("description", "")},
        }

    def _find_similar_rule(self, rule_text: str, rules: dict) -> str | None:
        kw = set(rule_text.replace("，", ",").replace("。", ".").replace("？", "?").split())
        for key, val in rules.items():
            target_kw = set(val.replace("，", ",").replace("。", ".").replace("？", "?").split())
            if len(kw & target_kw) >= max(3, min(len(kw), len(target_kw)) // 2):
                return key
        return None

    def merge_analysis(self, analysis: dict, choices: dict, source_name: str = ""):
        name_tag = f" (来自{source_name})" if source_name else ""

        if choices.get("name", False):
            new_name = analysis.get("name", "")
            if new_name:
                self.current_style["name"] = new_name + name_tag

        if choices.get("description", False):
            new_desc = analysis.get("description", "")
            if new_desc:
                self.current_style["description"] = new_desc + name_tag

        rules_action = choices.get("rules", {}).get("action", "skip")
        if rules_action == "replace":
            if "rules" in analysis:
                self.current_style["rules"] = dict(analysis["rules"])
        elif rules_action == "merge":
            new_rules = analysis.get("rules", {})
            conflicts = choices.get("rules", {}).get("conflicts", {})
            for k, v in new_rules.items():
                if k in self.current_style["rules"]:
                    choice = conflicts.get(k, "keep")
                    if choice == "overwrite":
                        self.current_style["rules"][k] = v
                else:
                    self.current_style["rules"][k] = v

        checklist_action = choices.get("checklist", "skip")
        if checklist_action == "replace":
            if "inspection_checklist" in analysis:
                self.current_style["inspection_checklist"] = list(analysis["inspection_checklist"])
        elif checklist_action == "merge":
            new_items = analysis.get("inspection_checklist", [])
            for item in new_items:
                if item not in self.current_style["inspection_checklist"]:
                    self.current_style["inspection_checklist"].append(item)

        examples_action = choices.get("examples", "skip")
        if examples_action == "replace":
            if "examples" in analysis:
                self.current_style["examples"] = list(analysis["examples"])
        elif examples_action == "merge":
            if "examples" in analysis:
                self.current_style["examples"].extend(analysis["examples"])

        self.last_overrides = {"_imported": source_name}
        logger.info(f"风格导入合并完成 (来源: {source_name or '未知'})")
