import streamlit as st
from dotenv import load_dotenv

from pawpal_system import Owner, Pet, Task, Scheduler, to_minutes
from pawpal_agent import PawPalAgent

# Load GEMINI_API_KEY (and anything else) from a local .env file so the
# GeminiClient can read it via os.getenv. Safe to call when there's no .env.
load_dotenv()

st.set_page_config(page_title="PawPal+", page_icon="🐾", layout="centered")

st.title("🐾 PawPal+")

st.markdown(
    """
Welcome to **PawPal+**, a pet-care planning assistant.

Add your pets and their care tasks, give PawPal a window of free time, and it
builds a conflict-free daily schedule for you — using an **AI agent that plans,
checks its own work, and revises** until the plan is valid (with a deterministic
fallback when the AI is unavailable).
"""
)

with st.expander("Scenario", expanded=True):
    st.markdown(
        """
**PawPal+** is a pet care planning assistant. It helps a pet owner plan care tasks
for their pet(s) based on constraints like time, priority, and preferences.

You will design and implement the scheduling logic and connect it to this Streamlit UI.
"""
    )

with st.expander("What you need to build", expanded=True):
    st.markdown(
        """
At minimum, your system should:
- Represent pet care tasks (what needs to happen, how long it takes, priority)
- Represent the pet and the owner (basic info and preferences)
- Build a plan/schedule for a day that chooses and orders tasks based on constraints
- Explain the plan (why each task was chosen and when it happens)
"""
    )


def build_client():
    """Return (client, error). A live GeminiClient when the key + package are
    available, otherwise (None, reason) so the agent falls back to deterministic
    scheduling. GeminiClient raises if GEMINI_API_KEY is missing or google-genai
    isn't installed, so a failure here just means 'run offline'."""
    try:
        from llm_client import GeminiClient

        return GeminiClient(), None
    except Exception as e:
        return None, str(e)


def looks_like_time(value: str) -> bool:
    """Cheap 'HH:MM' sanity check for the availability-window inputs."""
    return PawPalAgent._is_valid_time(value)


st.divider()

# --- Owner (persisted in the session so it survives every re-run) ---
owner_name = st.text_input("Owner name", value="Jordan")

if "owner" not in st.session_state:
    st.session_state.owner = Owner(owner_name)

owner = st.session_state.owner
owner.name = owner_name  # keep the owner's name in sync with the input

st.subheader("Add a Pet")
with st.form("add_pet_form"):
    pet_name = st.text_input("Pet name", value="Mochi")
    pet_age = st.number_input("Age", min_value=0, max_value=40, value=3)
    pet_species = st.selectbox("Species", ["dog", "cat", "other"])
    if st.form_submit_button("Add pet"):
        owner.add_pet(Pet(pet_name, int(pet_age), pet_species))
        st.success(f"Added {pet_name}!")

if owner.pets:
    st.write("Current pets:")
    for pet in owner.pets:
        st.write(f"- **{pet.name}** ({pet.species}, age {pet.age}) — {len(pet.tasks)} task(s)")
else:
    st.info("No pets yet. Add one above.")

st.divider()

st.subheader("Add a Task")
if not owner.pets:
    st.info("Add a pet first, then you can give it tasks.")
else:
    with st.form("add_task_form"):
        # Choose which pet this task belongs to.
        pet_names = [pet.name for pet in owner.pets]
        chosen_pet_name = st.selectbox("For which pet?", pet_names)

        # No time field anymore — the AI planner assigns each task a time, so
        # the owner only says *what* the task is and *how long* it takes.
        description = st.text_input("Task description", value="Morning walk")
        col1, col2 = st.columns(2)
        with col1:
            frequency = st.selectbox("Frequency", ["daily", "weekly", "monthly"])
        with col2:
            duration = st.number_input("Duration (minutes)", min_value=1, max_value=240, value=20)

        if st.form_submit_button("Add task"):
            # Find the chosen pet object, then let it add its own task.
            # `time` is left unset ("") — the planner fills it in later.
            chosen_pet = next(pet for pet in owner.pets if pet.name == chosen_pet_name)
            chosen_pet.add_task(
                Task(description, frequency=frequency, duration_minutes=int(duration))
            )
            st.success(f"Added '{description}' to {chosen_pet_name}!")

