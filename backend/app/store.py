"""Unified persistence layer supporting MongoDB (via PyMongo) with automatic SQLite fallback."""
import json
import os
from datetime import datetime, timezone

from .database import connection

_TEST_MONGO_DB = None
_MONGO_CLIENT = None


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def set_mongo_db_for_tests(db):
    global _TEST_MONGO_DB
    _TEST_MONGO_DB = db


def _pymongo_available() -> bool:
    try:
        import pymongo  # noqa: F401
        return True
    except ImportError:
        return False


def is_mongo() -> bool:
    if _TEST_MONGO_DB is not None:
        return True
    return bool(os.getenv("MONGODB_URI", "").strip()) and _pymongo_available()


def db_backend_name() -> str:
    if is_mongo():
        return "mongodb"
    if os.getenv("MONGODB_URI", "").strip() and not _pymongo_available():
        return "sqlite (install pymongo for mongodb)"
    return "sqlite"


def get_mongo_db():
    if _TEST_MONGO_DB is not None:
        return _TEST_MONGO_DB
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        return None
    global _MONGO_CLIENT
    if _MONGO_CLIENT is None:
        from pymongo import MongoClient
        _MONGO_CLIENT = MongoClient(uri, serverSelectionTimeoutMS=5000)
    db_name = os.getenv("MONGODB_DB", "pathmind_ai").strip() or "pathmind_ai"
    return _MONGO_CLIENT[db_name]


def init_mongo_indexes():
    db = get_mongo_db()
    if db is None:
        return
    db.users.create_index("email", unique=True)
    db.users.create_index("id", unique=True)
    db.user_sessions.create_index("token", unique=True)
    db.learners.create_index("id", unique=True)
    db.proficiencies.create_index([("learner_id", 1), ("skill", 1)], unique=True)
    db.roadmaps.create_index("learner_id", unique=True)
    db.roadmap_items.create_index([("roadmap_id", 1), ("id", 1)])
    db.certificates.create_index([("learner_id", 1), ("skill", 1)], unique=True)
    db.assessments.create_index("learner_id")
    db.chat_messages.create_index("learner_id")
    db.adaptive_events.create_index("learner_id")


