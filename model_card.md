# PawPal+ — Model Card & Responsible-AI Reflection

> Reflection for the PawPal+ pet-care planning agent. The system uses Google
> Gemini to assign start times to pet-care tasks, wrapped in a deterministic
> validate-and-fallback loop. See [README.md](README.md) for how it works.

<!--
HOW TO USE THIS FILE: each section below has a heading (keep these) and a few
italic talking-point prompts (replace these with your own writing, then delete
the hint bullets). Write in your own voice — a few honest sentences per section
is plenty.
-->

## System at a glance

<!--
- Model used: Google Gemini (gemini-flash-lite-latest), temperature 0.2
- Purpose: assign a start time to each pet-care task within an availability window
- Inputs: task descriptions + durations + frequency, and a free-time window
- Outputs: a validated, non-overlapping daily schedule with a short reason per task
- Safety layer: deterministic validate() + rule-based fallback scheduler
-->

## 1. Limitations & Biases

*Talking points to consider:*
- *Priority bias baked into the prompt:* the generator ranks health (meds/feeding) > exercise (walks) > enrichment/grooming/play. Whose assumption is that, and when would it be wrong for a real owner?
- *The deterministic fallback is NOT priority-aware* — it packs tasks in the order they were added and drops whatever doesn't fit. What does that mean for the plan quality when the AI can't run?
- *Non-determinism:* the same tasks + window can produce different schedules on different runs. How does that affect trust/repeatability?
- *Narrow inputs:* single day only, 24-hour HH:MM, no time zones, no dates beyond "today," no notion of which tasks *must* happen vs. are optional.
- *Validation checks structure, not judgment:* it confirms no overlaps and everything fits the window, but not whether the plan is actually *good* for the pet.
- *Underlying model bias:* Gemini's training data / general LLM biases you can't see.

## 2. Potential for Misuse & Prevention

*Talking points to consider:*
- *Over-reliance on timing for real care* (e.g. medication times): the app schedules *when* to do tasks but gives no medical/veterinary advice. Why is trusting it blindly a risk, and how does your design push back? (human review, visible reasoning + agent trace, "you decide" framing.)
- *How the human-in-the-loop guardrail helps:* the user always reviews the final schedule and can edit tasks/window and re-run — the AI never acts autonomously.
- *Deterministic validation as a safety net:* even a misbehaving model can't produce an overlapping or impossible schedule that reaches the user.
- *API-key / data handling:* the `.env` key is git-ignored, not committed; task data is sent to Google's API — worth naming as a privacy consideration.
- *Scope limits reduce harm:* it's a low-stakes planning tool, not a decision-maker — say so.

## 3. What Surprised Me While Testing Reliability

*Talking points to consider:*
- *The tight-window case:* the AI kept overflowing the window and used all 3 revisions before the validator forced the fallback — did that surprise you? (see README Example 2.)
- *How often the model needed the guardrail* vs. got it right first try (0 revisions on the normal case).
- *Anything about the JSON output* — did it need cleaning/parsing, code fences, etc.?
- *The value of feeding errors back:* did the REVISE step actually fix problems, or did the model repeat them?
- *One concrete "huh, I didn't expect that" moment* from your own runs.

## 4. Collaboration with AI During This Project

*Describe how you worked with AI (design, refactoring, debugging), then give the two required examples:*

### 4a. One helpful AI suggestion
*Talking points to consider:*
- *A specific moment the AI genuinely improved the project* — e.g. refactoring the pet-specific methods (complete_walk / eat_meal) into a single general `Task` + `build_plan`, or centralizing the overlap rule in one shared `find_overlaps` function used by both the conflict checker and the validator.
- *Why it was a good call and what you kept.*

### 4b. One flawed or incorrect AI suggestion
*Talking points to consider:*
- *A specific moment the AI got it wrong and you overrode it* — e.g. the original conflict-detection logic only compared exact start times and ignored the task's duration and the due date, so it missed real overlaps (and could flag tasks on different days). 
- *How you caught it (reading/testing the code) and what you changed instead.*
- *The takeaway:* the lead developer has to understand and verify AI output, not accept it at face value.
