import json
import logging

logger = logging.getLogger(__name__)


class BaseTool:
    def __init__(self, llm_client):
        self.llm = llm_client

    def generate(self, **kwargs):
        raise NotImplementedError

    def _call_llm(self, system_prompt, user_prompt, role="tool", task="generate"):
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        response = self.llm.call(messages, role=role, task=task)
        return self._parse_json(response)

    def _parse_json(self, text):
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse failed: {e}, raw: {text[:200]}")
            return {"error": "解析失败", "raw": text}
