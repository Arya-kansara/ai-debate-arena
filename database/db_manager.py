"""All SQL lives here. Every query is parameterized. Tables are NOT created here:
they already exist in Supabase."""
import re
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from config import Config


@contextmanager
def get_conn():
    # prepare_threshold=None keeps it compatible with Supabase's pooled connections
    conn = psycopg.connect(Config.DATABASE_URL, row_factory=dict_row, prepare_threshold=None)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query(sql, params=None, one=False):
    with get_conn() as conn:
        cur = conn.execute(sql, params or ())
        if cur.description is None:
            return None
        return cur.fetchone() if one else cur.fetchall()


# ---------- agents ----------
def get_agents():
    return query("SELECT id, name, is_active FROM ai_agents ORDER BY id")


def performance():
    return query("SELECT * FROM agent_performance ORDER BY agent_id")


def avg_scores():
    return query("""
        SELECT a.name, ROUND(AVG(s.total_score),1) AS avg_total,
               ROUND(AVG(s.logical_reasoning),1) AS logical_reasoning,
               ROUND(AVG(s.argument_quality),1) AS argument_quality,
               ROUND(AVG(s.evidence_facts),1) AS evidence_facts,
               ROUND(AVG(s.rebuttal),1) AS rebuttal,
               ROUND(AVG(s.communication),1) AS communication,
               ROUND(AVG(s.confidence),1) AS confidence,
               ROUND(AVG(s.time_management),1) AS time_management
        FROM debate_scores s JOIN ai_agents a ON a.id = s.evaluated_agent_id
        WHERE s.evaluation_type = 'main_judge' GROUP BY a.name ORDER BY a.name""")


# ---------- debates ----------
def create_debate(topic, source, pro, con, judge):
    return query("""INSERT INTO debates (topic, topic_source, pro_agent_id, con_agent_id, judge_agent_id)
                    VALUES (%s,%s,%s,%s,%s) RETURNING id""", (topic, source, pro, con, judge), one=True)["id"]


_DEBATE_SQL = """
    SELECT d.*, p.name AS pro_name, c.name AS con_name, j.name AS judge_name
    FROM debates d
    JOIN ai_agents p ON p.id = d.pro_agent_id
    JOIN ai_agents c ON c.id = d.con_agent_id
    JOIN ai_agents j ON j.id = d.judge_agent_id"""


def get_debate(debate_id):
    return query(_DEBATE_SQL + " WHERE d.id = %s", (debate_id,), one=True)


def list_debates(limit=50):
    rows = query("""
               SELECT d.id, d.topic, d.status, d.run_state, d.completed_at, d.created_at, d.pro_agent_id, d.con_agent_id,
               p.name AS pro_name, c.name AS con_name, j.name AS judge_name,
               r.result_type, r.decision_method, w.name AS winner_name
        FROM debates d
        JOIN ai_agents p ON p.id = d.pro_agent_id
        JOIN ai_agents c ON c.id = d.con_agent_id
        JOIN ai_agents j ON j.id = d.judge_agent_id
        LEFT JOIN debate_results r ON r.debate_id = d.id
        LEFT JOIN ai_agents w ON w.id = r.winner_agent_id
        ORDER BY d.id DESC LIMIT %s""", (limit,))
    if rows:
        ids = [r["id"] for r in rows]
        scores = query("SELECT debate_id, evaluated_agent_id, evaluation_type, total_score "
                       "FROM debate_scores WHERE debate_id = ANY(%s)", (ids,))
        by = {}
        for s in scores:
            by.setdefault(s["debate_id"], {}).setdefault(s["evaluation_type"], {})[s["evaluated_agent_id"]] = s["total_score"]
        for r in rows:
            r["scores"] = by.get(r["id"], {})
    return rows


def set_status(debate_id, status):
    query("UPDATE debates SET status = %s WHERE id = %s", (status, debate_id))


def add_message(debate_id, agent_id, role, phase, content):
    return query("""INSERT INTO debate_messages (debate_id, agent_id, role, phase, content)
                    VALUES (%s,%s,%s,%s,%s) RETURNING id, created_at""",
                 (debate_id, agent_id, role, phase, content), one=True)


