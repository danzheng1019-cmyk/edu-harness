"""Model-agnostic Educational LLM Provider Adapter (with first-class OmniEdu & OpenAI-compatible support).

Avoids reinventing educational foundation models: plugs directly into open-weight
educational backbones such as `haolpku/Omni-Edu` (4B/9B/27B, Apache-2.0) served via
vLLM/SGLang/Ollama, or any OpenAI-compatible endpoint, while keeping zero hard external
dependencies (Python stdlib urllib).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen

# Standardized educational task taxonomy aligned with OmniEdu's 4 core pillars
# (Subject Competence, Curriculum Grounding, Diagnostic Reasoning, Pedagogical Action)
EDUCATIONAL_TASKS: Dict[str, Dict[str, str]] = {
    "solve_reasoned": {
        "pillar": "subject_competence",
        "system_instruction_zh": "请按学段认知水平分步推理并阐明原理，严禁跳过关键逻辑步骤。",
        "system_instruction_en": "Reason step by step at the learner's grade level without skipping logical steps.",
    },
    "knowledge_point": {
        "pillar": "curriculum_grounding",
        "system_instruction_zh": "将问题映射到课程标准、先修知识点与难度层级，并注明来源依据；缺件如实说明。",
        "system_instruction_en": "Map the question to curriculum standards, prerequisite concepts, and difficulty with citations.",
    },
    "diagnose_and_correct": {
        "pillar": "diagnostic_reasoning",
        "system_instruction_zh": "先精确定位学习者作答中的首个实质性错误或概念误区，再给出可验证的纠错引导，不直接替做。",
        "system_instruction_en": "Identify the first substantive misconception in the learner's attempt and guide correction without doing the work for them.",
    },
    "multiturn_socratic": {
        "pillar": "pedagogical_action",
        "system_instruction_zh": "采用苏格拉底式追问，每次只提一个具体问题，先等待学习者独立作答再反馈。",
        "system_instruction_en": "Use Socratic questioning: ask one concrete question at a time and wait for an independent attempt.",
    },
    "multihint": {
        "pillar": "pedagogical_action",
        "system_instruction_zh": "提供渐进式最小提示脚手架，引导学习者自己迈出下一步，绝不直接泄露最终答案。",
        "system_instruction_en": "Provide progressive minimal scaffolding hints without revealing the final answer.",
    },
    "transfer_probe": {
        "pillar": "pedagogical_action",
        "system_instruction_zh": "构造与原题/原课不同的全新真实情境，检验学习者是否具备真正的概念迁移能力。",
        "system_instruction_en": "Construct a novel real-world scenario to test genuine conceptual transfer.",
    },
}


@dataclass
class ProviderConfig:
    provider_name: str = "omniedu-openai-compat"
    base_url: str = "http://127.0.0.1:8000/v1"
    model: str = "OmniEdu-9B"
    api_key_env: str = "EDU_HARNESS_API_KEY"
    timeout_seconds: int = 30


class OpenAICompatibleEduProvider:
    """Zero-dependency OpenAI-compatible client supporting OmniEdu (4B/9B/27B), Ollama, vLLM, and cloud LLMs."""

    def __init__(self, config: Optional[ProviderConfig] = None) -> None:
        self.config = config or ProviderConfig()

    def build_payload(
        self,
        user_text: str,
        task: str = "multiturn_socratic",
        locale: str = "zh-CN",
        image_urls: Optional[List[str]] = None,
        context_citations: Optional[List[str]] = None,
        assessment_locked: bool = False,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        if task not in EDUCATIONAL_TASKS:
            raise ValueError(f"Unsupported educational task '{task}'. Valid: {sorted(EDUCATIONAL_TASKS)}")
        if assessment_locked and task in ("multihint", "solve_reasoned"):
            raise PermissionError("Hint or solution generation tasks are blocked while formal assessment mode is locked.")

        spec = EDUCATIONAL_TASKS[task]
        sys_msg = spec["system_instruction_en"] if locale.startswith("en") else spec["system_instruction_zh"]
        if context_citations:
            sys_msg += "\n已核验课程引用来源（仅可基于此作答，缺失请如实声明）：\n" + "\n".join(f"- {c}" for c in context_citations)

        if image_urls:
            user_content: Any = [{"type": "text", "text": user_text}]
            for url in image_urls:
                user_content.append({"type": "image_url", "image_url": {"url": url}})
        else:
            user_content = user_text

        return {
            "model": self.config.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_content},
            ],
            "metadata": {
                "edu_task": task,
                "edu_pillar": spec["pillar"],
                "provider": self.config.provider_name,
            },
        }

    def chat(
        self,
        user_text: str,
        task: str = "multiturn_socratic",
        locale: str = "zh-CN",
        image_urls: Optional[List[str]] = None,
        context_citations: Optional[List[str]] = None,
        assessment_locked: bool = False,
    ) -> Dict[str, Any]:
        payload = self.build_payload(
            user_text=user_text,
            task=task,
            locale=locale,
            image_urls=image_urls,
            context_citations=context_citations,
            assessment_locked=assessment_locked,
        )
        endpoint = self.config.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        api_key = os.environ.get(self.config.api_key_env, "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlopen(req, timeout=self.config.timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = ""
        choices = body.get("choices") or []
        if choices:
            content = (choices[0].get("message") or {}).get("content", "")
        return {
            "model": self.config.model,
            "task": task,
            "pillar": EDUCATIONAL_TASKS[task]["pillar"],
            "content": content,
            "raw_usage": body.get("usage"),
        }