def _next_id(db, counter_name: str) -> int:
    try:
        from pymongo import ReturnDocument
        doc = db.counters.find_one_and_update(
            {"_id": counter_name},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int(doc["seq"])
    except ImportError:
        # In-memory test mock fallback if pymongo isn't installed
        doc = db.counters.find_one_and_update(
            {"_id": counter_name},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=True,
        )
        return int(doc["seq"])


def _clean(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def _rows(c, q, p=()):
    return [dict(r) for r in c.execute(q, p).fetchall()]


# ---------------- USERS & SESSIONS ----------------

def find_user_by_email(email: str) -> dict | None:
    if is_mongo():
        return _clean(get_mongo_db().users.find_one({"email": email}))
    c = connection()
    row = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    c.close()
    return dict(row) if row else None


def find_user_by_id(user_id: int) -> dict | None:
    if is_mongo():
        return _clean(get_mongo_db().users.find_one({"id": user_id}))
    c = connection()
    row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    c.close()
    return dict(row) if row else None


def find_any_admin() -> dict | None:
    if is_mongo():
        return _clean(get_mongo_db().users.find_one({"role": "admin"}))
    c = connection()
    row = c.execute("SELECT * FROM users WHERE role='admin' LIMIT 1").fetchone()
    c.close()
    return dict(row) if row else None


def create_user(
    name: str,
    email: str,
    password_hash: str,
    role: str = "learner",
    auth_provider: str = "password",
    google_sub: str = "",
    avatar_url: str = "",
) -> dict:
    if is_mongo():
        db = get_mongo_db()
        uid = _next_id(db, "users")
        doc = {
            "id": uid,
            "name": name,
            "email": email,
            "password_hash": password_hash,
            "role": role,
            "learner_id": None,
            "auth_provider": auth_provider,
            "google_sub": google_sub,
            "avatar_url": avatar_url,
            "created_at": _now(),
        }
        db.users.insert_one(dict(doc))
        return doc
    c = connection()
    uid = c.execute(
        "INSERT INTO users(name, email, password_hash, role, auth_provider, google_sub, avatar_url) VALUES(?,?,?,?,?,?,?)",
        (name, email, password_hash, role, auth_provider, google_sub, avatar_url),
    ).lastrowid
    c.commit()
    row = dict(c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
    c.close()
    return row


def update_user_google(user_id: int, name: str, google_sub: str, avatar_url: str) -> dict:
    if is_mongo():
        db = get_mongo_db()
        db.users.update_one(
            {"id": user_id},
            {"$set": {"name": name, "google_sub": google_sub, "avatar_url": avatar_url}},
        )
        return find_user_by_id(user_id)
    c = connection()
    c.execute(
        "UPDATE users SET name=?, google_sub=?, avatar_url=? WHERE id=?",
        (name, google_sub, avatar_url, user_id),
    )
    c.commit()
    row = dict(c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
    c.close()
    return row


def link_learner_to_user(user_id: int, learner_id: int) -> dict | None:
    if is_mongo():
        db = get_mongo_db()
        db.users.update_one({"id": user_id}, {"$set": {"learner_id": learner_id}})
        return find_user_by_id(user_id)
    c = connection()
    c.execute("UPDATE users SET learner_id=? WHERE id=?", (learner_id, user_id))
    c.commit()
    row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    c.close()
    return dict(row) if row else None


def update_user_role(user_id: int, role: str) -> dict | None:
    if is_mongo():
        db = get_mongo_db()
        res = db.users.update_one({"id": user_id}, {"$set": {"role": role}})
        if res.matched_count == 0:
            return None
        return find_user_by_id(user_id)
    c = connection()
    row = c.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        c.close()
        return None
    c.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
    c.commit()
    updated = dict(c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
    c.close()
    return updated


def list_users() -> list[dict]:
    if is_mongo():
        docs = list(get_mongo_db().users.find({}, {"password_hash": 0, "_id": 0}).sort("id", -1))
        for d in docs:
            d.pop("password_hash", None)
            d.pop("_id", None)
        return docs
    c = connection()
    users = _rows(
        c,
        "SELECT id, name, email, role, learner_id, auth_provider, avatar_url, created_at FROM users ORDER BY id DESC",
    )
    c.close()
    return users


def create_session(token: str, user_id: int, expires_at: str):
    if is_mongo():
        get_mongo_db().user_sessions.insert_one(
            {"token": token, "user_id": user_id, "expires_at": expires_at, "created_at": _now()}
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO user_sessions(token, user_id, expires_at) VALUES(?,?,?)",
        (token, user_id, expires_at),
    )
    c.commit()
    c.close()


def find_session_user(token: str) -> tuple[dict, str] | None:
    if is_mongo():
        db = get_mongo_db()
        sess = db.user_sessions.find_one({"token": token})
        if not sess:
            return None
        user = find_user_by_id(sess["user_id"])
        if not user:
            return None
        return user, sess["expires_at"]
    c = connection()
    row = c.execute(
        """
        SELECT u.*, s.expires_at
        FROM user_sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ?
        """,
        (token,),
    ).fetchone()
    c.close()
    if not row:
        return None
    d = dict(row)
    exp = d.pop("expires_at")
    return d, exp


def delete_session(token: str):
    if is_mongo():
        get_mongo_db().user_sessions.delete_one({"token": token})
        return
    c = connection()
    c.execute("DELETE FROM user_sessions WHERE token=?", (token,))
    c.commit()
    c.close()


# ---------------- LEARNERS & PROFICIENCIES ----------------

def create_learner(p: dict) -> int:
    if is_mongo():
        db = get_mongo_db()
        lid = _next_id(db, "learners")
        now = _now()
        db.learners.insert_one(
            {
                "id": lid,
                "name": p.get("name", "Learner"),
                "background": p.get("background", ""),
                "goal": p["goal"],
                "target_role": p["target_role"],
                "experience": p.get("experience", "Beginner"),
                "interests": list(p.get("interests", [])),
                "preferences": dict(p.get("preferences", {})),
                "weekly_hours": int(p.get("weekly_hours", 8)),
                "timeline": p.get("timeline", "6 months"),
                "created_at": now,
                "updated_at": now,
            }
        )
        return lid
    c = connection()
    lid = c.execute(
        "INSERT INTO learners(name,background,goal,target_role,experience,interests,preferences,weekly_hours,timeline) VALUES(?,?,?,?,?,?,?,?,?)",
        (
            p.get("name", "Learner"),
            p.get("background", ""),
            p["goal"],
            p["target_role"],
            p.get("experience", "Beginner"),
            json.dumps(p.get("interests", [])),
            json.dumps(p.get("preferences", {})),
            int(p.get("weekly_hours", 8)),
            p.get("timeline", "6 months"),
        ),
    ).lastrowid
    c.commit()
    c.close()
    return lid


def get_learner(learner_id: int) -> dict | None:
    if is_mongo():
        doc = _clean(get_mongo_db().learners.find_one({"id": learner_id}))
        return doc
    c = connection()
    row = c.execute("SELECT * FROM learners WHERE id=?", (learner_id,)).fetchone()
    c.close()
    if not row:
        return None
    d = dict(row)
    d["interests"] = json.loads(d["interests"])
    d["preferences"] = json.loads(d["preferences"])
    return d


def update_learner(learner_id: int, p: dict):
    if is_mongo():
        get_mongo_db().learners.update_one(
            {"id": learner_id},
            {
                "$set": {
                    "name": p["name"],
                    "background": p["background"],
                    "goal": p["goal"],
                    "target_role": p["target_role"],
                    "experience": p["experience"],
                    "interests": list(p["interests"]),
                    "preferences": dict(p["preferences"]),
                    "weekly_hours": int(p["weekly_hours"]),
                    "timeline": p["timeline"],
                    "updated_at": _now(),
                }
            },
        )
        return
    c = connection()
    c.execute(
        "UPDATE learners SET name=?,background=?,goal=?,target_role=?,experience=?,interests=?,preferences=?,weekly_hours=?,timeline=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (
            p["name"],
            p["background"],
            p["goal"],
            p["target_role"],
            p["experience"],
            json.dumps(p["interests"]),
            json.dumps(p["preferences"]),
            p["weekly_hours"],
            p["timeline"],
            learner_id,
        ),
    )
    c.commit()
    c.close()


def delete_learner(learner_id: int) -> bool:
    if is_mongo():
        db = get_mongo_db()
        if not db.learners.find_one({"id": learner_id}):
            return False
        road = db.roadmaps.find_one({"learner_id": learner_id})
        if road:
            db.roadmap_items.delete_many({"roadmap_id": road["id"]})
            db.roadmaps.delete_many({"learner_id": learner_id})
        for coll in (
            db.proficiencies,
            db.assessments,
            db.feedback,
            db.progress_events,
            db.recommendation_history,
            db.adaptive_events,
            db.chat_messages,
            db.certificates,
        ):
            coll.delete_many({"learner_id": learner_id})
        db.users.update_many({"learner_id": learner_id}, {"$set": {"learner_id": None}})
        db.learners.delete_one({"id": learner_id})
        return True
    c = connection()
    row = c.execute("SELECT id FROM learners WHERE id=?", (learner_id,)).fetchone()
    if not row:
        c.close()
        return False
    c.execute("UPDATE users SET learner_id=NULL WHERE learner_id=?", (learner_id,))
    c.execute("DELETE FROM learners WHERE id=?", (learner_id,))
    c.commit()
    c.close()
    return True


def reset_proficiencies(learner_id: int):
    if is_mongo():
        get_mongo_db().proficiencies.delete_many({"learner_id": learner_id})
        return
    c = connection()
    c.execute("DELETE FROM proficiencies WHERE learner_id=?", (learner_id,))
    c.commit()
    c.close()


def get_proficiency(learner_id: int, skill: str) -> dict | None:
    if is_mongo():
        return _clean(get_mongo_db().proficiencies.find_one({"learner_id": learner_id, "skill": skill}))
    c = connection()
    row = c.execute(
        "SELECT * FROM proficiencies WHERE learner_id=? AND skill=?", (learner_id, skill)
    ).fetchone()
    c.close()
    if not row:
        return None
    d = dict(row)
    d["evidence"] = json.loads(d["evidence"])
    return d


def upsert_proficiency(
    learner_id: int,
    skill: str,
    current_level: float,
    required_level: float,
    evidence: list[str],
):
    if is_mongo():
        get_mongo_db().proficiencies.update_one(
            {"learner_id": learner_id, "skill": skill},
            {
                "$set": {
                    "learner_id": learner_id,
                    "skill": skill,
                    "current_level": float(current_level),
                    "required_level": float(required_level),
                    "evidence": list(evidence),
                    "updated_at": _now(),
                }
            },
            upsert=True,
        )
        return
    c = connection()
    c.execute(
        "INSERT OR REPLACE INTO proficiencies(learner_id,skill,current_level,required_level,evidence,updated_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)",
        (learner_id, skill, current_level, required_level, json.dumps(evidence)),
    )
    c.commit()
    c.close()


def get_proficiencies(learner_id: int) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().proficiencies.find({"learner_id": learner_id})]
    c = connection()
    result = _rows(
        c, "SELECT skill,current_level,required_level,evidence FROM proficiencies WHERE learner_id=?", (learner_id,)
    )
    c.close()
    for r in result:
        r["evidence"] = json.loads(r["evidence"])
    return result


# ---------------- ROADMAPS & ITEMS ----------------

def ensure_roadmap_for_update(learner_id: int) -> int:
    if is_mongo():
        db = get_mongo_db()
        road = db.roadmaps.find_one({"learner_id": learner_id})
        if road:
            road_id = road["id"]
            db.roadmap_items.delete_many({"roadmap_id": road_id})
            db.roadmaps.update_one(
                {"id": road_id},
                {"$set": {"version": road.get("version", 1) + 1, "generated_at": _now()}},
            )
            return road_id
        road_id = _next_id(db, "roadmaps")
        db.roadmaps.insert_one(
            {"id": road_id, "learner_id": learner_id, "version": 1, "generated_at": _now()}
        )
        return road_id
    c = connection()
    road = c.execute("SELECT id,version FROM roadmaps WHERE learner_id=?", (learner_id,)).fetchone()
    if road:
        road_id = road["id"]
        c.execute("DELETE FROM roadmap_items WHERE roadmap_id=?", (road_id,))
        c.execute("UPDATE roadmaps SET version=?,generated_at=CURRENT_TIMESTAMP WHERE id=?", (road["version"] + 1, road_id))
    else:
        road_id = c.execute("INSERT INTO roadmaps(learner_id) VALUES(?)", (learner_id,)).lastrowid
    c.commit()
    c.close()
    return road_id


def insert_roadmap_item(roadmap_id: int, item: dict) -> int:
    if is_mongo():
        db = get_mongo_db()
        item_id = _next_id(db, "roadmap_items")
        doc = {
            "id": item_id,
            "roadmap_id": roadmap_id,
            "skill": item["skill"],
            "title": item["title"],
            "kind": item["kind"],
            "resource": dict(item["resource"]),
            "prerequisites": list(item["prerequisites"]),
            "estimated_hours": float(item["estimated_hours"]),
            "status": item["status"],
            "progress": float(item.get("progress", 0)),
            "priority": float(item["priority"]),
            "reason": item["reason"],
            "is_remedial": int(item.get("is_remedial", 0)),
        }
        db.roadmap_items.insert_one(doc)
        return item_id
    c = connection()
    item_id = c.execute(
        "INSERT INTO roadmap_items(roadmap_id,skill,title,kind,resource,prerequisites,estimated_hours,status,progress,priority,reason,is_remedial) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            roadmap_id,
            item["skill"],
            item["title"],
            item["kind"],
            json.dumps(item["resource"]),
            json.dumps(item["prerequisites"]),
            item["estimated_hours"],
            item["status"],
            item.get("progress", 0),
            item["priority"],
            item["reason"],
            int(item.get("is_remedial", 0)),
        ),
    ).lastrowid
    c.commit()
    c.close()
    return item_id


def get_roadmap_items(learner_id: int) -> list[dict]:
    if is_mongo():
        db = get_mongo_db()
        road = db.roadmaps.find_one({"learner_id": learner_id})
        if not road:
            return []
        return [_clean(d) for d in db.roadmap_items.find({"roadmap_id": road["id"]}).sort("id", 1)]
    c = connection()
    items = _rows(
        c,
        "SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE r.learner_id=? ORDER BY ri.id",
        (learner_id,),
    )
    c.close()
    for x in items:
        x["resource"] = json.loads(x["resource"])
        x["prerequisites"] = json.loads(x["prerequisites"])
    return items


def get_roadmap_item(learner_id: int, item_id: int) -> dict | None:
    if is_mongo():
        db = get_mongo_db()
        road = db.roadmaps.find_one({"learner_id": learner_id})
        if not road:
            return None
        return _clean(db.roadmap_items.find_one({"id": item_id, "roadmap_id": road["id"]}))
    c = connection()
    row = c.execute(
        "SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE ri.id=? AND r.learner_id=?",
        (item_id, learner_id),
    ).fetchone()
    c.close()
    if not row:
        return None
    d = dict(row)
    d["resource"] = json.loads(d["resource"])
    d["prerequisites"] = json.loads(d["prerequisites"])
    return d


def update_roadmap_item(item_id: int, **fields):
    if not fields:
        return
    if is_mongo():
        get_mongo_db().roadmap_items.update_one({"id": item_id}, {"$set": fields})
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [item_id]
    c = connection()
    c.execute(f"UPDATE roadmap_items SET {cols} WHERE id=?", vals)
    c.commit()
    c.close()


def has_open_remedial(roadmap_id: int, skill: str) -> bool:
    if is_mongo():
        return (
            get_mongo_db().roadmap_items.find_one(
                {"roadmap_id": roadmap_id, "skill": skill, "is_remedial": 1, "status": {"$ne": "COMPLETED"}}
            )
            is not None
        )
    c = connection()
    found = c.execute(
        "SELECT 1 FROM roadmap_items WHERE roadmap_id=? AND skill=? AND is_remedial=1 AND status!='COMPLETED'",
        (roadmap_id, skill),
    ).fetchone()
    c.close()
    return found is not None


def complete_remedial_parent(roadmap_id: int, skill: str):
    if is_mongo():
        get_mongo_db().roadmap_items.update_many(
            {"roadmap_id": roadmap_id, "skill": skill, "status": "NEEDS_REVIEW"},
            {"$set": {"status": "COMPLETED", "progress": 100}},
        )
        return
    c = connection()
    c.execute(
        "UPDATE roadmap_items SET status='COMPLETED',progress=100 WHERE roadmap_id=? AND skill=? AND status='NEEDS_REVIEW'",
        (roadmap_id, skill),
    )
    c.commit()
    c.close()


# ---------------- ASSESSMENTS, FEEDBACK, PROGRESS, RECS, EVENTS ----------------

def count_item_assessments(learner_id: int, item_id: int) -> int:
    if is_mongo():
        return int(get_mongo_db().assessments.count_documents({"learner_id": learner_id, "roadmap_item_id": item_id}))
    c = connection()
    cnt = c.execute(
        "SELECT COUNT(*) FROM assessments WHERE learner_id=? AND roadmap_item_id=?",
        (learner_id, item_id),
    ).fetchone()[0]
    c.close()
    return int(cnt)


def insert_assessment(learner_id: int, roadmap_item_id: int, skill: str, score: float, total: int, answers: dict):
    if is_mongo():
        db = get_mongo_db()
        db.assessments.insert_one(
            {
                "id": _next_id(db, "assessments"),
                "learner_id": learner_id,
                "roadmap_item_id": roadmap_item_id,
                "skill": skill,
                "score": score,
                "total": total,
                "answers": json.dumps(answers),
                "created_at": _now(),
            }
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO assessments(learner_id,roadmap_item_id,skill,score,total,answers) VALUES(?,?,?,?,?,?)",
        (learner_id, roadmap_item_id, skill, score, total, json.dumps(answers)),
    )
    c.commit()
    c.close()


def list_assessments(learner_id: int) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().assessments.find({"learner_id": learner_id}).sort("id", -1)]
    c = connection()
    res = _rows(c, "SELECT * FROM assessments WHERE learner_id=? ORDER BY id DESC", (learner_id,))
    c.close()
    return res


def insert_feedback(learner_id: int, roadmap_item_id: int, difficulty: str, usefulness: str, note: str):
    if is_mongo():
        db = get_mongo_db()
        db.feedback.insert_one(
            {
                "id": _next_id(db, "feedback"),
                "learner_id": learner_id,
                "roadmap_item_id": roadmap_item_id,
                "difficulty": difficulty,
                "usefulness": usefulness,
                "note": note,
                "created_at": _now(),
            }
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO feedback(learner_id,roadmap_item_id,difficulty,usefulness,note) VALUES(?,?,?,?,?)",
        (learner_id, roadmap_item_id, difficulty, usefulness, note),
    )
    c.commit()
    c.close()


def list_feedback(learner_id: int) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().feedback.find({"learner_id": learner_id}).sort("id", -1)]
    c = connection()
    res = _rows(c, "SELECT * FROM feedback WHERE learner_id=? ORDER BY id DESC", (learner_id,))
    c.close()
    return res