def get_messages(debate_id):
    return query("""SELECT m.id, m.role, m.phase, m.content, m.created_at, a.name AS agent_name
                    FROM debate_messages m JOIN ai_agents a ON a.id = m.agent_id
                    WHERE m.debate_id = %s ORDER BY m.id""", (debate_id,))


def save_score(debate_id, evaluator_id, evaluated_id, etype, s, feedback):
    query("""INSERT INTO debate_scores (debate_id, evaluator_agent_id, evaluated_agent_id, evaluation_type,
               logical_reasoning, argument_quality, evidence_facts, rebuttal, communication,
               confidence, time_management, total_score, feedback)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
             ON CONFLICT (debate_id, evaluator_agent_id, evaluated_agent_id, evaluation_type)
             DO UPDATE SET logical_reasoning=EXCLUDED.logical_reasoning, argument_quality=EXCLUDED.argument_quality,
               evidence_facts=EXCLUDED.evidence_facts, rebuttal=EXCLUDED.rebuttal, communication=EXCLUDED.communication,
               confidence=EXCLUDED.confidence, time_management=EXCLUDED.time_management,
               total_score=EXCLUDED.total_score, feedback=EXCLUDED.feedback""",
          (debate_id, evaluator_id, evaluated_id, etype, s["logical_reasoning"], s["argument_quality"],
           s["evidence_facts"], s["rebuttal"], s["communication"], s["confidence"], s["time_management"],
           s["total"], feedback))


def get_scores(debate_id):
    return query("SELECT * FROM debate_scores WHERE debate_id = %s", (debate_id,))


def save_result(debate_id, winner_id, result_type, method, verdict):
    query("""INSERT INTO debate_results (debate_id, winner_agent_id, result_type, decision_method, final_verdict)
             VALUES (%s,%s,%s,%s,%s)
             ON CONFLICT (debate_id) DO UPDATE SET winner_agent_id=EXCLUDED.winner_agent_id,
               result_type=EXCLUDED.result_type, decision_method=EXCLUDED.decision_method,
               final_verdict=EXCLUDED.final_verdict""",
          (debate_id, winner_id, result_type, method, verdict))


def get_result(debate_id):
    return query("""SELECT r.*, w.name AS winner_name FROM debate_results r
                    LEFT JOIN ai_agents w ON w.id = r.winner_agent_id WHERE r.debate_id = %s""",
                 (debate_id,), one=True)


# ---------- memory ----------
def add_individual_memory(agent_id, debate_id, category, content):
    query("INSERT INTO individual_agent_memory (agent_id, debate_id, memory_category, memory_content) "
          "VALUES (%s,%s,%s,%s)", (agent_id, debate_id, category, content))


def add_shared_memory(source_agent_id, debate_id, category, content):
    query("INSERT INTO shared_agent_memory (source_agent_id, debate_id, memory_category, memory_content) "
          "VALUES (%s,%s,%s,%s)", (source_agent_id, debate_id, category, content))


def _rank(rows, topic, k):
    words = {w for w in re.findall(r"[a-z]{4,}", topic.lower())}
    def overlap(r):
        return len(words & set(re.findall(r"[a-z]{4,}", r["memory_content"].lower())))
    return sorted(rows, key=lambda r: (overlap(r), r["id"]), reverse=True)[:k]  # relevance, then recency


def recall(agent_id, topic):
    k = Config.MEMORY_RECALL
    mine = query("SELECT id, memory_category, memory_content FROM individual_agent_memory "
                 "WHERE agent_id = %s ORDER BY id DESC LIMIT 40", (agent_id,))
    shared = query("SELECT id, memory_category, memory_content FROM shared_agent_memory "
                   "ORDER BY id DESC LIMIT 40")
    return _rank(mine, topic, k), _rank(shared, topic, k)


def memory_counts():
    return query("""SELECT (SELECT COUNT(*) FROM individual_agent_memory) AS individual,
                           (SELECT COUNT(*) FROM shared_agent_memory) AS shared""", one=True)


def reset_memory():
    """Deletes ONLY the two memory tables. Debates, messages, scores, results are untouched."""
    with get_conn() as conn:
        conn.execute("DELETE FROM individual_agent_memory")
        conn.execute("DELETE FROM shared_agent_memory")

