# config/config.py
import os
import yaml
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件（如果存在）
load_dotenv()

class Config:
    """全局配置管理器，单例模式"""
    _instance = None
    _data = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance

    def _load(self):
        """加载 YAML 配置文件并合并环境变量"""
        config_path = Path(__file__).parent / "config.yaml"
        if not config_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")
        
        with open(config_path, 'r', encoding='utf-8') as f:
            self._data = yaml.safe_load(f)

        # 环境变量覆盖（例如 API Key 不从文件读取）
        if os.getenv("OPENAI_API_KEY"):
            self._set_nested("llm.api_key", os.getenv("OPENAI_API_KEY"))
        if os.getenv("DAILY_TOKEN_LIMIT"):
           self._set_nested("budget.daily_limit_tokens", int(os.getenv("DAILY_TOKEN_LIMIT")))
        # 其他敏感信息可在此处理

    def get(self, key, default=None):
        """通过点号分隔的键获取配置值，如 'llm.model'"""
        keys = key.split('.')
        value = self._data
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def _set_nested(self, key, value):
        """设置嵌套键的值"""
        keys = key.split('.')
        d = self._data
        for k in keys[:-1]:
            if k not in d:
                d[k] = {}
            d = d[k]
        d[keys[-1]] = value

# 全局配置实例
config = Config()