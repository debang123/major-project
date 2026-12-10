import json
import os
import sqlite3
from pathlib import Path

def _load_env_file():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(env_path)
    except Exception:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


_load_env_file()

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = Path("/tmp/learnpath.db") if os.getenv("VERCEL") else ROOT / "learnpath.db"


def connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # If MongoDB is configured, initialize MongoDB indexes as well
    from . import store
    if store.is_mongo():
        store.init_mongo_indexes()
        return

    conn = connection()
    conn.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS learners (
      id INTEGER PRIMARY KEY, name TEXT DEFAULT 'Learner', background TEXT DEFAULT '',
      goal TEXT NOT NULL, target_role TEXT NOT NULL, experience TEXT NOT NULL,
      interests TEXT NOT NULL DEFAULT '[]', preferences TEXT NOT NULL DEFAULT '{}',
      weekly_hours INTEGER NOT NULL, timeline TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS proficiencies (
      learner_id INTEGER, skill TEXT, current_level REAL NOT NULL, required_level REAL NOT NULL,
      evidence TEXT NOT NULL DEFAULT '[]', updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (learner_id, skill), FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS roadmaps (
      id INTEGER PRIMARY KEY, learner_id INTEGER UNIQUE, version INTEGER NOT NULL DEFAULT 1,
      generated_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS roadmap_items (
      id INTEGER PRIMARY KEY, roadmap_id INTEGER, skill TEXT NOT NULL, title TEXT NOT NULL,
      kind TEXT NOT NULL, resource TEXT NOT NULL, prerequisites TEXT NOT NULL, estimated_hours REAL NOT NULL,
      status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, priority REAL NOT NULL, reason TEXT NOT NULL,
      is_remedial INTEGER NOT NULL DEFAULT 0, FOREIGN KEY(roadmap_id) REFERENCES roadmaps(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS assessments (
      id INTEGER PRIMARY KEY, learner_id INTEGER, roadmap_item_id INTEGER, skill TEXT, score REAL,
      total INTEGER, answers TEXT DEFAULT '[]', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS feedback (
      id INTEGER PRIMARY KEY, learner_id INTEGER, roadmap_item_id INTEGER, difficulty TEXT, usefulness TEXT,
      note TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS progress_events (
      id INTEGER PRIMARY KEY, learner_id INTEGER, roadmap_item_id INTEGER, event TEXT, hours REAL DEFAULT 0,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS recommendation_history (
      id INTEGER PRIMARY KEY, learner_id INTEGER NOT NULL, resource_key TEXT NOT NULL,
      resource_title TEXT NOT NULL, skill TEXT NOT NULL, score REAL NOT NULL,
      reason TEXT NOT NULL, selected INTEGER NOT NULL DEFAULT 0, completed INTEGER NOT NULL DEFAULT 0,
      feedback TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS adaptive_events (
      id INTEGER PRIMARY KEY, learner_id INTEGER NOT NULL, event_type TEXT NOT NULL,
      message TEXT NOT NULL, details TEXT NOT NULL DEFAULT '{}', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS chat_messages (
      id INTEGER PRIMARY KEY, learner_id INTEGER NOT NULL, role TEXT NOT NULL,
      mode TEXT NOT NULL DEFAULT 'qa', content TEXT NOT NULL,
      meta TEXT NOT NULL DEFAULT '{}', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS certificates (
      id INTEGER PRIMARY KEY, learner_id INTEGER NOT NULL, certificate_code TEXT NOT NULL,
      learner_name TEXT NOT NULL, skill TEXT NOT NULL, course_title TEXT NOT NULL,
      score REAL NOT NULL, assessment_type TEXT NOT NULL DEFAULT 'skill',
      issued_at TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(learner_id, skill),
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY,
      name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE,
      password_hash TEXT NOT NULL DEFAULT '',
      role TEXT NOT NULL DEFAULT 'learner',
      learner_id INTEGER,
      auth_provider TEXT NOT NULL DEFAULT 'password',
      google_sub TEXT DEFAULT '',
      avatar_url TEXT DEFAULT '',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(learner_id) REFERENCES learners(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS user_sessions (
      token TEXT PRIMARY KEY,
      user_id INTEGER NOT NULL,
      expires_at TEXT NOT NULL,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    # Lightweight forward migrations keep existing demo databases usable.
    columns = {r[1] for r in conn.execute("PRAGMA table_info(learners)")}
    if "updated_at" not in columns:
        conn.execute("ALTER TABLE learners ADD COLUMN updated_at TEXT")

    user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
    if "auth_provider" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'password'")
    if "google_sub" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN google_sub TEXT DEFAULT ''")
    if "avatar_url" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN avatar_url TEXT DEFAULT ''")

    conn.commit()
    conn.close()


def catalog(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))
