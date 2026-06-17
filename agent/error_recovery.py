import shutil
import json
import time
from pathlib import Path
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)


class ErrorRecovery:
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.backup_dir = self.project_path / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def backup_file(self, file_path: Path):
        if not file_path.exists():
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{file_path.stem}_{ts}{file_path.suffix}.bak"
        backup_path = self.backup_dir / backup_name
        shutil.copy2(file_path, backup_path)
        logger.info(f"已备份: {file_path.name} -> {backup_name}")
        self._clean_old_backups(file_path.stem)

    def _clean_old_backups(self, prefix: str, keep: int = 10):
        backups = sorted(self.backup_dir.glob(f"{prefix}_*.bak"), reverse=True)
        for old in backups[keep:]:
            old.unlink()

    def restore_latest(self, file_stem: str, suffix: str = ".json"):
        pattern = f"{file_stem}_*{suffix}.bak"
        backups = sorted(self.backup_dir.glob(pattern), reverse=True)
        if not backups:
            logger.error(f"无可用备份: {file_stem}")
            return None
        latest = backups[0]
        target = latest.parent.parent / f"{file_stem}{suffix}"
        shutil.copy2(latest, target)
        logger.warning(f"已从备份恢复: {latest.name} -> {target.name}")
        return target

    def atomic_write(self, path: Path, data, backup: bool = True):
        if backup and path.exists():
            self.backup_file(path)
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            tmp.replace(path)
            logger.debug(f"原子写入成功: {path}")
        except Exception as e:
            logger.error(f"原子写入失败: {e}")
            raise


def retry_with_backoff(max_retries=3, base_delay=2.0, backoff_factor=2.0):
    def decorator(func):
        def wrapper(*args, **kwargs):
            last_exc = None
            delay = base_delay
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exc = e
                    logger.warning(
                        f"{func.__name__} 第{attempt+1}次重试失败 ({e}), "
                        f"{delay:.1f}s 后重试..."
                    )
                    time.sleep(delay)
                    delay *= backoff_factor
            logger.error(f"{func.__name__} 重试{max_retries}次后仍失败")
            raise last_exc
        return wrapper
    return decorator
