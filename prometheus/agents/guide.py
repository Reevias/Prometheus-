"""Answers "how do I…" questions from a skill folder, reading only the reference files it needs."""
from __future__ import annotations

import json

from prometheus.agents.base import UNTRUSTED_RULE, Agent, AgentContext, StepResult, register, untrusted

PICK_SCHEMA = {"type": "object", "properties": {"files": {"type": "array", "items": {"type": "string"}}},
               "required": ["files"], "additionalProperties": False}
MAX_FILES = 2


@register
class Guide(Agent):
    name = "guide"
    description = ("Explains how to do something using one of Prometheus's skills (its how-to guides for research, "
                   "coding tools, understanding software, explaining code, memory, models, file sorting, video). "
                   "Inputs: skill (a skill name), question.")
    tools = {"call_model"}
    required_inputs = ("skill",)
    accepts_private = False

    def run(self, goal: str, inputs: dict, ctx: AgentContext) -> StepResult:
        ctx.use(self.name, "call_model")
        book = ctx.skills
        name = str(inputs.get("skill") or "").strip()
        question = str(inputs.get("question") or goal).strip()
        skill = book.get(name) if book else None
        if skill is None and book is not None and book.get_any(name) is not None:
            return StepResult("failed", f"The skill '{name}' is switched off on the Skills page.")
        if skill is None:
            known = ", ".join(s.name for s in book.catalog()) if book else "none"
            return StepResult("failed", f"There is no skill called '{name}'. Available skills: {known}.")
        refs = skill.references()
        outside = getattr(skill, "source", "builtin") != "builtin"     # a guide from outside is data (M7 review Q51)

        def fenced(text: str, where: str) -> str:
            return untrusted(text, where) if outside else text

        rule = f" {UNTRUSTED_RULE}" if outside else ""
        chosen: list[str] = []
        if refs:
            ask = (f"Question: {question}\n\nSkill guide:\n{fenced(skill.body, name)}\n\n"
                   f"Reference files: {fenced(', '.join(refs), name + ' file names')}\n\n"
                   f"Which reference files (at most {MAX_FILES}) are needed to answer? Reply as JSON.")
            reply = ctx.router.complete("plan", [{"role": "user", "content": ask}],
                                        "You pick which reference files to read. Choose as few as possible." + rule,
                                        json_schema=PICK_SCHEMA, max_tokens=200)
            try:
                wanted = json.loads(reply.text).get("files", [])
            except (ValueError, AttributeError):
                wanted = []
            chosen = [f for f in wanted if isinstance(f, str) and f in refs][:MAX_FILES]
        material = "\n\n".join(f"## {ref}\n{fenced(book.reference(name, ref), name + '/' + ref)}" for ref in chosen)
        prompt = f"Question: {question}\n\nSkill guide ({name}):\n{fenced(skill.body, name)}\n\n{material}".strip()
        answer = ctx.router.complete(
            "plan", [{"role": "user", "content": prompt}],
            "You are Prometheus. Answer the question for a beginner using only the guide and references given. "
            "Give numbered steps where it helps. If the guide doesn't cover it, say so." + rule, max_tokens=1500)
        return StepResult("done", answer.text.strip(), {"skill": name, "read": chosen})
