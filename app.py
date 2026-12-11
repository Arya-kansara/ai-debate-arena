import logging
import random
import re
import os
from flask import Flask, jsonify, redirect, render_template, request
from werkzeug.exceptions import Conflict, HTTPException

from config import Config
from database import db_manager as db
from services import engine, evaluation, llm, runner

app = Flask(__name__)
app.config.from_object(Config)
logging.basicConfig(level=logging.INFO)

try:  # additive, idempotent: adds the live-state columns to `debates` if they are missing
    db.migrate()
except Exception as e:  # app still starts; pages will show the DB error
    app.logger.error("Database migration failed: %s", e)

VERSION = "1.1"


def label(d):
    """One consistent status label for every screen."""
    if d["status"] == "completed" or d.get("run_state") == "done":
        return "COMPLETED"
    return {"running": "LIVE", "finalizing": "LIVE", "paused": "PAUSED"}.get(d.get("run_state"), "NOT STARTED")


def decorate(rows):
    for d in rows:
        d["label"] = label(d)
        sc = d.get("scores", {})
        main, sec = sc.get("main_judge", {}), sc.get("secondary_evaluator", {})
        a, b = d["pro_agent_id"], d["con_agent_id"]
        if d.get("decision_method") == "hybrid_evaluation" and sec:
            d["final"] = (evaluation.blend(main.get(a, 0), sec.get(a, 0)), evaluation.blend(main.get(b, 0), sec.get(b, 0)))
        elif main:
            d["final"] = (main.get(a), main.get(b))
        else:
            d["final"] = None
    return rows


@app.context_processor
def inject():
    live = None
    try:
        active = db.active_debates()
        for a in active:  # watchdog: any page view revives a runner that died with a server restart
            if a["run_state"] in ("running", "finalizing"):
                runner.ensure_runner(a["id"])
        live = next((a for a in active if a["run_state"] in ("running", "finalizing")), None) \
            or (active[0] if active else None)
    except Exception:
        pass
    return {"CRITERIA": evaluation.CRITERIA, "PHASES": engine.PHASES, "cfg": Config, "nav_live": live, "VERSION": VERSION,
            "SEQ": [p for p, _, _ in engine.SCRIPT]}


@app.template_filter("fmt")
def fmt(dt):
    return dt.strftime("%d %b %Y, %H:%M") if dt else ""


# ---------------- pages ----------------
@app.route("/")
def dashboard():
    return render_template("dashboard.html", perf=db.performance(), debates=decorate(db.list_debates(6)), totals=db.counts())


@app.route("/new")
def new_debate():
    return render_template("new_debate.html", agents=[a for a in db.get_agents() if a["is_active"]])


@app.route("/arena/<int:debate_id>")
def arena(debate_id):
    d = db.get_debate(debate_id)
    if not d:
        return render_template("error.html", message="Debate not found"), 404
    return render_template("arena.html", d=d)

@app.route("/agents/<int:agent_id>")
def agent_page(agent_id):
    a = next((p for p in db.performance() if p["agent_id"] == agent_id), None)
    if not a:
        return render_template("error.html", message="Agent not found"), 404
    name, rows = a["agent_name"], []
    for d in decorate(db.list_debates(500)):
        if name not in (d["pro_name"], d["con_name"], d["judge_name"]):
            continue
        d["my_role"] = "PRO" if d["pro_name"] == name else "CON" if d["con_name"] == name else "JUDGE"
        if d["label"] == "COMPLETED" and d["my_role"] != "JUDGE":
            d["outcome"] = "Draw" if d["result_type"] == "draw" else "Won" if d["winner_name"] == name else "Lost"
        elif d["label"] == "COMPLETED":
            d["outcome"] = "Judged"
        rows.append(d)
    avg = next((x for x in db.avg_scores() if x["name"] == name), None)
    return render_template("agent.html", a=a, debates=rows, avg=avg)


@app.route("/history")
def history():
    return render_template("history.html", debates=decorate(db.list_debates(200)))


@app.route("/debates/<int:debate_id>")
def debate_detail(debate_id):
    return redirect(f"/arena/{debate_id}")


@app.route("/stats")
def stats():
    return render_template("stats.html")


@app.route("/settings")
def settings():
    return render_template("settings.html", counts=db.memory_counts(), totals=db.counts())


# ---------------- API ----------------
def _topic(text):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not 8 <= len(text) <= 300:
        raise ValueError("Topic must be between 8 and 300 characters.")
    return text


@app.post("/api/topics/categories")
def api_categories():
    out = llm.chat_json("You suggest debate categories. Reply with JSON only.",
                        'Suggest 8 varied, engaging debate categories. Return {"categories": ["..."]}', 300)
    return jsonify(categories=[str(c)[:40] for c in out.get("categories", [])][:8])


