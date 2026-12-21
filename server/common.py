"""
PENDAY — éléments communs du serveur : base de données, session, validation,
limites d'usage. Aucun contenu n'est créé ici : les tables démarrent vides.
"""
from __future__ import annotations

import os
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import closing
from datetime import date
from functools import wraps
from pathlib import Path

from flask import g, jsonify, request, session

SERVER_DIR = Path(__file__).resolve().parent
SITE_DIR = SERVER_DIR.parent  # dossier penday/ (le site)
DB_PATH = Path(os.environ.get("PENDAY_DB", SERVER_DIR / "penday.db"))
# Fichiers envoyés par les utilisateurs : hors du site, servis uniquement par /media/ (connexion requise).
UPLOAD_DIR = Path(os.environ.get("PENDAY_UPLOADS", SERVER_DIR / "uploads"))

# ---------------------------------------------------------------- limites
JSON_MAX = 16 * 1024  # taille maximale d'une requête JSON
RATE_MAX = int(os.environ.get("PENDAY_RATE_MAX", "10"))  # essais de connexion / inscription
RATE_WINDOW = int(os.environ.get("PENDAY_RATE_WINDOW", "300"))  # secondes
WRITE_MAX = int(os.environ.get("PENDAY_WRITE_MAX", "60"))  # actions d'écriture / minute / utilisateur
UPLOAD_MAX = int(os.environ.get("PENDAY_UPLOAD_MAX", "20"))  # envois de fichiers / 10 min / utilisateur

# ---------------------------------------------------------------- schéma
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    bio           TEXT NOT NULL DEFAULT '',
    avatar        TEXT              -- nom du fichier de la photo de profil (dans uploads/), facultatif
);

-- PULSE (kind = 'post') et Réel (kind = 'reel') partagent la même table :
-- mêmes j'aime, commentaires, enregistrements et partages.
CREATE TABLE IF NOT EXISTS posts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('post', 'reel')),
    body       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    circle_id  INTEGER REFERENCES circles(id) ON DELETE CASCADE,  -- NULL = publication du fil général
    edited_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_kind_id ON posts (kind, id DESC);

