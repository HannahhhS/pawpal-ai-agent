"""PawPal+ core system — class skeletons.

Generated from diagrams/uml.mmd. These are stubs only: names, attributes,
and empty method bodies. No scheduling logic yet — that comes next.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta


def to_minutes(hhmm: str) -> int:
    """Convert a 24-hour "HH:MM" string into minutes past midnight."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def to_hhmm(minutes: int) -> str:
    """Convert minutes past midnight back into a zero-padded "HH:MM" string."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@dataclass
class Task:
    """A single pet care task (walk, feeding, meds, etc.)."""

    description: str
    # `time` is optional now: "" means "unassigned — the planner will fill it
    # in." A user can still pass an explicit "HH:MM" to *pin* a task to a fixed
    # time, which the agent treats as a hard constraint. frequency/duration also
    # carry defaults so the only required field is `description`, which keeps
    # every existing positional Task(desc, time, freq, dur) call working.
    time: str = ""
    frequency: str = "daily"
    duration_minutes: int = 0
    completed: bool = False
    # ISO "YYYY-MM-DD" the task is due. Defaults to today; pass an explicit
    # date to schedule a task for a future day. default_factory (not a plain
    # default) so each task gets the *current* day at creation time, not the
    # day this module was first imported.
    due_date: str = field(default_factory=lambda: date.today().isoformat())

    def mark_done(self) -> None:
        """Mark this task as completed."""
        self.completed = True

    def next_occurrence(self) -> "Task | None":
        """Build the next repeat of this task, or None if it doesn't repeat.

          daily  -> due today + 1 day
          weekly -> due today + 7 days
          anything else (e.g. "monthly", one-off) -> None

        timedelta does the date math so month/year rollovers are handled
        for us (e.g. 2026-07-31 + 1 day -> 2026-08-01). The new task is a
        fresh, incomplete copy with its due_date moved forward.
        """
        if self.frequency == "daily":
            step = timedelta(days=1)
        elif self.frequency == "weekly":
            step = timedelta(weeks=1)
        else:
            return None

        next_date = date.today() + step
        return Task(
            description=self.description,
            time=self.time,
            frequency=self.frequency,
            duration_minutes=self.duration_minutes,
            completed=False,
            due_date=next_date.isoformat(),
        )


@dataclass
class Pet:
    """A pet and the care tasks that belong to it."""

    name: str
    age: int
    species: str
    tasks: list[Task] = field(default_factory=list)

    def add_task(self, task: Task) -> None:
        """Add a care task to this pet."""
        self.tasks.append(task)

    def list_tasks(self) -> list[Task]:
        """Return this pet's tasks."""
        return self.tasks

    def mark_task_complete(self, task: Task) -> "Task | None":
        """Mark a task done and auto-schedule its next occurrence.

        For a daily/weekly task this creates a fresh copy dated for the
        next time and adds it to this pet's list, so recurring care never
        falls off the schedule. Returns the new task (or None if the task
        doesn't repeat).
        """
        task.mark_done()
        upcoming = task.next_occurrence()
        if upcoming is not None:
            self.add_task(upcoming)
        return upcoming


@dataclass
class Owner:
    """A pet owner, their preferences, and the pets they own."""

    name: str
    preferences: dict = field(default_factory=dict)
    pets: list[Pet] = field(default_factory=list)

    def add_pet(self, pet: Pet) -> None:
        """Add a pet to this owner."""
        self.pets.append(pet)

    def set_preference(self, key: str, value) -> None:
        """Set a single owner preference."""
        self.preferences[key] = value

    def all_tasks(self) -> list[Task]:
        """Return every task across all of this owner's pets.

        This is how the Scheduler gets its data: instead of reaching into
        each pet's task list itself, it asks the Owner for one flat list.
        """
        tasks: list[Task] = []
        for pet in self.pets:
            tasks.extend(pet.tasks)
        return tasks

    def tasks_for_pet(self, pet_name: str) -> list[Task]:
        """Return just one pet's tasks — the "filter by pet name" view.

        Walks the owner's pets, and when it finds the one whose name
        matches, hands back that pet's task list. Returns an empty list
        if no pet has that name.
        """
        for pet in self.pets:
            if pet.name == pet_name:
                return pet.tasks
        return []