MIGRATIONS = [
    """ALTER TABLE debates
         ADD COLUMN IF NOT EXISTS run_state VARCHAR(12) NOT NULL DEFAULT 'idle',
         ADD COLUMN IF NOT EXISTS turn_phase TEXT,
         ADD COLUMN IF NOT EXISTS turn_role VARCHAR(10),
         ADD COLUMN IF NOT EXISTS turn_started_at TIMESTAMPTZ,
         ADD COLUMN IF NOT EXISTS turn_deadline TIMESTAMPTZ,
         ADD COLUMN IF NOT EXISTS paused_remaining_s DOUBLE PRECISION,
         ADD COLUMN IF NOT EXISTS runner_token TEXT,
         ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ,
         ADD COLUMN IF NOT EXISTS last_error TEXT,
         ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ""",
    # debates finished before this upgrade
    """UPDATE debates d SET run_state='done',
         completed_at = COALESCE(d.completed_at, (SELECT r.decided_at FROM debate_results r WHERE r.debate_id=d.id), now())
       WHERE d.status='completed' AND d.run_state <> 'done'""",
    # debates left half-way by the old browser-driven version: let the user resume them
    "UPDATE debates SET run_state='paused', paused_remaining_s=0 WHERE status='in_progress' AND run_state='idle'",
]


def migrate():
    """Additive only: no drops, no deletes, existing rows keep their data."""
    with get_conn() as conn:
        for stmt in MIGRATIONS:
            conn.execute(stmt)


def run_info(debate_id):
    return query("""
        SELECT d.*, p.name AS pro_name, c.name AS con_name, j.name AS judge_name,
               EXTRACT(EPOCH FROM (d.turn_deadline - now())) AS remaining_s,
               EXTRACT(EPOCH FROM d.turn_deadline) AS deadline_epoch,
               EXTRACT(EPOCH FROM d.turn_started_at) AS started_epoch,
               EXTRACT(EPOCH FROM now()) AS db_now,
               (SELECT COUNT(*) FROM debate_messages m WHERE m.debate_id = d.id) AS n_msgs
        FROM debates d
        JOIN ai_agents p ON p.id = d.pro_agent_id
        JOIN ai_agents c ON c.id = d.con_agent_id
        JOIN ai_agents j ON j.id = d.judge_agent_id
        WHERE d.id = %s""", (debate_id,), one=True)


def active_debates():
    return query("""SELECT id, topic, run_state FROM debates
                    WHERE status <> 'completed' AND run_state IN ('running','finalizing','paused')
                    ORDER BY id DESC""")


def start_debate(debate_id):
    return query("""UPDATE debates SET run_state='running', status='in_progress', last_error=NULL,
                      runner_token=NULL, heartbeat_at=NULL
                    WHERE id=%s AND run_state='idle' RETURNING id""", (debate_id,), one=True)


def pause_debate(debate_id):
    return query("""UPDATE debates SET run_state='paused',
                      paused_remaining_s = COALESCE(GREATEST(0, EXTRACT(EPOCH FROM (turn_deadline - now()))), 0)
                    WHERE id=%s AND run_state='running' RETURNING id""", (debate_id,), one=True)


def resume_debate(debate_id, turn_seconds):
    """Restores the exact remaining time of the interrupted turn."""
    return query("""UPDATE debates SET run_state='running', last_error=NULL, runner_token=NULL, heartbeat_at=NULL,
                      turn_deadline = now() + make_interval(secs => COALESCE(paused_remaining_s, 0)),
                      turn_started_at = now() - make_interval(secs => GREATEST(0, %s - COALESCE(paused_remaining_s, 0))),
                      paused_remaining_s = NULL
                    WHERE id=%s AND run_state='paused' RETURNING id""", (turn_seconds, debate_id), one=True)


def fail_to_pause(debate_id, error):
    query("""UPDATE debates SET run_state='paused', paused_remaining_s=0, last_error=%s,
               runner_token=NULL, heartbeat_at=NULL
             WHERE id=%s AND run_state IN ('running','finalizing')""", (str(error)[:500], debate_id))


