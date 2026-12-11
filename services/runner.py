"""Backend debate runner.

A debate is driven by a background thread on the server, never by the browser. The browser only
*observes* state stored in PostgreSQL, so leaving the page, refreshing, or opening Settings has no
effect on the debate. Rules that prevent the old "fast timer / duplicate speaker" bugs:

* One runner per debate (claim_runner + heartbeat). A stale runner is replaced automatically.
* A turn is generated only when the previous turn's DB deadline has passed.
* save_turn() verifies runner + turn index in one transaction, so duplicates cannot be saved.
* The 60 s window is a DB timestamp (turn_deadline); pause stores the remaining seconds and
  resume restores exactly that, so the clock never restarts or speeds up.
"""
import logging
import threading
import time
import uuid

from config import Config
from database import db_manager as db
from services import engine, evaluation

log = logging.getLogger("runner")
_threads = {}
_lock = threading.Lock()
RETRIES = (3, 8, 15)  # seconds between attempts when Groq/DB hiccups


def ensure_runner(debate_id):
    """Start a runner unless a healthy one already exists (in this or another worker process)."""
    with _lock:
        t = _threads.get(debate_id)
        if t and t.is_alive():
            return False
        token = uuid.uuid4().hex
        if not db.claim_runner(debate_id, token):
            return False
        t = threading.Thread(target=_run, args=(debate_id, token), name=f"debate-{debate_id}", daemon=True)
        _threads[debate_id] = t
        t.start()
        return True


def _with_retries(fn, what):
    last = None
    for wait in (0,) + RETRIES:
        time.sleep(wait)
        try:
            return fn()
        except Exception as e:
            last = e
            log.warning("%s failed: %s", what, e)
    raise RuntimeError(f"{what} failed: {last}")


def _run(debate_id, token):
    lost, stop = threading.Event(), threading.Event()

    def beat():
        while not stop.wait(5):
            try:
                if not db.heartbeat(debate_id, token):
                    lost.set()
                    return
            except Exception:
                pass

    threading.Thread(target=beat, daemon=True).start()
    try:
        while not lost.is_set():
            s = db.run_info(debate_id)
            if not s or s["run_state"] not in ("running", "finalizing") or s["runner_token"] != token:
                return
            if s["run_state"] == "finalizing":
                _finalize(debate_id)
                return
            rem = float(s["remaining_s"]) if s["remaining_s"] is not None else None
            if rem is not None and rem > 0:       # current speaker still has the floor
                time.sleep(min(1.0, rem))
                continue
            if s["n_msgs"] >= len(engine.SCRIPT):  # every phase spoken: hand over to the judge
                if db.begin_finalize(debate_id, token):
                    _finalize(debate_id)
                return
            _speak(debate_id, token, s["n_msgs"])
    except Exception as e:
        log.exception("runner stopped")
        try:
            db.fail_to_pause(debate_id, e)  # visible as PAUSED with a Resume button
        except Exception:
            pass
    finally:
        stop.set()


def _speak(debate_id, token, index):
    phase, role, _ = engine.SCRIPT[index]
    db.set_turn_info(debate_id, token, phase, role)  # UI shows "preparing" for this speaker
    d = db.get_debate(debate_id)
    msgs = db.get_messages(debate_id)
    text = _with_retries(lambda: engine.generate(d, msgs, index), f"speech {index + 1}")
    agent_id, _ = engine.agent_for(d, role)
    db.save_turn(debate_id, token, index, agent_id, role, phase, text, Config.TURN_SECONDS)


def _finalize(debate_id):
    d = db.get_debate(debate_id)
    msgs = [m for m in db.get_messages(debate_id) if m["phase"] != "AI Judge Verdict"]
    _with_retries(lambda: evaluation.finish(d, msgs), "judge verdict")