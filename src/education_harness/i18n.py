"""Chinese-first internationalization (i18n) and multilingual / CLIL teaching engine.

Default UI & documentation locale is Simplified Chinese (`zh-CN`), with built-in
English (`en-US`) and extensible BCP-47 locale registration for multilingual teaching.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

DEFAULT_LOCALE = "zh-CN"

SUPPORTED_LOCALES: Dict[str, Dict[str, Any]] = {
    "zh-CN": {
        "code": "zh-CN",
        "native_name": "简体中文",
        "english_name": "Simplified Chinese",
        "status": "built_in_primary",
        "direction": "ltr",
    },
    "en-US": {
        "code": "en-US",
        "native_name": "English",
        "english_name": "English (US)",
        "status": "built_in_secondary",
        "direction": "ltr",
    },
    "zh-TW": {
        "code": "zh-TW",
        "native_name": "繁體中文",
        "english_name": "Traditional Chinese",
        "status": "reserved_bcp47",
        "direction": "ltr",
    },
    "ja-JP": {
        "code": "ja-JP",
        "native_name": "日本語",
        "english_name": "Japanese",
        "status": "reserved_bcp47",
        "direction": "ltr",
    },
    "es-ES": {
        "code": "es-ES",
        "native_name": "Español",
        "english_name": "Spanish",
        "status": "reserved_bcp47",
        "direction": "ltr",
    },
}

STRINGS: Dict[str, Dict[str, str]] = {
    "zh-CN": {
        "brand_name": "问学 · EduHarness",
        "brand_tagline": "中文为主体、原生适配多语言教学的开源 AI 教育控制论操作系统",
        "privacy_badge": "公私隔离：私有课件仅内部分发，开源仓零私有 IP",
        "mode_learning": "学习陪学模式",
        "mode_rehearsal": "磨课演练模式",
        "mode_assessment": "正式考核（服务端锁定）",
        "mode_classroom": "正式课堂双屏模式",
        "attempt_first_notice": "先尝试再教学：请先提交独立原始作答，禁止仅交 AI 总结。",
        "human_gate_notice": "人工签审门禁：AI 代理绝不可自动授予授课资质或结业证书。",
    },
    "en-US": {
        "brand_name": "Wenxue · EduHarness",
        "brand_tagline": "Chinese-first, multilingual-ready open-source cybernetic AI Education Harness",
        "privacy_badge": "Public/Private Isolation: Zero proprietary slides in OSS repo",
        "mode_learning": "Learning Mode",
        "mode_rehearsal": "Rehearsal Mode",
        "mode_assessment": "Formal Assessment (Server-Locked)",
        "mode_classroom": "Live Classroom Dual-Screen",
        "attempt_first_notice": "Attempt First: Submit your independent raw response before coaching.",
        "human_gate_notice": "Human Gate: AI agents can never auto-grant teaching qualifications.",
    },
}


@dataclass
class BilingualTerm:
    term_id: str
    source_locale: str
    source_term: str
    target_locale: str
    target_term: str
    level: str
    classroom_example: str
    misconception_note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


SAMPLE_BILINGUAL_GLOSSARY: List[BilingualTerm] = [
    BilingualTerm(
        term_id="TERM-01",
        source_locale="zh-CN",
        source_term="具身智能",
        target_locale="en-US",
        target_term="Embodied Intelligence",
        level="Primary / CEFR A2+",
        classroom_example="An embodied robot senses obstacles with sensors, judges, and acts through its physical body.",
        misconception_note="Moving alone (e.g., an electric fan) is NOT embodied intelligence.",
    ),
    BilingualTerm(
        term_id="TERM-02",
        source_locale="zh-CN",
        source_term="可观察证据",
        target_locale="en-US",
        target_term="Observable Evidence",
        level="Primary / CEFR A2",
        classroom_example="Record what you actually saw or heard before claiming the device understood your request.",
        misconception_note="Never treat pre-recorded offline playback as live sensor evidence.",
    ),
    BilingualTerm(
        term_id="TERM-03",
        source_locale="zh-CN",
        source_term="人的责任",
        target_locale="en-US",
        target_term="Human Responsibility",
        level="K12-All / CEFR B1",
        classroom_example="Humans design AI tools, verify their outputs, and remain responsible for classroom safety.",
        misconception_note="AI systems do not carry legal or moral accountability.",
    ),
]


def normalize_locale(locale: Optional[str]) -> str:
    if not locale:
        return DEFAULT_LOCALE
    cleaned = locale.strip().replace("_", "-")
    if cleaned in STRINGS:
        return cleaned
    prefix = cleaned.split("-")[0].lower()
    if prefix == "zh":
        return "zh-CN"
    if prefix == "en":
        return "en-US"
    return DEFAULT_LOCALE


def register_locale(code: str, native_name: str, english_name: str, translations: Dict[str, str], direction: str = "ltr") -> Dict[str, Any]:
    """Register a custom BCP-47 locale pack at runtime without modifying core code."""
    if not code or len(code) < 2:
        raise ValueError("Invalid BCP-47 locale code.")
    SUPPORTED_LOCALES[code] = {
        "code": code,
        "native_name": native_name,
        "english_name": english_name,
        "status": "custom_registered",
        "direction": direction,
    }
    merged = {**STRINGS[DEFAULT_LOCALE], **translations}
    STRINGS[code] = merged
    return SUPPORTED_LOCALES[code]


def t(key: str, locale: Optional[str] = None) -> str:
    loc = normalize_locale(locale)
    return STRINGS.get(loc, STRINGS[DEFAULT_LOCALE]).get(key, STRINGS[DEFAULT_LOCALE].get(key, key))


def list_locales() -> List[Dict[str, Any]]:
    return list(SUPPORTED_LOCALES.values())


def get_bilingual_glossary(source_locale: str = "zh-CN", target_locale: str = "en-US") -> List[Dict[str, Any]]:
    return [
        term.to_dict()
        for term in SAMPLE_BILINGUAL_GLOSSARY
        if term.source_locale == source_locale and term.target_locale == target_locale
    ]
