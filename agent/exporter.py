import json
from pathlib import Path
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)


class Exporter:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.export_dir = self.project_path / "exports"
        self.export_dir.mkdir(parents=True, exist_ok=True)
        self.volumes_dir = self.project_path / "volumes"

    def export_markdown(self, output_name=None):
        if output_name is None:
            output_name = f"novel_{datetime.now().strftime('%Y%m%d')}.md"
        output_path = self.export_dir / output_name

        volumes = sorted(self.volumes_dir.glob("volume_*.json"))
        if not volumes:
            logger.warning("没有可导出的卷文件")
            return None

        lines = []
        for vf in volumes:
            with open(vf, 'r', encoding='utf-8') as f:
                vol = json.load(f)
            lines.append(f"\n\n# {vol.get('title', vf.stem)}\n")
            for ch in vol.get("chapters", []):
                ch_title = ch.get("title", f"第{ch['id']}章")
                lines.append(f"\n## {ch_title}\n")
                if ch.get("summary"):
                    lines.append(f"> {ch['summary']}\n")
                lines.append(ch.get("content", ""))

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

        logger.info(f"Markdown 已导出: {output_path}")
        return str(output_path)

    def export_epub(self, output_name=None):
        try:
            from ebooklib import epub
        except ImportError:
            logger.error("导出Epub需要安装 ebooklib: pip install ebooklib")
            return None

        if output_name is None:
            output_name = f"novel_{datetime.now().strftime('%Y%m%d')}.epub"
        output_path = self.export_dir / output_name

        book = epub.EpubBook()
        book.set_identifier(f"novel-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        book.set_title("长篇小说")
        book.set_language("zh-CN")

        volumes = sorted(self.volumes_dir.glob("volume_*.json"))
        if not volumes:
            logger.warning("没有可导出的卷文件")
            return None

        spine = ["nav"]
        for vf in volumes:
            with open(vf, 'r', encoding='utf-8') as f:
                vol = json.load(f)
            vol_title = vol.get('title', vf.stem)
            for ch in vol.get("chapters", []):
                ch_title = ch.get("title", f"第{ch['id']}章")
                content = ch.get("content", "")
                c = epub.EpubHtml(
                    title=ch_title,
                    file_name=f"ch_{ch['id']}.xhtml",
                    lang="zh-CN"
                )
                c.content = f"<h2>{ch_title}</h2><p>{content.replace(chr(10), '</p><p>')}</p>"
                book.add_item(c)
                spine.append(c)

        book.toc = spine[1:]
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = spine

        epub.write_epub(str(output_path), book, {})
        logger.info(f"Epub 已导出: {output_path}")
        return str(output_path)