CREATE TABLE IF NOT EXISTS media (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    post_id    INTEGER REFERENCES posts(id) ON DELETE CASCADE,  -- NULL tant que non publié
    filename   TEXT NOT NULL UNIQUE,
    kind       TEXT NOT NULL CHECK (kind IN ('image', 'video')),
    mime       TEXT NOT NULL,
    size       INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_media_post ON media (post_id);

CREATE TABLE IF NOT EXISTS likes (
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS saves (
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS shares (
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments (post_id, id);

-- Cercle (communautés)
CREATE TABLE IF NOT EXISTS circles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,  -- créateur
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS circle_members (
    circle_id INTEGER NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (circle_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_circle_members_user ON circle_members (user_id);

-- Notifications : quelqu'un a aimé ou commenté une de mes publications
CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,  -- destinataire
    actor_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type       TEXT NOT NULL CHECK (type IN ('like', 'comment')),
    post_id    INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id, id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_like ON notifications (user_id, actor_id, post_id) WHERE type = 'like';

-- Discussions
CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body         TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_pair ON messages (sender_id, recipient_id, id);
CREATE INDEX IF NOT EXISTS idx_messages_inbox ON messages (recipient_id, read_at);

-- Option : Opportunités
CREATE TABLE IF NOT EXISTS opportunities (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type         TEXT NOT NULL,
    title        TEXT NOT NULL,
    organization TEXT NOT NULL,
    description  TEXT NOT NULL,
    location     TEXT NOT NULL DEFAULT '',
    country      TEXT NOT NULL DEFAULT '',
    deadline     TEXT,           -- AAAA-MM-JJ, facultatif
    link         TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_opps_type ON opportunities (type, id DESC);

-- Option : Projets
CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL,
    description     TEXT NOT NULL,
    location        TEXT NOT NULL DEFAULT '',
    partners_wanted INTEGER NOT NULL DEFAULT 0,
    partner_profile TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


# Colonnes ajoutées après la première version : une base déjà créée est complétée
# automatiquement au démarrage (aucune donnée n'est perdue).
MIGRATIONS = [
    ("users", "bio", "TEXT NOT NULL DEFAULT ''"),
    ("users", "avatar", "TEXT"),
    ("posts", "circle_id", "INTEGER REFERENCES circles(id) ON DELETE CASCADE"),
    ("posts", "edited_at", "TEXT"),
    ("comments", "edited_at", "TEXT"),
]
LATE_INDEXES = "CREATE INDEX IF NOT EXISTS idx_posts_circle ON posts (circle_id, id DESC);"


def migrate(conn: sqlite3.Connection) -> None:
    for table, column, ddl in MIGRATIONS:
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    conn.executescript(LATE_INDEXES)


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")  # lectures et écritures simultanées
        conn.executescript(SCHEMA)
        migrate(conn)
        conn.commit()
    cleanup_orphan_media()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def delete_files(names) -> None:
    """Supprime des fichiers envoyés (noms générés par le serveur uniquement)."""
    for name in names:
        try:
            (UPLOAD_DIR / name).unlink(missing_ok=True)
        except OSError:
            pass


def cleanup_orphan_media(max_age: str = "-1 day") -> None:
    """Efface les fichiers envoyés mais jamais publiés depuis plus d'un jour."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute(
            "SELECT id, filename FROM media WHERE post_id IS NULL AND created_at < datetime('now', ?)",
            (max_age,),
        ).fetchall()
        for media_id, _name in rows:
            conn.execute("DELETE FROM media WHERE id = ?", (media_id,))
        conn.commit()
    delete_files(name for _id, name in rows)


# ---------------------------------------------------------------- réponses et lecture JSON
def error(message: str, status: int, fields: dict | None = None):
    body = {"error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def read_json() -> dict | None:
    if not request.is_json:
        return None
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def text(data: dict, key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


def field_text(
    data: dict,
    key: str,
    label: str,
    fields: dict,
    *,
    max_len: int,
    min_len: int = 1,
    required: bool = True,
) -> str:
    """Lit un texte du JSON, le nettoie et note l'erreur dans `fields` s'il est invalide."""
    value = data.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            fields[key] = f"{label} : champ obligatoire."
        return ""
    if not isinstance(value, str):
        fields[key] = f"{label} : valeur invalide."
        return ""
    value = value.replace("\x00", "").strip()
    if len(value) < min_len or len(value) > max_len:
        fields[key] = f"{label} : entre {min_len} et {max_len} caractères."
        return ""
    return value


def clean_url(data: dict, key: str, label: str, fields: dict) -> str:
    """Lien facultatif : http(s) uniquement (refuse javascript:, data:, etc.)."""
    from urllib.parse import urlsplit

    value = data.get(key)
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        fields[key] = f"{label} : valeur invalide."
        return ""
    value = value.strip()
    parts = urlsplit(value)
    if len(value) > 500 or parts.scheme not in ("http", "https") or not parts.netloc or any(c.isspace() for c in value):
        fields[key] = f"{label} : adresse http(s) valide requise (500 caractères max)."
        return ""
    return value


def clean_date(data: dict, key: str, label: str, fields: dict) -> str | None:
    value = data.get(key)
    if value is None or value == "":
        return None
    try:
        if not isinstance(value, str):
            raise ValueError
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        fields[key] = f"{label} : date au format AAAA-MM-JJ."
        return None


def iso(ts: str | None) -> str | None:
    """'2026-12-05 10:30:00' (UTC, SQLite) → '2026-12-05T10:30:00Z'."""
    return ts.replace(" ", "T") + "Z" if ts else None


def like_pattern(query: str) -> str:
    """Motif LIKE sûr : % _ et \\ saisis par l'utilisateur sont pris littéralement."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def page_params(default: int = 20, maximum: int = 50) -> tuple[int, int | None]:
    """(limit, before) depuis ?limit=&before= — valeurs invalides ignorées."""
    try:
        limit = min(max(int(request.args.get("limit", default)), 1), maximum)
    except ValueError:
        limit = default
    try:
        before = int(request.args["before"]) if "before" in request.args else None
    except ValueError:
        before = None
    return limit, before


def avatar_url(filename: str | None) -> str | None:
    return f"/media/{filename}" if filename else None


def author(user_id: int, name: str, avatar: str | None = None) -> dict:
    """Ce que les autres utilisateurs voient d'un compte : jamais l'e-mail."""
    return {"id": user_id, "name": name, "avatar": avatar_url(avatar)}


# ---------------------------------------------------------------- limitation d'usage (mémoire, par processus)
_attempts: dict = defaultdict(deque)


def hit(bucket: str, key, limit: int, window: int) -> bool:
    """Enregistre une action ; renvoie True si la limite est DÉPASSÉE (action à refuser)."""
    queue = _attempts[(bucket, key)]
    now = time.monotonic()
    while queue and now - queue[0] > window:
        queue.popleft()
    if len(queue) >= limit:
        return True
    queue.append(now)
    return False


def is_rate_limited(bucket: str) -> bool:
    queue = _attempts[(bucket, request.remote_addr)]
    now = time.monotonic()
    while queue and now - queue[0] > RATE_WINDOW:
        queue.popleft()
    return len(queue) >= RATE_MAX


def record_attempt(bucket: str) -> None:
    _attempts[(bucket, request.remote_addr)].append(time.monotonic())


# ---------------------------------------------------------------- utilisateur connecté
_UNSET = object()


def current_user() -> sqlite3.Row | None:
    """Utilisateur de la session en cours, ou None (session absente ou périmée)."""
    cached = g.get("_user", _UNSET)
    if cached is not _UNSET:
        return cached
    user_id = session.get("user_id")
    row = None
    if user_id is not None:
        row = get_db().execute("SELECT id, name, email, bio, avatar FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            session.clear()  # le compte n'existe plus
    g._user = row
    return row


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return error("Non connecté.", 401)
        g.user = user
        return view(*args, **kwargs)

    return wrapper


def write_action(view):
    """Connexion requise + limite d'actions d'écriture par minute et par utilisateur."""

    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if hit("write", g.user["id"], WRITE_MAX, 60):
            return error("Trop d'actions en peu de temps. Réessayez dans une minute.", 429)
        return view(*args, **kwargs)

    return wrapper
