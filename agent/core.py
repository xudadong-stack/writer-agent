import json
import time
import os
from openai import OpenAI, RateLimitError, APIError, APITimeoutError
from config.config import config as global_config
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)


class LLMClient:
    def __init__(self, memory, config=None):
        self.cfg = config or global_config
        self.model = self.cfg.get("llm.model", "gpt-4o")
        self.temperature = self.cfg.get("llm.temperature", 0.7)
        self.max_tokens = self.cfg.get("llm.max_tokens", 4096)
        self.timeout = self.cfg.get("llm.timeout", 60)
        self.memory = memory
        self.budget_limit = self.cfg.get("budget.daily_limit_tokens", 100000)

        api_key = self.cfg.get("llm.api_key") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("缺少 OpenAI API Key，请在环境变量 OPENAI_API_KEY 中设置")

        self.client = OpenAI(
            api_key=api_key,
            timeout=self.timeout,
            max_retries=0,
            base_url=os.getenv("OPENAI_BASE_URL"),
        )

    def call(self, messages, role, task, chapter_id=None, note="", request_timeout=None):
        if not self._check_budget():
            logger.warning("当日预算已达上限，暂停LLM调用")
            raise RuntimeError("每日Token预算已超限")

        timeout = request_timeout or self.timeout
        kwargs = dict(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=timeout,
        )
        if "deepseek" in self.model:
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

        logger.info(f"正在请求AI... (角色: {role}, 任务: {task})")
        start_time = time.time()

        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(**kwargs)
                break
            except APITimeoutError:
                logger.warning(f"LLM请求超时({timeout}s)，第{attempt+1}/3次重试")
                if attempt < 2:
                    time.sleep(5 * (attempt + 1))
                else:
                    raise
            except RateLimitError:
                logger.warning(f"触发速率限制，第{attempt+1}/3次重试")
                if attempt < 2:
                    time.sleep(10 * (attempt + 1))
                else:
                    raise
            except APIError as e:
                logger.error(f"LLM API调用失败: {e}")
                raise
            except Exception as e:
                logger.error(f"LLM调用失败: {e}")
                raise

        elapsed = time.time() - start_time
        usage = response.usage
        record = {
            "timestamp": datetime.now().isoformat(),
            "role": role,
            "model": self.model,
            "task": task,
            "chapter_id": chapter_id,
            "input_tokens": usage.prompt_tokens,
            "output_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
            "estimated_cost": self._estimate_cost(usage),
            "note": note,
        }
        self.memory.log_token_usage(record)
        self._daily_token_total += record["total_tokens"]
        logger.info(f"AI响应完成 (耗时{elapsed:.1f}s, tokens: {record['total_tokens']}, 任务: {task})")
        logger.debug(f"Token消耗: {record['total_tokens']} (任务: {task})")

        return response.choices[0].message.content

    def _check_budget(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if getattr(self, "_budget_date", None) != today:
            self._budget_date = today
            self._daily_token_total = self.memory.get_daily_token_total(today)
        return self._daily_token_total < self.budget_limit

    def _estimate_cost(self, usage):
        cost = (usage.prompt_tokens / 1e6) * 5 + (usage.completion_tokens / 1e6) * 15
        return round(cost, 6)