def insert_progress_event(learner_id: int, roadmap_item_id: int, event_name: str, hours: float):
    if is_mongo():
        db = get_mongo_db()
        db.progress_events.insert_one(
            {
                "id": _next_id(db, "progress_events"),
                "learner_id": learner_id,
                "roadmap_item_id": roadmap_item_id,
                "event": event_name,
                "hours": float(hours),
                "created_at": _now(),
            }
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO progress_events(learner_id,roadmap_item_id,event,hours) VALUES(?,?,?,?)",
        (learner_id, roadmap_item_id, event_name, hours),
    )
    c.commit()
    c.close()


def sum_learning_hours(learner_id: int) -> float:
    if is_mongo():
        docs = list(get_mongo_db().progress_events.find({"learner_id": learner_id}))
        return float(sum(d.get("hours", 0) for d in docs))
    c = connection()
    hours = c.execute("SELECT COALESCE(SUM(hours),0) FROM progress_events WHERE learner_id=?", (learner_id,)).fetchone()[0]
    c.close()
    return float(hours or 0)


def insert_recommendation_history(
    learner_id: int, resource_key: str, resource_title: str, skill: str, score: float, reason: str
):
    if is_mongo():
        db = get_mongo_db()
        db.recommendation_history.insert_one(
            {
                "id": _next_id(db, "recommendation_history"),
                "learner_id": learner_id,
                "resource_key": resource_key,
                "resource_title": resource_title,
                "skill": skill,
                "score": float(score),
                "reason": reason,
                "selected": 0,
                "completed": 0,
                "feedback": "",
                "created_at": _now(),
            }
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO recommendation_history(learner_id,resource_key,resource_title,skill,score,reason) VALUES(?,?,?,?,?,?)",
        (learner_id, resource_key, resource_title, skill, score, reason),
    )
    c.commit()
    c.close()


