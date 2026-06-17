# agent/reader.py（片段）
class Reader:
    def __init__(self, orchestrator):
        self.session = orchestrator

    def get_chapter_text(self, chapter_id):
        ch = self.session.load_chapter(chapter_id)
        return ch["content"] if ch else "章节未找到"

    def get_volume_chapters(self, volume_num):
        vol = self.session.load_volume(volume_num)
        return vol["chapters"] if vol else []