# PawPal+ (Module 2 Project)



## Original Project

PawPal+ began as my **Module 2 project**, an object-oriented pet-care planner built from a UML design (`Owner`, `Pet`, `Task`, `Scheduler`). Its original goal was to let a pet owner add pets and care tasks and then generate a sorted daily schedule, with supporting logic for conflict detection, task filtering by pet, and recurring tasks. This module extends that foundation with an AI layer that assigns the task times itself instead of relying on the owner to schedule everything by hand. Previously, the owner had to input the exact time for a task. Now the AI plans it in the time frame given by the owner. 

## Summary 

**PawPal+** turns a list of pet-care tasks and a window of free time into a realistic, conflict-free daily schedule. The owner says *what* needs doing ("30-min walk, 10-min feeding, 5-min meds") and *when they're free* (08:00–10:00). an AI agent assigns each task a start time, checks its own work, and revises until the plan is valid — falling back to a deterministic scheduler if the AI is unavailable.


## Scenario

A busy pet owner needs help staying consistent with pet care. They want an assistant that can:

- Track pet care tasks (walks, feeding, meds, enrichment, grooming, etc.)
- Consider constraints (time available, priority, owner preferences)
- Produce a daily plan and explain why it chose that plan

Your job is to design the system first (UML), then implement the logic in Python, then connect it to the Streamlit UI.

## What you will build

Your final app should:

- Let a user enter basic owner + pet info
- Let a user add/edit tasks (duration + priority at minimum)
- Generate a daily schedule/plan based on constraints and priorities
- Display the plan clearly (and ideally explain the reasoning)
- Include tests for the most important scheduling behaviors

## Getting started

### Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### API key (for the AI planner)

The AI planner uses Google Gemini. Create a file named `.env` in the project
root with your key:

```
GEMINI_API_KEY=your_key_here
```

This is optional: **without** a key the app still runs — it automatically falls
back to the deterministic scheduler (see the AI feature section below).

### Run the app

```bash
streamlit run app.py   # interactive UI
py main.py             # quick terminal demo of the core classes
```

## 🤖 AI Feature: Agentic Workflow

PawPal+'s advanced feature is an **agentic workflow** in
[`pawpal_agent.py`](pawpal_agent.py). Instead of just asking the model for a
schedule and trusting it, the agent plans, acts, and checks its own work in a
loop:

1. **PLAN** — gather the constraints (availability window + pending tasks).
2. **GENERATE** — the LLM assigns each task a start time, packed into the window.
3. **VALIDATE** — a deterministic guardrail checks the plan, real tasks only,
   inside the window, and no conflicts. It returns plain-English error strings.
4. **REVISE** — if there are errors, they're fed *back* to the LLM and it tries
   again (up to 3 times).
5. **DONE** — return the validated plan, or fall back to the deterministic
   `Scheduler.pack_into_window` if the LLM never produces a valid one.

This is fully integrated into the app, [`app.py`](app.py) calls
`PawPalAgent.run()` and the returned plan is the schedule shown to the user.
The UI also displays the step-by-step **agent trace** so you can watch the
loop's decisions, and shows whether the fallback was used.

## Architecture Overview

The system diagram lives in [`diagrams/architecture.mmd`](diagrams/architecture.mmd) (rendered preview: [`diagrams/architecture.png`](diagrams/architecture.png)). It shows how data flows through the app:

**User Input → PawPal Agent → Gemini (generate) → Python Validation → Final Schedule → User review**

In user input, the owner enters pet information, tasks, and a window in which they are free in the UI. The AI does the workflow and gathers the constraints. The Gemini API proposes a start time for each task. After that, there is python validation to mak sure there are no conflicts that are occuring. On a failure, it looops back to Gemini and gemini tries to resolve the issue. If the issue is resolved or there are no errors, the plan is passed through and shown to user. If not, the app uses the fallback planner if the AI cant work or is unavailable. The user can see the final schedule and the AI reasoning and edit tasks as needed. 


The class-level design (attributes and methods) is documented separately in
[`diagrams/uml.mmd`](diagrams/uml.mmd).

### Suggested workflow

1. Read the scenario carefully and identify requirements and edge cases.
2. Draft a UML diagram (classes, attributes, methods, relationships).
3. Convert UML into Python class stubs (no logic yet).
4. Implement scheduling logic in small increments.
5. Add tests to verify key behaviors.
6. Connect your logic to the Streamlit UI in `app.py`.
7. Refine UML so it matches what you actually built.

## 🖥️ Sample Output

Paste a sample of your app's CLI or Streamlit output here so a reader can see what a generated plan looks like:

```
# e.g.:
# Daily plan for Biscuit (Golden Retriever):
#   08:00 — Morning walk (30 min) [priority: high]
#   09:00 — Feeding (10 min) [priority: high]
#   ...
```
=== Today's Schedule ===
  08:00  Morning feeding (10 min)
  08:15  Litter box scoop (5 min)
  08:30  Long walk (45 min)
  09:30  Give meds (5 min)

## 🔎 Sample Interactions