def get_recommendation_flags(learner_id: int) -> tuple[set[str], set[str]]:
    if is_mongo():
        db = get_mongo_db()
        done = {
            d["resource_key"]
            for d in db.recommendation_history.find({"learner_id": learner_id, "completed": 1})
        }
        poor = {
            d["resource_key"]
            for d in db.recommendation_history.find(
                {"learner_id": learner_id, "feedback": {"$in": ["Not Helpful", "Difficult", "Too Difficult"]}}
            )
        }
        return done, poor
    c = connection()
    done = {
        x[0]
        for x in c.execute(
            "SELECT resource_key FROM recommendation_history WHERE learner_id=? AND completed=1", (learner_id,)
        )
    }
    poor = {
        x[0]
        for x in c.execute(
            "SELECT resource_key FROM recommendation_history WHERE learner_id=? AND feedback IN ('Not Helpful','Difficult','Too Difficult')",
            (learner_id,),
        )
    }
    c.close()
    return done, poor


def mark_recommendation_feedback(learner_id: int, resource_key: str, feedback_str: str):
    if is_mongo():
        get_mongo_db().recommendation_history.update_many(
            {"learner_id": learner_id, "resource_key": resource_key},
            {"$set": {"feedback": feedback_str}},
        )
        return
    c = connection()
    c.execute(
        "UPDATE recommendation_history SET feedback=? WHERE learner_id=? AND resource_key=?",
        (feedback_str, learner_id, resource_key),
    )
    c.commit()
    c.close()