def claim_runner(debate_id, token, stale_s=20):
    """Only one runner may drive a debate. A runner whose heartbeat went stale can be replaced."""
    return query("""UPDATE debates SET runner_token=%s, heartbeat_at=now()
                    WHERE id=%s AND run_state IN ('running','finalizing')
                      AND (runner_token IS NULL OR heartbeat_at IS NULL
                           OR heartbeat_at < now() - make_interval(secs => %s))
                    RETURNING id""", (token, debate_id, stale_s), one=True)


def heartbeat(debate_id, token):
    return query("UPDATE debates SET heartbeat_at=now() WHERE id=%s AND runner_token=%s RETURNING id",
                 (debate_id, token), one=True)


def set_turn_info(debate_id, token, phase, role):
    query("UPDATE debates SET turn_phase=%s, turn_role=%s WHERE id=%s AND runner_token=%s",
          (phase, role, debate_id, token))


def save_turn(debate_id, token, expected_index, agent_id, role, phase, content, turn_seconds):
    """Atomically: verify we are still the runner and this is the next turn, save the message and
    start its authoritative timer. Returns False (and saves nothing) if a duplicate would result."""
    with get_conn() as conn:
        row = conn.execute("SELECT run_state, runner_token FROM debates WHERE id=%s FOR UPDATE", (debate_id,)).fetchone()
        n = conn.execute("SELECT COUNT(*) AS n FROM debate_messages WHERE debate_id=%s", (debate_id,)).fetchone()["n"]
        if not row or row["runner_token"] != token or row["run_state"] not in ("running", "paused") or n != expected_index:
            return False
        conn.execute("INSERT INTO debate_messages (debate_id, agent_id, role, phase, content) VALUES (%s,%s,%s,%s,%s)",
                     (debate_id, agent_id, role, phase, content))
        # if the user paused while the speech was being written, the full minute is kept for resume
        conn.execute("""UPDATE debates SET turn_phase=%s, turn_role=%s, turn_started_at=now(),
                          turn_deadline = CASE WHEN run_state='running' THEN now() + make_interval(secs => %s) END,
                          paused_remaining_s = CASE WHEN run_state='running' THEN NULL ELSE %s END
                        WHERE id=%s""", (phase, role, turn_seconds, turn_seconds, debate_id))
        return True


def begin_finalize(debate_id, token):
    return query("""UPDATE debates SET run_state='finalizing', turn_phase='AI Judge Verdict', turn_role='JUDGE',
                      turn_deadline=NULL WHERE id=%s AND run_state='running' AND runner_token=%s RETURNING id""",
                 (debate_id, token), one=True)


def complete_debate(debate_id):
    """Single place where a debate becomes COMPLETED. Safe to call twice."""
    query("""UPDATE debates SET status='completed', run_state='done', turn_deadline=NULL, runner_token=NULL,
               paused_remaining_s=NULL, last_error=NULL, completed_at=COALESCE(completed_at, now())
             WHERE id=%s""", (debate_id,))


def has_message(debate_id, phase):
    return bool(query("SELECT 1 FROM debate_messages WHERE debate_id=%s AND phase=%s LIMIT 1", (debate_id, phase)))


def memory_exists(debate_id):
    return bool(query("SELECT 1 FROM individual_agent_memory WHERE debate_id=%s LIMIT 1", (debate_id,)))


def messages_after(debate_id, after_id):
    return query("""SELECT m.id, m.role, m.phase, m.content, a.name AS agent_name
                    FROM debate_messages m JOIN ai_agents a ON a.id = m.agent_id
                    WHERE m.debate_id=%s AND m.id > %s ORDER BY m.id""", (debate_id, after_id))


def counts():
    return query("""SELECT (SELECT COUNT(*) FROM debates) AS debates,
                           (SELECT COUNT(*) FROM debates WHERE status='completed') AS completed,
                           (SELECT COUNT(*) FROM debates WHERE run_state IN ('running','finalizing')) AS live,
                           (SELECT COUNT(*) FROM debates WHERE run_state='paused' AND status<>'completed') AS paused,
                           (SELECT COUNT(*) FROM ai_agents) AS agents""", one=True)