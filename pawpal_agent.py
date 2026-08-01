import json
import os
import re
from typing import Any, Dict, List, Optional

from pawpal_system import Scheduler, to_minutes

# Directory where prompt templates live, relative to this file
PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


def _load_prompt(filename: str) -> str:
    """Load a prompt template from the prompts/ folder."""
    path = os.path.join(PROMPTS_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


class PawPalAgent:
    """
    PawPal runs a small agentic workflow to plan a day of pet care:

    1) PLAN:     gather the constraints (availability window + tasks).
    2) GENERATE: the LLM assigns a start time to each task, packed into the
                 window with no overlaps.
    3) VALIDATE: deterministic guardrail checks the plan (real tasks only,
                 inside the window, nothing overlaps). Returns error strings.
    4) REVISE:   if there are errors, re-run GENERATE feeding the errors back.
    5) DONE:     return the valid plan, or fall back to a deterministic
                 scheduler if the LLM never produces one.

    The client should implement:  complete(system_prompt, user_prompt) -> str
    (GeminiClient in production, MockClient offline). Pass None for
    fallback-only behavior.
    """

    def __init__(self, client: Optional[Any] = None, max_revisions: int = 3):
        self.client = client
        self.max_revisions = max_revisions
        self.logs: List[Dict[str, str]] = []

    # ----------------------------
    # Public API / orchestration
    # ----------------------------
    def run(self, tasks: List[Any], window_start: str, window_end: str) -> Dict[str, Any]:
        """Drive the whole loop and return the final plan plus a trace.

        Returns a dict:
            {
              "schedule": [{"task", "time", "reason", "duration_minutes"}, ...],
              "summary":  str,
              "valid":    bool,
              "used_fallback": bool,   # did we fall back to the deterministic path?
              "revisions": int,        # how many revise passes it took
              "logs": [{"step", "message"}, ...],
            }
        """
        self.logs = []
        constraints = self.plan(tasks, window_start, window_end)  # PLAN

        errors: Optional[List[str]] = None
        attempt = 0
        for attempt in range(self.max_revisions + 1):
            proposed = self.generate(tasks, constraints, errors)  # GENERATE / REVISE
            if not proposed:
                # No usable LLM output -> stop looping and fall back.
                break

            errors = self.validate(proposed, tasks, window_start, window_end)  # VALIDATE
            if not errors:
                self._log(
                    "VALIDATE",
                    "Plan passed all checks — no overlaps and everything fits the window.",
                )
                enriched = self._attach_durations(proposed, tasks)
                self._log("DONE", f"Valid plan produced after {attempt} revision(s).")
                return self._finish(enriched, valid=True, used_fallback=False, revisions=attempt)

            self._log(
                "VALIDATE",
                f"Found {len(errors)} problem(s); revising. " + " ".join(errors),
            )

        # Exhausted retries (or no LLM) -> deterministic fallback.
        fallback = self._fallback_plan(tasks, window_start, window_end)
        return self._finish(fallback, valid=True, used_fallback=True, revisions=attempt)

    # ----------------------------
    # Workflow steps
    # ----------------------------
    def plan(self, tasks: List[Any], window_start: str, window_end: str) -> Dict[str, Any]:
        """PLAN: assemble a constraints brief for the generator."""
        pending = [t for t in tasks if not t.completed]
        total_minutes = to_minutes(window_end) - to_minutes(window_start)
        constraints = {
            "window_start": window_start,
            "window_end": window_end,
            "total_minutes": total_minutes,
            "task_count": len(pending),
            "total_task_minutes": sum(t.duration_minutes for t in pending),
        }
        self._log(
            "PLAN",
            f"Planning {len(pending)} task(s) into {window_start}-{window_end} "
            f"({total_minutes} min available).",
        )
        return constraints

    def generate(
        self,
        tasks: List[Any],
        constraints: Dict[str, Any],
        prior_errors: Optional[List[str]] = None,
    ) -> List[Dict[str, str]]:
        """GENERATE (or REVISE if prior_errors): ask the LLM to assign a start
        time to each task. Returns a list of {"task", "time", "reason"} dicts,
        or [] if the LLM can't be called / fails / returns unparseable output
        (which tells run() to fall back)."""
        step = "REVISE" if prior_errors else "GENERATE"

        if not self._can_call_llm():
            self._log(step, "No LLM available; deferring to deterministic fallback.")
            return []

        self._log(step, "Asking the LLM for a schedule.")

        # Only pending tasks, described in a shape the model can plan around.
        pending = [t for t in tasks if not t.completed]
        task_payload = [
            {
                "description": t.description,
                "duration_minutes": t.duration_minutes,
                "frequency": t.frequency,
            }
            for t in pending
        ]

        # Load prompt templates; missing templates are non-fatal -> fallback.
        try:
            system_prompt = _load_prompt("generator_system.txt")
            template_name = "reviser_user.txt" if prior_errors else "generator_user.txt"
            user_template = _load_prompt(template_name)
        except FileNotFoundError as e:
            self._log(step, f"Prompt template missing ({e.filename}). Falling back.")
            return []

        user_prompt = (
            user_template.replace("{{TASKS}}", json.dumps(task_payload, indent=2))
            .replace("{{CONSTRAINTS}}", json.dumps(constraints, indent=2))
            .replace("{{ERRORS}}", json.dumps(prior_errors or [], indent=2))
        )

        try:
            raw = self.client.complete(system_prompt=system_prompt, user_prompt=user_prompt)
        except Exception as e:
            self._log(step, f"API error: {e}. Falling back.")
            return []

        schedule = self._parse_schedule_json(raw)
        if schedule is None:
            self._log(step, "LLM output was not parseable JSON. Falling back.")
            return []

        self._log(step, f"LLM proposed {len(schedule)} scheduled task(s).")
        return schedule

    def validate(
        self,
        proposed: List[Dict[str, str]],
        tasks: List[Any],
        window_start: str,
        window_end: str,
    ) -> List[str]:
        """VALIDATE (deterministic guardrail). Returns a list of human-readable
        error strings (empty == valid). Those same strings are fed back to the
        LLM on the next REVISE pass.

        Checks:
          1. every "task" matches a real, pending task (no hallucinations)
          2. every "time" is a valid HH:MM inside the window
          3. task fits: start + duration does not run past window_end
          4. no two tasks' time+duration intervals overlap -- delegated to
             Scheduler.find_overlaps, the shared (tested) overlap rule
        """
        errors: List[str] = []
        by_desc = {t.description: t for t in tasks if not t.completed}
        win_start = to_minutes(window_start)
        win_end = to_minutes(window_end)

        intervals: List[tuple] = []  # (start_min, end_min, label)
        for item in proposed:
            desc = item.get("task", "")
            time = item.get("time", "")

            task = by_desc.get(desc)
            if task is None:
                errors.append(f"'{desc}' is not one of the owner's pending tasks.")
                continue

            if not self._is_valid_time(time):
                errors.append(f"'{desc}' has an invalid time '{time}' (expected HH:MM).")
                continue

            start = to_minutes(time)
            if start < win_start:
                errors.append(
                    f"'{desc}' at {time} starts before the window opens ({window_start})."
                )
            end = start + task.duration_minutes
            if end > win_end:
                errors.append(
                    f"'{desc}' at {time} runs {task.duration_minutes} min and ends after "
                    f"the window closes ({window_end})."
                )
            intervals.append((start, end, f"{desc} at {time}"))

        # 4. overlap check -- reuse the Scheduler's shared rule
        errors.extend(Scheduler.find_overlaps(intervals))

        return errors

    # ----------------------------
    # Deterministic fallback
    # ----------------------------
    def _fallback_plan(self, tasks: List[Any], window_start: str, window_end: str) -> List[Dict[str, Any]]:
        """Deterministic path: delegate to Scheduler.pack_into_window (the
        shared greedy packer) and annotate each placement with a reason.
        Always returns a valid, non-overlapping schedule."""
        self._log("DONE", "Falling back to the deterministic scheduler.")
        placed = Scheduler.pack_into_window(tasks, window_start, window_end)
        for item in placed:
            item["reason"] = "Placed in order to fit the available window."
        return placed

    # ----------------------------
    # Parsing + utilities
    # ----------------------------
    def _parse_schedule_json(self, text: str) -> Optional[List[Dict[str, str]]]:
        """Tolerant parse of the LLM's schedule. Accepts either a bare JSON
        array of items, or an object like {"schedule": [...], "summary": ...}."""
        text = self._strip_code_fences(text).strip()

        parsed = self._try_json_loads(text)
        if parsed is None:
            array_str = self._extract_first_json_array(text)
            if array_str:
                parsed = self._try_json_loads(array_str)

        if isinstance(parsed, dict):
            parsed = parsed.get("schedule", [])
        if isinstance(parsed, list):
            return self._normalize_schedule(parsed)
        return None

    def _normalize_schedule(self, arr: List[Any]) -> List[Dict[str, str]]:
        """Coerce each item into a {"task", "time", "reason"} dict of strings."""
        schedule: List[Dict[str, str]] = []
        for item in arr:
            if not isinstance(item, dict):
                continue
            schedule.append(
                {
                    "task": str(item.get("task", "")).strip(),
                    "time": str(item.get("time", "")).strip(),
                    "reason": str(item.get("reason", "")).strip(),
                }
            )
        return schedule

    def _attach_durations(self, schedule: List[Dict[str, str]], tasks: List[Any]) -> List[Dict[str, Any]]:
        """Enrich a validated schedule with each task's duration_minutes so the
        UI can show it without re-looking-up the source tasks."""
        by_desc = {t.description: t for t in tasks}
        enriched: List[Dict[str, Any]] = []
        for item in schedule:
            task = by_desc.get(item.get("task", ""))
            enriched.append(
                {**item, "duration_minutes": task.duration_minutes if task else None}
            )
        return enriched

    def _finish(
        self,
        schedule: List[Dict[str, Any]],
        valid: bool,
        used_fallback: bool,
        revisions: int,
    ) -> Dict[str, Any]:
        """Package the final result dict returned by run()."""
        planned_minutes = sum(item.get("duration_minutes") or 0 for item in schedule)
        return {
            "schedule": schedule,
            "summary": f"{len(schedule)} task(s) planned using {planned_minutes} minute(s).",
            "valid": valid,
            "used_fallback": used_fallback,
            "revisions": revisions,
            "logs": self.logs,
        }

    # --- generic JSON/text helpers (unchanged from the BugHound scaffold) ---
    def _try_json_loads(self, s: str) -> Any:
        try:
            return json.loads(s)
        except Exception:
            return None

    def _extract_first_json_array(self, s: str) -> Optional[str]:
        start = s.find("[")
        if start == -1:
            return None
        depth = 0
        for i in range(start, len(s)):
            if s[i] == "[":
                depth += 1
            elif s[i] == "]":
                depth -= 1
                if depth == 0:
                    return s[start : i + 1]
        return None

    def _strip_code_fences(self, text: str) -> str:
        text = text.strip()
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
        if match:
            return match.group(1)
        return text

    def _can_call_llm(self) -> bool:
        return self.client is not None and hasattr(self.client, "complete")

    def _log(self, step: str, message: str) -> None:
        self.logs.append({"step": step, "message": message})

    # --- time helpers ---
    @staticmethod
    def _is_valid_time(value: Any) -> bool:
        if not isinstance(value, str) or ":" not in value:
            return False
        parts = value.split(":")
        if len(parts) != 2:
            return False
        hours, minutes = parts
        return (
            hours.isdigit()
            and minutes.isdigit()
            and 0 <= int(hours) < 24
            and 0 <= int(minutes) < 60
        )