Three examples of what you give PawPal+ and what it returns. *(Paste your own
outputs from the app / agent trace into the "Output" blocks below.)*

### Example 1 — A normal day (AI planner)

**Input:** Tasks = Morning walk (30 min), Feeding (10 min), Give meds (5 min);
Window = 08:00–10:00

**Output:**
```
🔍 How the plan was made (agent trace)

PLAN — Planning 3 task(s) into 08:00-10:00 (120 min available).

GENERATE — Asking the LLM for a schedule.

GENERATE — LLM proposed 3 scheduled task(s).

VALIDATE — Plan passed all checks — no overlaps and everything fits the window.

DONE — Valid plan produced after 0 revision(s).

Today's Schedule
 	Time	Task	Duration (min)	Why
0	08:00	meds	10	Meds first thing to ensure health priority is met.
1	08:35	feeding	10	Feeding scheduled shortly after morning medication.
2	09:30	Morning walk	30	Walk placed later allowing digestion time before finishing near the window end.
3 task(s) planned using 50 minute(s).
```

### Example 2 — More tasks than time (falls back to deterministic packing)

**Input:** Tasks = Feeding (20 min), Morning walk (45 min), Grooming (30 min),
Playtime (20 min); Window = 08:00–09:00 (only 60 min for 115 min of tasks)

When the tasks can't all fit, the AI can't produce a plan the validator accepts
within its retry limit (see the trace below — the walk keeps overflowing the
window), so the agent falls back to the deterministic mode, from the previous iteration of the project.  The fallback packs tasks in order and drops whatever doesn't fit and the UI lists which tasks were left out.

**Output:**
```
<!-- ⚠️ The AI couldn't produce a valid plan (or was unavailable), so PawPal fell back to the deterministic scheduler.

🔍 How the plan was made (agent trace)

PLAN — Planning 4 task(s) into 08:00-9:00 (60 min available).

GENERATE — Asking the LLM for a schedule.

GENERATE — LLM proposed 2 scheduled task(s).

VALIDATE — Found 1 problem(s); revising. 'Morning walk' at 08:25 runs 45 min and ends after the window closes (9:00).

REVISE — Asking the LLM for a schedule.

REVISE — LLM proposed 2 scheduled task(s).

VALIDATE — Found 1 problem(s); revising. 'Morning walk' at 08:20 runs 45 min and ends after the window closes (9:00).

REVISE — Asking the LLM for a schedule.

REVISE — LLM proposed 2 scheduled task(s).

VALIDATE — Found 1 problem(s); revising. 'Morning walk' at 08:20 runs 45 min and ends after the window closes (9:00).

REVISE — Asking the LLM for a schedule.

REVISE — LLM proposed 2 scheduled task(s).

VALIDATE — Found 1 problem(s); revising. 'Morning walk' at 08:20 runs 45 min and ends after the window closes (9:00).

DONE — Falling back to the deterministic scheduler.

Today's Schedule
 	Time	Task	Duration (min)	Why
0	08:00	Morning walk	45	Placed in order to fit the available window.
1 task(s) planned using 45 minute(s).

⚠️ 3 task(s) didn't fit the window and were left out: 'feeding' (20 min), 'grooming' (30 min), 'playtime' (20 min). Widen the availability window to include them.-->
```

### Example 3 — AI unavailable (deterministic fallback)

**Input:** Same as Example 1, but with the AI planner off (or no API key set)

**Output:**
```
Built a schedule with the deterministic packer (AI planner off).

Today's Schedule
 	Time	Task	Duration (min)	Why
0	08:00	Morning walk	30	Placed in order to fit the window.
1	08:30	feeding	10	Placed in order to fit the window.
2	08:40	meds	5	Placed in order to fit the window.
3 task(s) packed deterministically (AI off).
```

## 🧪 Testing PawPal+

```bash
# Run the full test suite:
py -m pytest

# Run with coverage:
pytest --cov
These tests cover core logic of the system, including scheduling tasks, adding pets, etc. It checks for conflict detection, sorting, filtering. It ensures the core functions work as expected, including edge cases, like no pets. 
```

Sample test output:

```
# collected 6 items                                                                                                                                              

tests\test_pawpal.py ......                                                                                                                              [100%]

====================================================================== 6 passed in 0.05s ======================================================================
Confidence label of 4. 
```

### Testing Summary

All 6 unit tests pass. They cover the core deterministic behavior: task completion, adding tasks to a pet, an empty-pet edge case, chronological sorting, recurring-task rollover to the next day, and the overlap/conflict rule. The LLM's output is non-deterministic, so I don't unit-test the model itself. The deterministic `validate()` step is the safety net, and the fallback guarantees a valid schedule even when the model misbehaves or is offline. the UI is verified manually.
AI planners typically value efficiency over human reasoning at times. clear prompts in the generator_system.txt file were needed

**Human evaluation of the AI planner.** Because the LLM's output is non-deterministic,
I hand-checked its behavior on a few representative runs (matching the Sample
Interactions above):

