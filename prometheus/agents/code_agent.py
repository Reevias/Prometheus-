"""Runs Python for sums, data and charts in the sandbox (prometheus/sandbox.py). Each new script is shown in the
chat and run only after a yes; the internet is off unless the owner allows it for that run."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from prometheus import sandbox
from prometheus.agents.base import Agent, AgentContext, StepResult, register
from prometheus.safety.paths import PathBlocked

SERVICES = None        # the app's services (store, approvals, settings)
MAX_CODE = 20_000


INPUTS_LINE = 'import json as _json; INPUTS = _json.load(open("inputs.json", encoding="utf-8"))  # results of earlier steps'


def only_prints(code: str) -> str | None:
    """The text a script would print, when it is nothing but print() of fixed words or numbers; else None.
    (The planning AI sometimes used a script just to say something: owner's screenshots, 21 Nov 2026.)"""
    import ast

    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return None
    lines = []
    for node in tree.body:
        call = node.value if isinstance(node, ast.Expr) else None
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "print"
                and not call.keywords and all(isinstance(a, ast.Constant) and isinstance(a.value, (str, int, float))
                                              and not isinstance(a.value, bool) for a in call.args)):
            return None
        lines.append(" ".join(str(a.value) for a in call.args))
    return "\n".join(lines) if lines else None


def with_inputs(code: str, data: dict | None) -> tuple[str, dict[str, str]]:
    """Results of earlier steps reach a script as data in inputs.json, never pasted into its code."""
    if not data:
        return code, {}
    return INPUTS_LINE + "\n" + code, {"inputs.json": json.dumps(data, ensure_ascii=False)}


@register
class CodeAgent(Agent):
    name = "code"
    description = ("Runs a Python script safely (no internet, only its own folder) for sums, statistics, data from a "
                   "CSV or Excel file, charts (matplotlib saves .png) and converting files. Inputs: code (the whole "
                   "script; print the answer; save files in the current folder), files (optional list of the "
                   "owner's files to copy in), cloudroom (true only when the owner asks to run it in Cloudroom, their "
                   "Render service; it asks on the Approvals page first). Files it saves show in Outputs.")
    tools = {"run_code"}
    accepts_private = True          # the owner's data stays on the laptop
    private_with_files = True       # a script given your files: what it prints is private, so only the laptop's AI reads it
    required_inputs = ("code",)

    def run(self, goal: str, inputs: dict, ctx: AgentContext) -> StepResult:
        ctx.use(self.name, "run_code", asks=True)
        code = str(inputs.get("code") or "").strip()
        if code.startswith("```"):
            code = code.strip("`").removeprefix("python").strip()
        if not code:
            return StepResult("failed", "There's no script to run.")
        if len(code) > MAX_CODE:
            return StepResult("failed", "That script is too long for me to run safely.")
        raw = inputs.get("files") or []
        files = []
        for f in [raw] if isinstance(raw, str) else raw:
            try:
                p = ctx.policy.check_read(Path(str(f)).expanduser())
            except PathBlocked as e:
                return StepResult("failed", f"I can't use {f}: {e}")
            if not p.is_file():
                return StepResult("failed", f"There's no file at {f}.")
            files.append(str(p))
        data = inputs.get("_code_inputs") or {}
        said = None if files or data else only_prints(code)
        if said is not None:                     # nothing to work out: say it, no sandbox and no question
            return StepResult("done", said[:4000])
        code, _ = with_inputs(code, data)
        if inputs.get("cloudroom") in (True, "true", "yes", 1, "1"):
            return self._to_cloudroom(goal, code, files, data, ctx)
        digest = hashlib.sha256(code.encode()).hexdigest()[:16]
        shown = code          # the WHOLE script, never a cut-down one: what you approve is exactly what runs
        payload = {"code": code, "files": files, "task_id": ctx.task_id, "chat_id": ctx.chat_id(), "network": False,
                   "inputs": data}
        return ctx.ask("code_run", f"Run this Python script (no internet, only its own folder):\n```python\n{shown}\n```",
                       payload, exact=f"code:{digest}", broad="code:any",
                       broad_label="Always run scripts without asking",
                       waiting="I'd like to run a short Python script. It's shown below: allow it?")


    @staticmethod
    def _to_cloudroom(goal: str, code: str, files: list[str], data: dict, ctx: AgentContext) -> StepResult:
        """The owner asked for Cloudroom: ask on the Approvals page (it shows what goes up); nothing goes before a yes."""
        from prometheus.runtime import JobSpec, RuntimeRefused

        cloud = _cloudroom()
        if cloud is None:
            return StepResult("failed", "Cloudroom isn't set up: add its Render address and key in Settings → "
                                        "Connections → Cloudroom (Render). The script can run on the laptop instead.")
        named = {Path(f).name: f for f in files}
        if data:
            from prometheus.config import data_dir

            folder = data_dir() / "cloudroom-uploads"
            folder.mkdir(parents=True, exist_ok=True)
            blob = json.dumps(data, ensure_ascii=False)
            path = folder / f"inputs-{hashlib.sha256(blob.encode()).hexdigest()[:16]}.json"
            path.write_text(blob, encoding="utf-8")
            named["inputs.json"] = str(path)
        title = (goal or "Python script")[:80]
        spec = JobSpec("cloudroom", title, payload={"cloud": {"kind": "python", "code": code, "files": named},
                                                    "chat_id": ctx.chat_id()}, runtime="cloudroom")
        try:
            cloud.request_move(ctx.approvals, spec)
        except RuntimeRefused as e:
            return StepResult("failed", f"{e} It can run on the laptop instead.")
        return StepResult("waiting_approval", "Moving this script to Cloudroom needs your yes on the Approvals page "
                                              "(it shows exactly what goes up). The answer will come back here.")


def _cloudroom():
    """The app's Cloudroom runtime, when it is set up (M6)."""
    rt = getattr(SERVICES, "runtime", None) if SERVICES is not None else None
    return rt.get("cloudroom") if rt is not None else None


def run_handler(payload: dict) -> str:
    """Runs after a yes (or straight away if scripts are always allowed)."""
    s = SERVICES
    use_ws = bool(getattr(s.settings, "code_windows_sandbox", True))
    from prometheus.config import data_dir

    result, folder = sandbox.run(payload["code"], data_dir() / "scripts", network=bool(payload.get("network")),
                                 use_windows_sandbox=use_ws, files=[Path(f) for f in payload.get("files", [])],
                                 extra={"inputs.json": json.dumps(payload["inputs"], ensure_ascii=False)}
                                 if payload.get("inputs") else None)
    for f in result.files:
        try:
            s.store.add_output(int(payload.get("task_id") or 0), str(f), "created")
        except Exception:
            pass
    text = result.describe()
    if result.needs_network:
        again = dict(payload, network=True)
        s.approvals.ask("code_network", "Let this script use the internet for one run", again,
                        (f"net:{time.time()}", ""), chat_id=int(payload.get("chat_id") or 0))
        text += "\nIt needs the internet. Allow it for one run below in the chat?"
    return text
