"""Translate transcript segments through the MyMemory translation API."""

from __future__ import annotations

import html
import json
import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

DEFAULT_TRANSLATION_URL = "https://api.mymemory.translated.net/get"
_LANGUAGE_CODE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*\Z")


class TranslationError(RuntimeError):
    """A translation provider could not translate the requested text."""


def _validate_language(language: str, label: str) -> str:
    if not isinstance(language, str) or not _LANGUAGE_CODE.fullmatch(language):
        raise ValueError(f"{label}语言代码无效，请使用 zh-CN、en 或 ja 等代码")
    return language


def _translate_text(text: str, source_language: str, target_language: str) -> str:
    if not text.strip():
        return ""

    endpoint = os.environ.get("MTS_TRANSLATION_URL", DEFAULT_TRANSLATION_URL)
    query = urlencode(
        {
            "q": text,
            "langpair": f"{source_language}|{target_language}",
        }
    )
    try:
        with urlopen(f"{endpoint}?{query}", timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise TranslationError(f"翻译服务返回 HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise TranslationError(f"无法连接翻译服务：{exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TranslationError("翻译服务返回了无法识别的响应") from exc

    if not isinstance(payload, dict):
        raise TranslationError("翻译服务返回了无法识别的响应")
    status = payload.get("responseStatus")
    data = payload.get("responseData")
    translated = data.get("translatedText") if isinstance(data, dict) else None
    if status != 200 or not isinstance(translated, str) or not translated.strip():
        detail = payload.get("responseDetails")
        if not detail and isinstance(translated, str):
            detail = translated
        raise TranslationError(str(detail or "翻译服务未返回译文"))
    # MyMemory may wrap translated chunks in <g> elements. Keep those provider
    # markers and HTML entities out of the transcript shown to users.
    return html.unescape(re.sub(r"<[^>]*>", "", translated)).strip()


def translate_segments(
    segments: list[dict[str, Any]],
    target_language: str,
    source_language: str = "zh-CN",
) -> list[dict[str, Any]]:
    """Return segment ids and translations, keeping the input order intact.

    The provider has no automatic source detection, so callers should provide the
    transcript language. Only each segment's text is sent to the provider.
    """
    source_language = _validate_language(source_language, "源")
    target_language = _validate_language(target_language, "目标")
    if source_language.lower() == target_language.lower():
        raise ValueError("源语言和目标语言不能相同")

    translations: list[dict[str, Any]] = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise TypeError(f"第 {index + 1} 个片段格式无效")
        translations.append(
            {
                "id": segment.get("id", index),
                "text": _translate_text(segment["text"], source_language, target_language),
            }
        )
    return translations
