"""
PENDAY — Discussions (messages privés entre deux utilisateurs).

Pas de temps réel : le navigateur interroge régulièrement
GET /api/messages/<id>?after=<dernier id> pour recevoir les nouveaux messages.
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from common import (
    author,
    error,
    field_text,
    get_db,
    iso,
    like_pattern,
    login_required,
    page_params,
    read_json,
    write_action,
)

bp = Blueprint("messages", __name__)

MESSAGE_MAX = 2000
SEARCH_MIN = 2


def serialize_message(row) -> dict:
    return {
        "id": row["id"],
        "from_me": row["sender_id"] == g.user["id"],
        "body": row["body"],
        "created_at": iso(row["created_at"]),
        "read": row["read_at"] is not None,
    }


@bp.get("/api/users")
@login_required
def search_users():
    """Trouver quelqu'un par son nom pour lui écrire (2 caractères minimum, jamais d'e-mail)."""
    q = request.args.get("q", "").strip()
    if len(q) < SEARCH_MIN:
        return error(f"Saisissez au moins {SEARCH_MIN} caractères.", 400)
    rows = get_db().execute(
        "SELECT id, name, avatar FROM users WHERE id != ? AND name LIKE ? ESCAPE '\\' ORDER BY name LIMIT 20",
        (g.user["id"], like_pattern(q)),
    ).fetchall()
    return jsonify({"users": [author(r["id"], r["name"], r["avatar"]) for r in rows]})


@bp.get("/api/conversations")
@login_required
def conversations():
    limit, before = page_params(default=30, maximum=100)
    me = g.user["id"]
    rows = get_db().execute(
        """
        SELECT other.id AS other_id, other.name AS other_name, other.avatar AS other_avatar,
               m.id, m.sender_id, m.body, m.created_at, m.read_at,
               (SELECT COUNT(*) FROM messages x
                 WHERE x.sender_id = other.id AND x.recipient_id = :me AND x.read_at IS NULL) AS unread
        FROM (SELECT MAX(id) AS mid FROM messages
               WHERE sender_id = :me OR recipient_id = :me
               GROUP BY CASE WHEN sender_id = :me THEN recipient_id ELSE sender_id END) t
        JOIN messages m ON m.id = t.mid
        JOIN users other ON other.id = CASE WHEN m.sender_id = :me THEN m.recipient_id ELSE m.sender_id END
        WHERE (:before IS NULL OR m.id < :before)
        ORDER BY m.id DESC
        LIMIT :limit
        """,
        {"me": me, "before": before, "limit": limit},
    ).fetchall()
    return jsonify(
        {
            "conversations": [
                {
                    "user": author(r["other_id"], r["other_name"], r["other_avatar"]),
                    "last_message": serialize_message(r),
                    "unread": r["unread"],
                }
                for r in rows
            ],
            "next_before": rows[-1]["id"] if len(rows) == limit else None,
        }
    )


@bp.get("/api/messages/unread")
@login_required
def unread_count():
    n = get_db().execute(
        "SELECT COUNT(*) FROM messages WHERE recipient_id = ? AND read_at IS NULL", (g.user["id"],)
    ).fetchone()[0]
    return jsonify({"unread": n})


def other_user(user_id: int):
    return get_db().execute("SELECT id, name, avatar FROM users WHERE id = ?", (user_id,)).fetchone()


@bp.get("/api/messages/<int:user_id>")
@login_required
def thread(user_id: int):
    """
    Conversation avec user_id.
      sans paramètre / ?before=N : les messages les plus récents (ou plus anciens que N),
                                   renvoyés du plus ancien au plus récent ;
      ?after=N : les messages arrivés après N (pour rafraîchir).
    Les messages reçus affichés sont marqués comme lus.
    """
    me = g.user["id"]
    other = other_user(user_id)
    if other is None or user_id == me:
        return error("Utilisateur introuvable.", 404)
    limit, before = page_params(default=30, maximum=100)
    db = get_db()
    pair = "((sender_id = :me AND recipient_id = :other) OR (sender_id = :other AND recipient_id = :me))"
    params = {"me": me, "other": user_id, "limit": limit}

    if "after" in request.args:
        try:
            params["after"] = int(request.args["after"])
        except ValueError:
            return error("Paramètre « after » invalide.", 400)
        rows = db.execute(
            f"SELECT * FROM messages WHERE {pair} AND id > :after ORDER BY id LIMIT :limit", params
        ).fetchall()
        next_before = None
    else:
        params["before"] = before
        rows = db.execute(
            f"SELECT * FROM messages WHERE {pair} AND (:before IS NULL OR id < :before) ORDER BY id DESC LIMIT :limit",
            params,
        ).fetchall()
        next_before = rows[-1]["id"] if len(rows) == limit else None
        rows = rows[::-1]

    ids = [r["id"] for r in rows if r["recipient_id"] == me and r["read_at"] is None]
    if ids:
        marks = ",".join("?" * len(ids))
        db.execute(f"UPDATE messages SET read_at = CURRENT_TIMESTAMP WHERE id IN ({marks})", ids)
        db.commit()
    messages = [serialize_message(r) for r in rows]
    for m, r in zip(messages, rows):  # ce que l'on vient de lire est lu
        if r["id"] in ids:
            m["read"] = True
    return jsonify({"user": author(other["id"], other["name"], other["avatar"]), "messages": messages, "next_before": next_before})


@bp.post("/api/messages/<int:user_id>")
@write_action
def send(user_id: int):
    if user_id == g.user["id"]:
        return error("Vous ne pouvez pas vous écrire à vous-même.", 400)
    if other_user(user_id) is None:
        return error("Utilisateur introuvable.", 404)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    fields: dict = {}
    body = field_text(data, "body", "Le message", fields, max_len=MESSAGE_MAX)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db = get_db()
    cursor = db.execute(
        "INSERT INTO messages (sender_id, recipient_id, body) VALUES (?, ?, ?)", (g.user["id"], user_id, body)
    )
    db.commit()
    row = db.execute("SELECT * FROM messages WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"message": serialize_message(row)}), 201
