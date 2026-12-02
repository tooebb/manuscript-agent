from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from openai import OpenAI
from pydantic import ValidationError

from .prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from .schema import Extraction


def _parse_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("模型输出中没有找到 JSON 对象")
    return json.loads(text[start : end + 1])


def _usage_dict(response: Any) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return {}
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }


def _load_mock(mock_file: str) -> dict[str, Any]:
    data = json.loads(Path(mock_file).read_text(encoding="utf-8"))
    if "data" in data and isinstance(data["data"], dict):
        data = data["data"]
    extraction = Extraction.model_validate(data)
    return {
        "ok": True,
        "data": extraction.model_dump(),
        "meta": {
            "model": "mock",
            "prompt_version": PROMPT_VERSION,
            "attempts": 1,
            "usage": {},
            "duration_ms": 0,
        },
    }


def extract(chunks: dict[str, Any], mock_file: str | None = None) -> dict[str, Any]:
    if mock_file:
        return _load_mock(mock_file)

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY 未设置。请在项目根目录 .env 中配置，"
            "或使用 --mock-file 跑通链路。"
        )

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
    max_attempts = int(os.getenv("LLM_MAX_ATTEMPTS", "3"))
    max_tokens = int(os.getenv("LLM_MAX_TOKENS", "4096"))

    front_paragraphs = chunks.get("front", {}).get("paragraphs", [])
    reference_paragraphs = chunks.get("references", {}).get("paragraphs", [])
    base_prompt = build_user_prompt(front_paragraphs, reference_paragraphs)

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)
    started = time.time()
    last_error = ""
    last_raw = ""
    json_mode = True

    for attempt in range(1, max_attempts + 1):
        prompt = base_prompt
        if last_error:
            prompt = build_user_prompt(front_paragraphs, reference_paragraphs, last_error)
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0,
                "max_tokens": max_tokens,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            response = client.chat.completions.create(**kwargs)
            last_raw = response.choices[0].message.content or ""
            data = _parse_json(last_raw)
            extraction = Extraction.model_validate(data)
            if not extraction.front.authors:
                raise ValueError("authors 不能为空")
            if not extraction.front.affiliations:
                raise ValueError("affiliations 不能为空")
            return {
                "ok": True,
                "data": extraction.model_dump(),
                "meta": {
                    "model": model,
                    "prompt_version": PROMPT_VERSION,
                    "attempts": attempt,
                    "usage": _usage_dict(response),
                    "duration_ms": int((time.time() - started) * 1000),
                    "raw_output": last_raw[:20000],
                },
            }
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)[:1500]
            if attempt < max_attempts:
                time.sleep(0.4)
            continue
        except Exception as exc:  # API/网络错误：退避后重试
            last_error = f"{type(exc).__name__}: {exc}"[:1500]
            if json_mode and "response_format" in str(exc).lower():
                json_mode = False
                continue
            if attempt < max_attempts:
                time.sleep(min(2 ** attempt, 8))
            continue

    return {
        "ok": False,
        "errors": [{"field": "*", "message": last_error or "抽取失败"}],
        "raw_output": last_raw[:20000],
        "meta": {
            "model": model,
            "prompt_version": PROMPT_VERSION,
            "attempts": max_attempts,
            "usage": {},
            "duration_ms": int((time.time() - started) * 1000),
        },
    }