class Scheduler:
    """Builds a daily care plan from a set of tasks and constraints."""

    @staticmethod
    def sort_by_time(tasks: list[Task]) -> list[Task]:
        """Return the tasks ordered earliest-first by their start time.

        Uses sorted() with a lambda key that pulls each task's `time`.
        Zero-padded "HH:MM" strings compare in chronological order as
        plain text (e.g. "08:00" < "09:30"), so no conversion is needed.
        sorted() returns a new list and leaves the input untouched.
        """
        return sorted(tasks, key=lambda t: t.time)

    @staticmethod
    def find_overlaps(intervals: list[tuple]) -> list[str]:
        """Core overlap check. `intervals` is a list of (start_min, end_min,
        label) tuples; returns one warning per overlapping pair.

        This is the single source of truth for "do two time ranges clash?" —
        both find_conflicts (below) and the agent's validate() call it, so the
        rule lives in exactly one tested place.
        """
        warnings: list[str] = []
        ordered = sorted(intervals)
        for i, (a_start, a_end, a_label) in enumerate(ordered):
            for b_start, b_end, b_label in ordered[i + 1:]:
                # Two half-open intervals overlap when each starts before the
                # other ends. This catches durations, not just equal start
                # times — e.g. an 08:30 walk (45 min) vs a 09:00 feeding.
                if b_start < a_end and a_start < b_end:
                    warnings.append(f"'{a_label}' overlaps with '{b_label}'.")
        return warnings

    @staticmethod
    def find_conflicts(tasks: list[Task]) -> list[str]:
        """Return a warning for every pair of tasks whose time ranges overlap.

        Duration-aware: two tasks conflict when they fall on the same day AND
        their time+duration intervals overlap — not merely when they share an
        exact start time (the old behavior). Matching the day still matters, so
        an 08:30 task today and an 08:30 task tomorrow don't clash. Tasks with
        no assigned time ("") are skipped. Delegates the actual overlap test to
        find_overlaps so the rule isn't duplicated.
        """
        by_day: dict[str, list[tuple]] = {}
        for task in tasks:
            if not task.time:
                continue  # unassigned tasks can't conflict yet
            start = to_minutes(task.time)
            label = f"{task.description} ({task.time})"
            by_day.setdefault(task.due_date, []).append(
                (start, start + task.duration_minutes, label)
            )

        warnings: list[str] = []
        for intervals in by_day.values():
            warnings.extend(Scheduler.find_overlaps(intervals))
        return warnings

    @staticmethod
    def pack_into_window(tasks: list[Task], window_start: str, window_end: str) -> list[dict]:
        """Greedily place pending tasks sequentially into [window_start,
        window_end), assigning each a start time so nothing overlaps.

        Returns a list of {"task", "time", "duration_minutes"} dicts. This is
        the deterministic counterpart to the LLM planner: the agent's fallback
        calls it, and it's always a valid (if simple) schedule. Same greedy
        "fit tasks until the budget runs out" idea as build_plan, but it
        assigns the times (the window model has no per-task times to sort by).
        """
        pending = [t for t in tasks if not t.completed]
        cursor = to_minutes(window_start)
        end = to_minutes(window_end)

        placed: list[dict] = []
        for task in pending:
            if cursor + task.duration_minutes > end:
                continue  # doesn't fit the remaining window
            placed.append(
                {
                    "task": task.description,
                    "time": to_hhmm(cursor),
                    "duration_minutes": task.duration_minutes,
                }
            )
            cursor += task.duration_minutes
        return placed

    def build_plan(self, tasks: list[Task], available_minutes: int, start_time: str) -> list[Task]:
        """Choose and order tasks into a day's plan within the time budget.

        Rules:
          1. Skip tasks that are already completed — no need to plan them.
          2. Only include tasks scheduled at or after `start_time`.
          3. Do earlier tasks first (sorted by their `time`).
          4. Add tasks until the time budget runs out; skip ones that don't fit.

        `time` and `start_time` are expected as 24-hour "HH:MM" strings
        (e.g. "08:00"), which sort correctly as plain text.

        Returns the ordered list of tasks that made it into the plan.
        """
        # Rules 1 & 2: only plan tasks that still need doing and aren't too early.
        pending = [t for t in tasks if not t.completed and t.time >= start_time]

        # Rule 3: earlier tasks first.
        pending.sort(key=lambda t: t.time)

        # Rule 4: greedily fit tasks into the available time budget.
        plan: list[Task] = []
        remaining = available_minutes
        for task in pending:
            if task.duration_minutes <= remaining:
                plan.append(task)
                remaining -= task.duration_minutes

        return plan