@app.post("/api/topics/questions")
def api_questions():
    cat = re.sub(r"\s+", " ", (request.json or {}).get("category", "")).strip()[:60]
    if not cat:
        raise ValueError("Pick a category first.")
    out = llm.chat_json("You write debate motions. Reply with JSON only.",
                        f'Write 6 balanced, debatable questions for the category "{cat}". Return {{"questions": ["..."]}}', 500)
    return jsonify(questions=[str(q)[:300] for q in out.get("questions", [])][:6])


@app.post("/api/debates")
def api_create():
    b = request.json or {}
    topic = _topic(b.get("topic"))
    source = "ai_generated" if b.get("source") == "ai_generated" else "manual"
    active = {a["id"] for a in db.get_agents() if a["is_active"]}
    if b.get("shuffle"):
        pro, con, judge = random.sample(sorted(active), 3)
    else:
        try:
            pro, con, judge = int(b["pro"]), int(b["con"]), int(b["judge"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Choose PRO, CON and Judge agents.")
    if len({pro, con, judge}) != 3 or not {pro, con, judge} <= active:
        raise ValueError("PRO, CON and Judge must be three different agents.")
    return jsonify(id=db.create_debate(topic, source, pro, con, judge))


def build_state(debate_id, after=0):
    """Everything the browser needs to draw the live screen. The server is the single source of truth."""
    s = db.run_info(debate_id)
    if not s:
        raise LookupError("Debate not found")
    if s["run_state"] in ("running", "finalizing"):
        runner.ensure_runner(debate_id)  # watchdog
    done = s["status"] == "completed"
    paused = s["run_state"] == "paused" and not done
    names = {"PRO": s["pro_name"], "CON": s["con_name"], "JUDGE": s["judge_name"]}
    n = int(s["n_msgs"])
    state = {
        "label": label(s), "status": s["status"], "run_state": "done" if done else s["run_state"],
        "phase": s["turn_phase"], "role": s["turn_role"], "speaker": names.get(s["turn_role"]),
        "n_msgs": n, "total": engine.TOTAL, "turn_seconds": Config.TURN_SECONDS,
        "server_now": float(s["db_now"]) * 1000,
        "deadline": float(s["deadline_epoch"]) * 1000 if s["deadline_epoch"] is not None and s["run_state"] == "running" else None,
        "remaining": max(0.0, float(s["remaining_s"])) if s["remaining_s"] is not None and s["run_state"] == "running" else None,
        "paused_remaining": float(s["paused_remaining_s"]) if paused and s["paused_remaining_s"] is not None else None,
        "scoring": s["run_state"] == "finalizing",
        "error": s["last_error"] if paused else None,
        "messages": [{"id": m["id"], "role": m["role"], "agent": m["agent_name"], "phase": m["phase"], "content": m["content"]}
                     for m in db.messages_after(debate_id, after)],
        "result": evaluation.result_payload(db.get_debate(debate_id)) if done else None,
    }
    if state["result"]:
        state["result"]["completed_at"] = s["completed_at"].isoformat() if s["completed_at"] else None
    return state


@app.get("/api/debates/<int:debate_id>/state")
def api_state(debate_id):
    return jsonify(build_state(debate_id, request.args.get("after", 0, type=int)))


def _control(fn, debate_id, *args):
    if not db.get_debate(debate_id):
        raise LookupError("Debate not found")
    if not fn(debate_id, *args):
        raise Conflict("That action isn't available in the debate's current state.")
    runner.ensure_runner(debate_id)
    return jsonify(build_state(debate_id, request.args.get("after", 0, type=int)))


@app.post("/api/debates/<int:debate_id>/start")
def api_start(debate_id):
    return _control(db.start_debate, debate_id)


@app.post("/api/debates/<int:debate_id>/pause")
def api_pause(debate_id):
    return _control(db.pause_debate, debate_id)


@app.post("/api/debates/<int:debate_id>/resume")
def api_resume(debate_id):
    return _control(db.resume_debate, debate_id, Config.TURN_SECONDS)


@app.post("/api/memory/reset")
def api_reset():
    db.reset_memory()  # debates, scores and results are never touched
    return jsonify(ok=True)


@app.get("/api/stats")
def api_stats():
    perf = [{k: int(v) if isinstance(v, int) else v for k, v in p.items()} for p in db.performance()]
    avg = [{k: float(v) if hasattr(v, "quantize") else v for k, v in a.items()} for a in db.avg_scores()]
    return jsonify(performance=perf, averages=avg)


# ---------------- errors ----------------
@app.errorhandler(Exception)
def on_error(e):
    code = e.code if isinstance(e, HTTPException) else (400 if isinstance(e, ValueError) else 404 if isinstance(e, LookupError) else 500)
    msg = str(e.description if isinstance(e, HTTPException) else e) if (code != 500 or app.debug) else "Something went wrong on the server. Check the terminal for details."
    if code == 500:
        app.logger.exception(e)
    if request.path.startswith("/api/"):
        return jsonify(error=msg), code
    return render_template("error.html", message=msg), code


if __name__ == "__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))

    