def insert_event(learner_id: int, event_type: str, message: str, details: dict | None = None):
    if is_mongo():
        db = get_mongo_db()
        db.adaptive_events.insert_one(
            {
                "id": _next_id(db, "adaptive_events"),
                "learner_id": learner_id,
                "event_type": event_type,
                "message": message,
                "details": json.dumps(details or {}),
                "created_at": _now(),
            }
        )
        return
    c = connection()
    c.execute(
        "INSERT INTO adaptive_events(learner_id,event_type,message,details) VALUES(?,?,?,?)",
        (learner_id, event_type, message, json.dumps(details or {})),
    )
    c.commit()
    c.close()


def list_events(learner_id: int, limit: int = 8) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().adaptive_events.find({"learner_id": learner_id}).sort("id", -1).limit(limit)]
    c = connection()
    res = _rows(
        c, "SELECT * FROM adaptive_events WHERE learner_id=? ORDER BY id DESC LIMIT ?", (learner_id, limit)
    )
    c.close()
    return res


# ---------------- CHAT MESSAGES ----------------

def insert_chat_message(learner_id: int, role: str, mode: str, content: str, meta: dict | None = None) -> dict:
    if is_mongo():
        db = get_mongo_db()
        mid = _next_id(db, "chat_messages")
        doc = {
            "id": mid,
            "learner_id": learner_id,
            "role": role,
            "mode": mode,
            "content": content,
            "meta": dict(meta or {}),
            "created_at": _now(),
        }
        db.chat_messages.insert_one(dict(doc))
        return doc
    c = connection()
    mid = c.execute(
        "INSERT INTO chat_messages(learner_id, role, mode, content, meta) VALUES(?,?,?,?,?)",
        (learner_id, role, mode, content, json.dumps(meta or {})),
    ).lastrowid
    c.commit()
    row = dict(
        c.execute("SELECT id, role, mode, content, meta, created_at FROM chat_messages WHERE id=?", (mid,)).fetchone()
    )
    c.close()
    row["meta"] = json.loads(row["meta"])
    return row