| Test Input | Evaluation Criteria | Result |
|---|---|---|
| 3 tasks, window 08:00–10:00 | Valid plan, no overlaps, all tasks fit, health task placed first | **Pass** — meds → feeding → walk, 0 revisions |
| 4 tasks (115 min), window 08:00–09:00 (60 min) | Either fit the window or fall back gracefully without a broken plan | **Pass** — AI exhausted 3 revisions, validator forced the deterministic fallback |
| Same 3 tasks, AI planner toggled off | Deterministic packer returns a valid schedule with no LLM call | **Pass** — tasks packed in order, all fit |
| No tasks added, then Generate | Handle gracefully, no crash | **Pass** — UI shows "No tasks to plan yet" warning |
| Invalid window (until ≤ from, or non-HH:MM) | Reject before planning, clear error | **Pass** — UI blocks with a validation message |

**Summary:** 6 of 6 unit tests pass, and all 5 hand-evaluated AI runs behaved as
expected. The AI planner succeeds cleanly on feasible windows (0 revisions in the
normal case) but cannot satisfy impossible ones — in an over-booked window it used
all 3 revisions and the deterministic validator correctly forced a fallback.
Reliability comes from that validate-and-fallback loop: the model is free to be
wrong, but a broken schedule can't reach the user.

## 🧠 Design Decisions

- **Agentic loop instead of a single LLM call.** Asking the model once and trusting it is fragile. The plan → generate → **validate** → revise loop lets deterministic code catch hallucinated tasks, overlaps, and out-of-window times, then feed those errors back for a fix. *Trade-off:* extra API calls and latency in exchange for reliability.
- **Deterministic fallback.** `Scheduler.pack_into_window` always returns a valid plan, so the app works with no API key, offline, or when the model repeatedly fails.
  *Trade-off:* the fallback is a simple greedy packer — it doesn't spread tasks or infer priority the way the AI does; it just guarantees *something valid*.
- **Validation is plain Python, not an LLM judge.** The guardrail is fast, free, and unit-testable, and it shares its overlap rule with the conflict checker (one source of truth). *Trade-off:* it checks structure (fit/overlap/real tasks), not subjective
  "is this a *good* plan?" — that judgment is left to the model and the human.
- **Prompts live in `prompts/*.txt`, separate from code.** Iterating on wording doesn't
  touch Python. *Trade-off:* one more place to look when debugging behavior.
- **Drop the lowest-priority task rather than overlap or overflow.** A realistic partial
  plan beats an impossible full one, and the UI clearly lists what was left out and why.
- **Streamlit `session_state`** keeps the owner/pets alive across the app's frequent
  re-runs, so adding a pet and then a task behaves as expected.

## 📝 Reflection

The AI reflection is located in model card.md. It talks about how I collaborated with AI, and helpful and flawed AI suggesstions. This project tought me how to best use an LLM, to let it do creative thinking while humans still validate using code. 


## 📐 Smarter Scheduling

> Fill in once you've implemented scheduling logic.

| Feature | Method(s) | Notes |
|---------|-----------|-------|
| Task sorting | Scheduler.sort_by_time()| sort by time, in increasing order |
| Filtering | Owner.tasks_for_pet() | filter tasks by pet name, so person can view tasks for just one pet in time order|
| Conflict handling |Scheduler.find_conflict() | flag a conflict warning of 2 tasks start at same time and day |
| Recurring tasks | Task.next_occurance() | automatically create another task due the next day for repeating tasks|

## 📸 Demo Walkthrough

Describe your app in numbered steps so a reader can follow along without watching a video:

UI has sectuons to add a pet, add a test, and build a schedule. 

Scheduling behavuors, such as conflict detection, are shown as a flag feature before generating the schedule. Results from the generate schedule are automatically sorted. 

Sample main.py

=== Conflict check ===
  WARNING: Conflict at 08:30: 'Playtime' overlaps with 'Long walk'.
=== Rex's tasks only ===
  08:30  Long walk
  09:30  Give meds
=== Mochi's tasks only ===
  08:00  Morning feeding
  08:15  Litter box scoop
  08:30  Playtime
=== Complete Rex's daily walk ===
  Marked 'Long walk' done: True
  Auto-created next 'Long walk' due 2026-07-08
=== Rex's tasks after completion ===
  [done] 08:30  Long walk  (due 2026-07-07)
  [todo] 09:30  Give meds  (due 2026-07-07)
  [todo] 08:30  Long walk  (due 2026-07-08)
=== Today's Schedule ===
  08:00  Morning feeding (10 min)
  08:15  Litter box scoop (5 min)
  08:30  Playtime (15 min)
  08:30  Long walk (45 min)
  09:30  Give meds (5 min)

1. <!-- User firsts adds their name, and a pet. User can add details like the name, age and species for a pet -->
2. <!-- User can choose a specific pet, and schedule a task for that pet.  -->
3. <!-- User can then generate a schedule that includes all the tasks for all the pets. This is displayed in a table.   -->
4. <!-- User views the completed table that is sorted aoccrding to time. -->
5. <!-- Add more steps as needed -->

**Screenshot or video** *(optional)*: <!-- Insert a screenshot or link to a demo video here -->
