"""Debate script + one-step-at-a-time runner.
State lives in PostgreSQL (the number of saved messages = the current step), so the
server stays stateless and the browser simply calls /step repeatedly."""
import re

from config import Config
from database import db_manager as db
from services import llm

P, C, J = "PRO", "CON", "JUDGE"
SCRIPT = [
    ("Topic Introduction", J, "Introduce the topic neutrally, define key terms and explain how the debate will run. Take no side."),
    ("Opening Statements", P, "Give your opening statement in support of the motion: state your position and preview your strongest points."),
    ("Opening Statements", C, "Give your opening statement against the motion: state your position and preview your strongest points."),
    ("Pros", P, "Present the clearest benefits and positive outcomes that support your side."),
    ("Cons", C, "Present the clearest harms, costs and risks that support your side."),
    ("Arguments", P, "Develop your single strongest argument with reasoning."),
    ("Arguments", C, "Develop your single strongest argument with reasoning."),
    ("Counterarguments", C, "Directly counter the PRO speaker's main argument."),
    ("Counterarguments", P, "Directly counter the CON speaker's main argument."),
    ("Cross-questioning", P, "Ask the CON speaker one sharp question that targets their weakest claim. Give a one-line setup, then the question."),
    ("Cross-questioning", C, "Answer the PRO speaker's question directly and honestly."),
    ("Cross-questioning", C, "Ask the PRO speaker one sharp question that targets their weakest claim. Give a one-line setup, then the question."),
    ("Cross-questioning", P, "Answer the CON speaker's question directly and honestly."),
    ("Cross-questioning", J, "Ask BOTH speakers one probing question that exposes an unsupported claim or a gap so far."),
    ("Cross-questioning", P, "Answer the judge's question."),
    ("Cross-questioning", C, "Answer the judge's question."),
    ("Rebuttals", C, "Rebut the strongest points PRO has made so far."),
    ("Rebuttals", P, "Rebut the strongest points CON has made so far."),
    ("Evidence and Facts", P, "Present concrete facts, data, studies or real examples that back your side. Only cite things you are confident are real."),
    ("Evidence and Facts", C, "Present concrete facts, data, studies or real examples that back your side. Only cite things you are confident are real."),
    ("Closing Statements", C, "Deliver your closing statement: summarize why your side should win."),
    ("Closing Statements", P, "Deliver your closing statement: summarize why your side should win."),
]
PHASES = list(dict.fromkeys(p for p, _, _ in SCRIPT)) + ["AI Judge Verdict"]
TOTAL = len(SCRIPT) + 1


def clip(text):
    """Enforce the one-minute budget: hard word cap, cut at a sentence end where possible."""
    text = re.sub(r"[*#_`]+", "", text).strip()
    words = text.split()
    cap = Config.MAX_WORDS_PER_TURN
    if len(words) <= cap:
        return text
    cut = " ".join(words[:cap])
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "), cut.rfind(".") if cut.endswith(".") else -1)
    return cut[: end + 1] if end > len(cut) * 0.6 else cut + "..."


def _system(name, role, topic, mine, shared):
    side = {P: "You argue FOR the motion.", C: "You argue AGAINST the motion.", J: "You are the neutral moderator and judge."}[role]
    s = (f"You are {name}, a speaker in AI Debate Arena. {side} Topic: \"{topic}\". "
         f"Style: confident, respectful, concise, evidence-driven. Plain spoken text only: no markdown, no lists, no headings. "
         f"You have one minute: at most {Config.MAX_WORDS_PER_TURN} words.")
    if mine:
        s += "\nYour own lessons from past debates:\n" + "\n".join(f"- [{m['memory_category']}] {m['memory_content']}" for m in mine)
    if shared:
        s += "\nShared knowledge from past debates:\n" + "\n".join(f"- [{m['memory_category']}] {m['memory_content']}" for m in shared)
    return s


def transcript(msgs, last=12):
    return "\n".join(f"{m['role']} ({m['agent_name']}) [{m['phase']}]: {m['content']}" for m in msgs[-last:]) or "(nothing yet)"


def agent_for(d, role):
    return {P: (d["pro_agent_id"], d["pro_name"]), C: (d["con_agent_id"], d["con_name"]),
            J: (d["judge_agent_id"], d["judge_name"])}[role]


def generate(d, msgs, index):
    """Writes the speech for turn `index`. Pure generation: saving and timing belong to the runner."""
    phase, role, instruction = SCRIPT[index]
    agent_id, name = agent_for(d, role)
    mine, shared = db.recall(agent_id, d["topic"])
    user = (f"Debate so far:\n{transcript(msgs)}\n\nCurrent phase: {phase}.\nYour task: {instruction}\n"
            f"Speak now in at most {Config.MAX_WORDS_PER_TURN} words.")
    return clip(llm.chat(_system(name, role, d["topic"], mine, shared), user))