def list_chat_messages(learner_id: int, limit: int = 40) -> list[dict]:
    if is_mongo():
        docs = [_clean(d) for d in get_mongo_db().chat_messages.find({"learner_id": learner_id}).sort("id", 1).limit(limit)]
        return docs
    c = connection()
    msgs = _rows(
        c,
        "SELECT id, role, mode, content, meta, created_at FROM chat_messages WHERE learner_id=? ORDER BY id ASC LIMIT ?",
        (learner_id, limit),
    )
    c.close()
    for m in msgs:
        try:
            m["meta"] = json.loads(m["meta"])
        except Exception:
            m["meta"] = {}
    return msgs


def clear_chat_messages(learner_id: int):
    if is_mongo():
        get_mongo_db().chat_messages.delete_many({"learner_id": learner_id})
        return
    c = connection()
    c.execute("DELETE FROM chat_messages WHERE learner_id=?", (learner_id,))
    c.commit()
    c.close()


# ---------------- CERTIFICATES ----------------

def get_certificate_by_skill(learner_id: int, skill: str) -> dict | None:
    if is_mongo():
        return _clean(get_mongo_db().certificates.find_one({"learner_id": learner_id, "skill": skill}))
    c = connection()
    row = c.execute(
        "SELECT * FROM certificates WHERE learner_id=? AND skill=?", (learner_id, skill)
    ).fetchone()
    c.close()
    return dict(row) if row else None


def upsert_certificate(
    learner_id: int,
    code: str,
    learner_name: str,
    skill: str,
    course_title: str,
    score: float,
    assessment_type: str,
) -> dict:
    if is_mongo():
        db = get_mongo_db()
        existing = get_certificate_by_skill(learner_id, skill)
        if existing:
            if score > existing["score"]:
                db.certificates.update_one(
                    {"id": existing["id"]},
                    {"$set": {"score": score, "course_title": course_title, "certificate_code": code, "issued_at": _now()}},
                )
            return get_certificate_by_skill(learner_id, skill)
        cid = _next_id(db, "certificates")
        doc = {
            "id": cid,
            "learner_id": learner_id,
            "certificate_code": code,
            "learner_name": learner_name,
            "skill": skill,
            "course_title": course_title,
            "score": float(score),
            "assessment_type": assessment_type,
            "issued_at": _now(),
        }
        db.certificates.insert_one(dict(doc))
        return doc
    c = connection()
    existing = c.execute(
        "SELECT * FROM certificates WHERE learner_id=? AND skill=?", (learner_id, skill)
    ).fetchone()
    if existing:
        existing_dict = dict(existing)
        if score > existing_dict["score"]:
            c.execute(
                "UPDATE certificates SET score=?, course_title=?, certificate_code=?, issued_at=CURRENT_TIMESTAMP WHERE id=?",
                (score, course_title, code, existing_dict["id"]),
            )
            c.commit()
            row = dict(c.execute("SELECT * FROM certificates WHERE id=?", (existing_dict["id"],)).fetchone())
            c.close()
            return row
        c.close()
        return existing_dict
    cid = c.execute(
        "INSERT INTO certificates(learner_id, certificate_code, learner_name, skill, course_title, score, assessment_type) VALUES(?,?,?,?,?,?,?)",
        (learner_id, code, learner_name, skill, course_title, score, assessment_type),
    ).lastrowid
    c.commit()
    row = dict(c.execute("SELECT * FROM certificates WHERE id=?", (cid,)).fetchone())
    c.close()
    return row


def list_certificates(learner_id: int) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().certificates.find({"learner_id": learner_id}).sort("id", -1)]
    c = connection()
    res = _rows(c, "SELECT * FROM certificates WHERE learner_id=? ORDER BY id DESC", (learner_id,))
    c.close()
    return res


# ---------------- ADMIN AGGREGATIONS ----------------

