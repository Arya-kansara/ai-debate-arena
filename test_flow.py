"""Offline end-to-end test: fake DB + fake LLM. Run: python test_flow.py"""
import itertools, json
from datetime import datetime
from database import db_manager as db
from services import llm

A = {i: n for i, n in enumerate(["Zyron", "Minerva", "Theia", "Raven", "Sapien", "Orion"], 1)}
S = {"debate": {"id": 1, "topic": "Test topic here", "status": "pending", "pro_agent_id": 1, "con_agent_id": 2,
                "judge_agent_id": 3, "pro_name": "Zyron", "con_name": "Minerva", "judge_name": "Theia", "created_at": datetime.now()},
     "msgs": [], "scores": [], "result": None, "mem": 0}
ids = itertools.count(1)
db.get_debate = lambda i: S["debate"]
db.get_messages = lambda i: [dict(m, agent_name=A[m["aid"]]) for m in S["msgs"]]
db.set_status = lambda i, s: S["debate"].update(status=s)
db.recall = lambda a, t: ([], [])
def add(i, aid, role, phase, content):
    S["msgs"].append(dict(aid=aid, role=role, phase=phase, content=content)); return {"id": next(ids), "created_at": None}
db.add_message = add
db.save_score = lambda d, e, v, t, s, f: S["scores"].append({"debate_id": d, "evaluator_agent_id": e, "evaluated_agent_id": v, "evaluation_type": t, "total_score": s["total"], "feedback": f, **{k: s[k] for k in s if k != "total"}})
db.get_scores = lambda i: S["scores"]
def sr(d, w, rt, m, v): S["result"] = {"winner_agent_id": w, "result_type": rt, "decision_method": m, "final_verdict": v, "winner_name": A.get(w)}
db.save_result = sr; db.get_result = lambda i: S["result"]
db.add_individual_memory = lambda *a: S.__setitem__("mem", S["mem"] + 1); db.add_shared_memory = db.add_individual_memory

def make(pro, con):
    side = lambda t: {"logical_reasoning": t[0], "argument_quality": t[1], "evidence_facts": t[2], "rebuttal": t[3], "communication": t[4], "confidence": t[5], "time_management": t[6], "explanation": "ok", "fact_checks": [], "unsupported_claims": ["x"], "fallacies": []}
    return {"PRO": side(pro), "CON": side(con), "verdict": "Detailed verdict."}
import sys
def run(pro, con):
    S.update(msgs=[], scores=[], result=None, mem=0); S["debate"]["status"] = "pending"
    llm.chat = lambda *a, **k: "Because data shows 40% growth, however my opponent fails. " * 40
    def cj(system, user, **k):
        return make(pro, con) if "impartial" in system else {"PRO": {"category": "strength", "content": "a"}, "CON": {"category": "bad", "content": "b"}, "shared": [{"category": "argument", "content": "c"}]}
    llm.chat_json = cj
    from services import engine
    n = 0
    while True:
        r = engine.step(1); n += 1
        if r["done"]: return n, r["result"]
n, r = run((18, 17, 16, 12, 8, 8, 4), (10, 10, 10, 8, 6, 6, 3))
assert n == 23 and r["method"] == "main_judge" and r["winner"] == "Zyron", r
assert all(len(m["content"].split()) <= 150 for m in S["msgs"])
n, r = run((15, 15, 15, 10, 8, 8, 4), (15, 15, 14, 10, 8, 8, 4))
assert r["method"] == "hybrid_evaluation" and r["pro"]["rule_total"] is not None, r
assert S["mem"] == 3
print("OK steps:", n, "| hybrid result:", r["result_type"], r["winner"], r["pro"]["final"], r["con"]["final"])
