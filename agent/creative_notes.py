import json
from pathlib import Path
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)


class CreativeNotes:
    def __init__(self, project_path: str):
        self.notes_dir = Path(project_path) / "notes"
        self.notes_dir.mkdir(parents=True, exist_ok=True)

    def save_note(self, title: str, content: str, tags=None):
        tags = tags or []
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(c if c.isalnum() or c in ' -_' else '_' for c in title)
        filename = f"{ts}_{safe_title[:40]}.json"
        note = {
            "title": title,
            "content": content,
            "tags": tags,
            "created": datetime.now().isoformat()
        }
        path = self.notes_dir / filename
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(note, f, ensure_ascii=False, indent=2)
        logger.info(f"创作札记已保存: {title}")
        return str(path)

    def list_notes(self, tag=None):
        notes = []
        for f in sorted(self.notes_dir.glob("*.json"), reverse=True):
            with open(f, 'r', encoding='utf-8') as fh:
                note = json.load(fh)
            if tag and tag not in note.get("tags", []):
                continue
            notes.append(note)
        return notes

    def generate_after_chapter_note(self, chapter_id, title, summary, reflections):
        content = f"""## 第{chapter_id}章《{title}》创作札记

**梗概**: {summary}

**创作思考**:
{reflections}
"""
        self.save_note(f"第{chapter_id}章创作札记", content, tags=[str(chapter_id), "chapter"])