def admin_overview_data() -> dict:
    if is_mongo():
        db = get_mongo_db()
        users_count = db.users.count_documents({})
        learners = list(db.learners.find({}))
        learners_count = len(learners)
        roadmaps_count = db.roadmaps.count_documents({})
        assessments = list(db.assessments.find({}))
        assessments_count = len(assessments)
        avg_score = round(sum(a.get("score", 0) for a in assessments) / assessments_count, 1) if assessments_count else 0.0
        certificates_count = db.certificates.count_documents({})
        chat_messages_count = db.chat_messages.count_documents({})
        total_hours = round(sum(p.get("hours", 0) for p in db.progress_events.find({})), 1)

        from collections import Counter, defaultdict
        role_counts = Counter(l.get("target_role", "Unknown") for l in learners)
        role_dist = [{"target_role": k, "count": v} for k, v in role_counts.most_common()]

        gap_map = defaultdict(list)
        for p in db.proficiencies.find({}):
            if p.get("current_level", 0) < p.get("required_level", 0):
                gap_map[p["skill"]].append(p["required_level"] - p["current_level"])
        weak_skills = sorted(
            [
                {"skill": sk, "learners": len(vals), "avg_gap": round(sum(vals) / len(vals), 1)}
                for sk, vals in gap_map.items()
            ],
            key=lambda x: x["avg_gap"],
            reverse=True,
        )[:8]

        lmap = {l["id"]: l for l in learners}
        recent_events = []
        for ev in list(db.adaptive_events.find({}).sort("id", -1).limit(15)):
            lr = lmap.get(ev.get("learner_id"), {})
            recent_events.append(
                {
                    "id": ev["id"],
                    "learner_id": ev.get("learner_id"),
                    "learner_name": lr.get("name"),
                    "target_role": lr.get("target_role"),
                    "event_type": ev["event_type"],
                    "message": ev["message"],
                    "created_at": ev.get("created_at"),
                }
            )
        return {
            "stats": {
                "users_count": users_count,
                "learners_count": learners_count,
                "roadmaps_count": roadmaps_count,
                "assessments_count": assessments_count,
                "avg_assessment_score": avg_score,
                "certificates_count": certificates_count,
                "chat_messages_count": chat_messages_count,
                "total_learning_hours": total_hours,
            },
            "role_distribution": role_dist,
            "weakest_skills": weak_skills,
            "recent_events": recent_events,
        }

    c = connection()
    users_count = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    learners_count = c.execute("SELECT COUNT(*) FROM learners").fetchone()[0]
    roadmaps_count = c.execute("SELECT COUNT(*) FROM roadmaps").fetchone()[0]
    assessments_count = c.execute("SELECT COUNT(*) FROM assessments").fetchone()[0]
    avg_score_row = c.execute("SELECT AVG(score) FROM assessments").fetchone()[0]
    certificates_count = c.execute("SELECT COUNT(*) FROM certificates").fetchone()[0]
    chat_messages_count = c.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
    total_hours = c.execute("SELECT COALESCE(SUM(hours), 0) FROM progress_events").fetchone()[0]
    role_dist = _rows(
        c, "SELECT target_role, COUNT(*) AS count FROM learners GROUP BY target_role ORDER BY count DESC"
    )
    weak_skills = _rows(
        c,
        """
        SELECT skill, COUNT(*) AS learners, ROUND(AVG(required_level - current_level), 1) AS avg_gap
        FROM proficiencies
        WHERE current_level < required_level
        GROUP BY skill
        ORDER BY avg_gap DESC
        LIMIT 8
        """,
    )
    recent_events = _rows(
        c,
        """
        SELECT e.id, e.learner_id, l.name AS learner_name, l.target_role, e.event_type, e.message, e.created_at
        FROM adaptive_events e
        LEFT JOIN learners l ON l.id = e.learner_id
        ORDER BY e.id DESC
        LIMIT 15
        """,
    )
    c.close()
    return {
        "stats": {
            "users_count": users_count,
            "learners_count": learners_count,
            "roadmaps_count": roadmaps_count,
            "assessments_count": assessments_count,
            "avg_assessment_score": round(float(avg_score_row or 0), 1),
            "certificates_count": certificates_count,
            "chat_messages_count": chat_messages_count,
            "total_learning_hours": round(float(total_hours or 0), 1),
        },
        "role_distribution": role_dist,
        "weakest_skills": weak_skills,
        "recent_events": recent_events,
    }


