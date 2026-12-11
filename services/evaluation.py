"""AI judge, rule-based hybrid evaluation, and memory learning."""
import re

from config import Config
from database import db_manager as db
from services import llm

CRITERIA = [("logical_reasoning", "Logical reasoning", 20), ("argument_quality", "Argument quality", 20),
            ("evidence_facts", "Evidence & facts", 20), ("rebuttal", "Rebuttal", 15),
            ("communication", "Communication", 10), ("confidence", "Confidence", 10),
            ("time_management", "Time management", 5)]
MAX = {k: m for k, _, m in CRITERIA}


def _clean(raw):
    s = {}
    for k, m in MAX.items():
        try:
            s[k] = max(0, min(m, int(round(float(raw.get(k, 0))))))
        except (TypeError, ValueError):
            s[k] = 0
    s["total"] = sum(s[k] for k in MAX)  # never trust a model-supplied total
    return s


def _words_stats(msgs, role):
    lens = [len(m["content"].split()) for m in msgs if m["role"] == role]
    capped = sum(1 for n in lens if n >= Config.MAX_WORDS_PER_TURN - 2)
    return lens, capped


# ---------- main judge ----------
def judge(d, msgs):
    stats = {}
    for r in ("PRO", "CON"):
        lens, capped = _words_stats(msgs, r)
        stats[r] = f"{len(lens)} turns, avg {sum(lens)//max(len(lens),1)} words, {capped} turns hit the {Config.MAX_WORDS_PER_TURN}-word time cap"
    system = ("You are an impartial debate judge. Evaluate PRO and CON independently using this 100-point rubric: "
              "logical_reasoning(0-20), argument_quality(0-20), evidence_facts(0-20), rebuttal(0-15), communication(0-10), "
              "confidence(0-10), time_management(0-5). Check factual claims against what you reliably know; list unsupported "
              "claims and logical fallacies. Judge the debating, not which side you personally agree with. Reply with JSON only.")
    user = (f"Topic: {d['topic']}\nTime stats - PRO: {stats['PRO']}; CON: {stats['CON']}\n\nTranscript:\n"
            + "\n".join(f"{m['role']} [{m['phase']}]: {m['content']}" for m in msgs) +
            '\n\nReturn JSON: {"PRO": {"logical_reasoning":int,"argument_quality":int,"evidence_facts":int,"rebuttal":int,'
            '"communication":int,"confidence":int,"time_management":int,"explanation":str,"fact_checks":[str],'
            '"unsupported_claims":[str],"fallacies":[str]}, "CON": {same keys}, "verdict":"a detailed final verdict (150-250 words)"}')
    out = llm.chat_json(system, user)
    res = {}
    for r in ("PRO", "CON"):
        raw = out.get(r, {})
        s = _clean(raw)
        parts = [str(raw.get("explanation", "")).strip()]
        for label, key in (("Fact checks", "fact_checks"), ("Unsupported claims", "unsupported_claims"), ("Fallacies", "fallacies")):
            items = [str(x) for x in raw.get(key, []) if x]
            if items:
                parts.append(f"{label}: " + "; ".join(items))
        res[r] = (s, "\n".join(p for p in parts if p))
    return res, str(out.get("verdict", "")).strip()


