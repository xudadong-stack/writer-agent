import logging
import logging.config
import yaml
import os
from pathlib import Path
from logging.handlers import TimedRotatingFileHandler

_loggers = {}

def setup_logging():
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    config_path = Path("config/logging.yaml")
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        logging.config.dictConfig(config)
    else:
        fmt = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        root = logging.getLogger()
        root.setLevel(logging.INFO)

        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter(fmt))
        root.addHandler(console)

        err_handler = TimedRotatingFileHandler(
            log_dir / "error.log", when="midnight", encoding="utf-8"
        )
        err_handler.setLevel(logging.ERROR)
        err_handler.setFormatter(logging.Formatter(fmt))
        root.addHandler(err_handler)

        all_handler = TimedRotatingFileHandler(
            log_dir / "novelist.log", when="midnight", encoding="utf-8"
        )
        all_handler.setLevel(logging.DEBUG)
        all_handler.setFormatter(logging.Formatter(fmt))
        root.addHandler(all_handler)

class GUILogHandler(logging.Handler):
    """Log handler that pushes log records to a GUI console via after() callback."""

    def __init__(self, app, level=logging.INFO):
        super().__init__(level)
        self.app = app
        self.setFormatter(logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%H:%M:%S"
        ))

    def emit(self, record):
        msg = self.format(record)
        try:
            self.app.after(0, self.app._console_write, f"  {msg}\n", "system")
        except Exception:
            pass  # ignore if app is shutting down


def get_logger(name):
    return logging.getLogger(name)