def admin_learners_data() -> list[dict]:
    if is_mongo():
        db = get_mongo_db()
        learners = list(db.learners.find({}).sort("id", -1))
        users_by_lid = {u["learner_id"]: u for u in db.users.find({"learner_id": {"$ne": None}})}
        out = []
        for lr in learners:
            lid = lr["id"]
            road = db.roadmaps.find_one({"learner_id": lid})
            items = list(db.roadmap_items.find({"roadmap_id": road["id"]})) if road else []
            done = sum(1 for x in items if x.get("status") == "COMPLETED")
            total = len(items)
            assess_list = list(db.assessments.find({"learner_id": lid}))
            avg_sc = round(sum(a.get("score", 0) for a in assess_list) / len(assess_list), 1) if assess_list else 0.0
            cert_count = db.certificates.count_documents({"learner_id": lid})
            hours = round(sum(p.get("hours", 0) for p in db.progress_events.find({"learner_id": lid})), 1)
            u = users_by_lid.get(lid, {})
            out.append(
                {
                    "id": lid,
                    "name": lr["name"],
                    "user_email": u.get("email"),
                    "user_id": u.get("id"),
                    "goal": lr["goal"],
                    "target_role": lr["target_role"],
                    "experience": lr["experience"],
                    "weekly_hours": lr["weekly_hours"],
                    "timeline": lr["timeline"],
                    "progress": round(done / total * 100) if total else 0,
                    "completed_items": done,
                    "total_items": total,
                    "assessments_count": len(assess_list),
                    "avg_score": avg_sc,
                    "certificates_count": cert_count,
                    "learning_hours": hours,
                    "created_at": lr.get("created_at"),
                }
            )
        return out

    c = connection()
    learners = _rows(
        c,
        """
        SELECT l.*, u.email AS user_email, u.id AS user_id
        FROM learners l
        LEFT JOIN users u ON u.learner_id = l.id
        ORDER BY l.id DESC
        """,
    )
    out = []
    for lr in learners:
        lid = lr["id"]
        items = _rows(
            c,
            "SELECT ri.status FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE r.learner_id=?",
            (lid,),
        )
        done = sum(1 for x in items if x["status"] == "COMPLETED")
        total = len(items)
        assess_stats = c.execute(
            "SELECT COUNT(*), COALESCE(AVG(score), 0) FROM assessments WHERE learner_id=?", (lid,)
        ).fetchone()
        cert_count = c.execute("SELECT COUNT(*) FROM certificates WHERE learner_id=?", (lid,)).fetchone()[0]
        hours = c.execute("SELECT COALESCE(SUM(hours), 0) FROM progress_events WHERE learner_id=?", (lid,)).fetchone()[0]
        out.append(
            {
                "id": lid,
                "name": lr["name"],
                "user_email": lr.get("user_email"),
                "user_id": lr.get("user_id"),
                "goal": lr["goal"],
                "target_role": lr["target_role"],
                "experience": lr["experience"],
                "weekly_hours": lr["weekly_hours"],
                "timeline": lr["timeline"],
                "progress": round(done / total * 100) if total else 0,
                "completed_items": done,
                "total_items": total,
                "assessments_count": assess_stats[0],
                "avg_score": round(float(assess_stats[1] or 0), 1),
                "certificates_count": cert_count,
                "learning_hours": round(float(hours or 0), 1),
                "created_at": lr["created_at"],
            }
        )
    c.close()
    return out


def admin_assessments_data(limit: int = 50) -> list[dict]:
    if is_mongo():
        db = get_mongo_db()
        lmap = {l["id"]: l for l in db.learners.find({})}
        out = []
        for a in list(db.assessments.find({}).sort("id", -1).limit(limit)):
            lr = lmap.get(a.get("learner_id"), {})
            out.append(
                {
                    "id": a["id"],
                    "learner_id": a["learner_id"],
                    "learner_name": lr.get("name"),
                    "target_role": lr.get("target_role"),
                    "skill": a["skill"],
                    "score": a["score"],
                    "total": a["total"],
                    "created_at": a.get("created_at"),
                }
            )
        return out
    c = connection()
    data = _rows(
        c,
        """
        SELECT a.id, a.learner_id, l.name AS learner_name, l.target_role, a.skill, a.score, a.total, a.created_at
        FROM assessments a
        LEFT JOIN learners l ON l.id = a.learner_id
        ORDER BY a.id DESC
        LIMIT ?
        """,
        (limit,),
    )
    c.close()
    return data


def admin_certificates_data(limit: int = 50) -> list[dict]:
    if is_mongo():
        return [_clean(d) for d in get_mongo_db().certificates.find({}).sort("id", -1).limit(limit)]
    c = connection()
    data = _rows(
        c,
        """
        SELECT c.id, c.learner_id, c.certificate_code, c.learner_name, c.skill, c.course_title, c.score, c.assessment_type, c.issued_at
        FROM certificates c
        ORDER BY c.id DESC
        LIMIT ?
        """,
        (limit,),
    )
    c.close()
    return data


def admin_events_data(limit: int = 50) -> list[dict]:
    if is_mongo():
        db = get_mongo_db()
        lmap = {l["id"]: l for l in db.learners.find({})}
        out = []
        for ev in list(db.adaptive_events.find({}).sort("id", -1).limit(limit)):
            lr = lmap.get(ev.get("learner_id"), {})
            out.append(
                {
                    "id": ev["id"],
                    "learner_id": ev.get("learner_id"),
                    "learner_name": lr.get("name"),
                    "target_role": lr.get("target_role"),
                    "event_type": ev["event_type"],
                    "message": ev["message"],
                    "created_at": ev.get("created_at"),
                }
            )
        return out
    c = connection()
    data = _rows(
        c,
        """
        SELECT e.id, e.learner_id, l.name AS learner_name, l.target_role, e.event_type, e.message, e.created_at
        FROM adaptive_events e
        LEFT JOIN learners l ON l.id = e.learner_id
        ORDER BY e.id DESC
        LIMIT ?
        """,
        (limit,),
    )
    c.close()
    return data