# ---------- hybrid: transparent rule-based second opinion ----------
def rule_scores(msgs, role):
    texts = [m["content"] for m in msgs if m["role"] == role]
    t = " ".join(texts).lower()
    words = t.split()
    n = max(len(texts), 1)
    cnt = lambda pat: len(re.findall(pat, t))
    lens, capped = _words_stats(msgs, role)
    avg = sum(lens) / n
    s = {
        "logical_reasoning": min(20, 6 + 2 * cnt(r"\b(because|therefore|thus|since|hence|consequently)\b")),
        "argument_quality": min(20, 6 + len(set(words)) // 25),
        "evidence_facts": min(20, 4 + 2 * (cnt(r"\d+") + cnt(r"according to|study|studies|research|data|report"))),
        "rebuttal": min(15, 4 + 2 * cnt(r"\b(however|opponent|you claim|you argue|in contrast|fails?)\b")),
        "communication": 10 if 60 <= avg <= Config.MAX_WORDS_PER_TURN else 6,
        "confidence": max(3, 10 - 2 * cnt(r"\b(maybe|perhaps|might|possibly|i think)\b")),
        "time_management": max(2, round(5 * (1 - capped / n))),
    }
    return _clean(s)


def blend(main_total, rule_total):
    w = Config.HYBRID_JUDGE_WEIGHT
    return round(w * main_total + (1 - w) * rule_total, 1)


# ---------- finish ----------
def finish(d, msgs):
    res, verdict_text = judge(d, msgs)
    jid = d["judge_agent_id"]
    ids = {"PRO": d["pro_agent_id"], "CON": d["con_agent_id"]}
    for r in ("PRO", "CON"):
        db.save_score(d["id"], jid, ids[r], "main_judge", res[r][0], res[r][1])
    pro, con = res["PRO"][0]["total"], res["CON"][0]["total"]
    method, note = "main_judge", f"Decision method: main judge ({pro} vs {con})."
    fin = {"PRO": pro, "CON": con}

    if abs(pro - con) <= Config.CLOSE_THRESHOLD:  # close result => secondary evaluation
        sec = {r: rule_scores(msgs, r) for r in ("PRO", "CON")}
        for r in ("PRO", "CON"):
            db.save_score(d["id"], jid, ids[r], "secondary_evaluator", sec[r],
                          "Rule-based signals: reasoning connectors, evidence markers, rebuttal language, hedging, word budget.")
        fin = {r: blend(res[r][0]["total"], sec[r]["total"]) for r in ("PRO", "CON")}
        method = "hybrid_evaluation"
        note = (f"The main judge's result was close ({pro} vs {con}, threshold {Config.CLOSE_THRESHOLD}), so a rule-based "
                f"secondary evaluation was added: final = {Config.HYBRID_JUDGE_WEIGHT:.0%} judge + "
                f"{1-Config.HYBRID_JUDGE_WEIGHT:.0%} rule-based. Final: PRO {fin['PRO']} vs CON {fin['CON']}.")

    if abs(fin["PRO"] - fin["CON"]) <= (Config.DRAW_MARGIN if method == "hybrid_evaluation" else 0):
        rtype, winner = "draw", None
    else:
        rtype = "winner"
        winner = ids["PRO"] if fin["PRO"] > fin["CON"] else ids["CON"]
    verdict = f"{verdict_text}\n\n{note}"
    if not db.has_message(d["id"], "AI Judge Verdict"):  # idempotent if finalizing is retried
        db.add_message(d["id"], jid, "JUDGE", "AI Judge Verdict", verdict_text)
    db.save_result(d["id"], winner, rtype, method, verdict)
    db.complete_debate(d["id"])  # status=completed, run_state=done, completed_at
    try:
        if not db.memory_exists(d["id"]):
            learn(d, msgs, verdict_text)
    except Exception:
        pass  # memory is best-effort; never lose a finished debates
    return result_payload(db.get_debate(d["id"]))


def result_payload(d):
    r = db.get_result(d["id"])
    scores = {}
    for s in db.get_scores(d["id"]):
        scores.setdefault(s["evaluation_type"], {})[s["evaluated_agent_id"]] = s
    final = None
    if r and r["decision_method"] == "hybrid_evaluation" and "secondary_evaluator" in scores:
        final = {a: blend(scores["main_judge"][a]["total_score"], scores["secondary_evaluator"][a]["total_score"])
                 for a in (d["pro_agent_id"], d["con_agent_id"])}
    wrole = None if r["result_type"] == "draw" else ("PRO" if r["winner_agent_id"] == d["pro_agent_id"] else "CON")
    return {"debate_id": d["id"], "result_type": r["result_type"], "winner": r["winner_name"], "winner_role": wrole,
            "method": r["decision_method"], "verdict": r["final_verdict"],
            "pro": _side(d["pro_name"], scores, d["pro_agent_id"], final),
            "con": _side(d["con_name"], scores, d["con_agent_id"], final)}


def _side(name, scores, aid, final):
    m = scores["main_judge"][aid]
    return {"name": name, "main": {k: m[k] for k in MAX} | {"total": m["total_score"]}, "feedback": m["feedback"],
            "rule_total": scores.get("secondary_evaluator", {}).get(aid, {}).get("total_score"),
            "final": final[aid] if final else m["total_score"]}


# ---------- learning (PostgreSQL storage, not model retraining) ----------
def learn(d, msgs, verdict):
    system = "You extract short, reusable debate lessons. Reply with JSON only."
    user = (f"Topic: {d['topic']}\nJudge verdict: {verdict}\n\nTranscript:\n"
            + "\n".join(f"{m['role']} [{m['phase']}]: {m['content'][:400]}" for m in msgs) +
            '\n\nReturn JSON: {"PRO": {"category": "strength|weakness|mistake|strategy|observation", "content": "one sentence lesson for the PRO speaker"}, '
            '"CON": {same}, "shared": [{"category": "argument|strategy|judge_insight|mistake|observation", "content": "one sentence"}]} '
            "(max 3 shared items)")
    out = llm.chat_json(system, user, max_tokens=700)
    ok_i = {"strength", "weakness", "mistake", "strategy", "observation"}
    ok_s = {"argument", "strategy", "judge_insight", "mistake", "observation"}
    for r, aid in (("PRO", d["pro_agent_id"]), ("CON", d["con_agent_id"])):
        item = out.get(r) or {}
        if item.get("content"):
            cat = item.get("category") if item.get("category") in ok_i else "observation"
            db.add_individual_memory(aid, d["id"], cat, str(item["content"])[:500])
    for item in (out.get("shared") or [])[:3]:
        if item.get("content"):
            cat = item.get("category") if item.get("category") in ok_s else "observation"
            db.add_shared_memory(d["judge_agent_id"], d["id"], cat, str(item["content"])[:500])