st.divider()

st.subheader("Build Schedule")

# Filter by pet: "All pets" uses every task; a specific pet uses tasks_for_pet().
pet_filter = st.selectbox(
    "Plan for", ["All pets"] + [pet.name for pet in owner.pets]
)

col_a, col_b = st.columns(2)
with col_a:
    window_start = st.text_input("Free from (HH:MM)", value="08:00")
with col_b:
    window_end = st.text_input("until (HH:MM)", value="10:00")

# The toggle lets you compare the AI planner against the plain deterministic
# packer. AI on = the agentic loop (plan/generate/validate/revise/done);
# off = Scheduler.pack_into_window with no LLM at all.
use_ai = st.toggle(
    "🤖 Use AI planner", value=True, help="Off = plain deterministic packing, no LLM."
)

if st.button("Generate schedule"):
    # Apply the pet filter before scheduling.
    if pet_filter == "All pets":
        all_tasks = owner.all_tasks()
    else:
        all_tasks = owner.tasks_for_pet(pet_filter)

    # --- Guardrail: sanity-check the availability window before planning ---
    if not (looks_like_time(window_start) and looks_like_time(window_end)):
        st.error("Enter the window as 24-hour HH:MM, e.g. 08:00 and 10:00.")
    elif to_minutes(window_end) <= to_minutes(window_start):
        st.error("The 'until' time must be later than the 'free from' time.")
    elif not all_tasks:
        st.warning("No tasks to plan yet. Add some tasks above.")
    else:
        schedule = []
        summary = ""

        if use_ai:
            # Build a live Gemini client if we can; otherwise the agent runs its
            # deterministic fallback so the app still works offline.
            client, err = build_client()
            if client is None:
                st.info(f"AI planner unavailable — running the deterministic fallback. ({err})")

            result = PawPalAgent(client=client).run(all_tasks, window_start, window_end)
            schedule = result["schedule"]
            summary = result["summary"]

            # Status line makes the validator + fallback visible to the owner.
            if result["used_fallback"]:
                st.warning(
                    "⚠️ The AI couldn't produce a valid plan (or was unavailable), "
                    "so PawPal fell back to the deterministic scheduler."
                )
            else:
                st.success(
                    f"✅ AI planner produced a validated schedule "
                    f"in {result['revisions']} revision(s)."
                )

            # Show the loop's step-by-step trace so the agentic workflow is visible.
            with st.expander("🔍 How the plan was made (agent trace)"):
                for log in result["logs"]:
                    st.markdown(f"**{log['step']}** — {log['message']}")
        else:
            # Deterministic path: the same greedy packer the agent falls back to.
            placed = Scheduler.pack_into_window(all_tasks, window_start, window_end)
            schedule = [
                {**item, "reason": "Placed in order to fit the window."} for item in placed
            ]
            summary = f"{len(schedule)} task(s) packed deterministically (AI off)."
            st.success("Built a schedule with the deterministic packer (AI planner off).")

        st.markdown("### Today's Schedule")
        if not schedule:
            st.warning(
                "Nothing fits the window. Widen the availability window, "
                "or shorten/remove tasks."
            )
        else:
            # Table view of the planned day, including the planner's reasoning.
            rows = [
                {
                    "Time": item["time"],
                    "Task": item["task"],
                    "Duration (min)": item.get("duration_minutes"),
                    "Why": item.get("reason", ""),
                }
                for item in schedule
            ]
            st.table(rows)

            if summary:
                st.caption(summary)

            # Surface any tasks that couldn't be fit into the window, so a
            # partial plan is never silently misleading. Both the AI planner and
            # the deterministic packer legitimately DROP tasks that don't fit --
            # this tells the owner exactly which ones and why.
            scheduled_names = {item["task"] for item in schedule}
            dropped = [
                t
                for t in all_tasks
                if not t.completed and t.description not in scheduled_names
            ]
            if dropped:
                names = ", ".join(
                    f"'{t.description}' ({t.duration_minutes} min)" for t in dropped
                )
                st.warning(
                    f"⚠️ {len(dropped)} task(s) didn't fit the window and were left "
                    f"out: {names}. Widen the availability window to include them."
                )
