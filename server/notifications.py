"""
PENDAY — notifications.

Une notification est créée quand quelqu'un d'autre aime (une seule fois par personne et par
publication) ou commente une de mes publications ou un de mes Réels. On ne se notifie jamais
soi-même ; retirer son j'aime retire la notification.

  GET  /api/notifications       liste (récentes d'abord), pagination ?before=
  POST /api/notifications/read  marque tout comme lu
  GET  /api/unread              { messages, notifications } : pastilles du menu et de la cloche
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify

from common import author, get_db, iso, login_required, page_params, write_action

bp = Blueprint("notifications", __name__)

EXCERPT = 80


def notify(db, recipient_id: int, actor_id: int, type_: str, post_id: int) -> None:
    """À appeler avant le commit de l'action qui le déclenche."""
    if recipient_id == actor_id:
        return
    db.execute(
        "INSERT OR IGNORE INTO notifications (user_id, actor_id, type, post_id) VALUES (?, ?, ?, ?)",
        (recipient_id, actor_id, type_, post_id),
    )


def unnotify_like(db, recipient_id: int, actor_id: int, post_id: int) -> None:
    db.execute(
        "DELETE FROM notifications WHERE user_id = ? AND actor_id = ? AND post_id = ? AND type = 'like'",
        (recipient_id, actor_id, post_id),
    )


@bp.get("/api/notifications")
@login_required
def list_notifications():
    limit, before = page_params(default=20, maximum=50)
    rows = get_db().execute(
        """
        SELECT n.id, n.type, n.created_at, n.read_at, n.post_id,
               u.id AS actor_id, u.name AS actor_name, u.avatar AS actor_avatar,
               p.kind AS post_kind, p.body AS post_body
        FROM notifications n
        JOIN users u ON u.id = n.actor_id
        JOIN posts p ON p.id = n.post_id
        WHERE n.user_id = :me AND (:before IS NULL OR n.id < :before)
        ORDER BY n.id DESC
        LIMIT :limit
        """,
        {"me": g.user["id"], "before": before, "limit": limit},
    ).fetchall()
    return jsonify(
        {
            "notifications": [
                {
                    "id": r["id"],
                    "type": r["type"],
                    "actor": author(r["actor_id"], r["actor_name"], r["actor_avatar"]),
                    "post": {"id": r["post_id"], "kind": r["post_kind"], "excerpt": r["post_body"][:EXCERPT]},
                    "created_at": iso(r["created_at"]),
                    "read": r["read_at"] is not None,
                }
                for r in rows
            ],
            "next_before": rows[-1]["id"] if len(rows) == limit else None,
        }
    )


@bp.post("/api/notifications/read")
@write_action
def mark_read():
    db = get_db()
    db.execute("UPDATE notifications SET read_at = CURRENT_TIMESTAMP WHERE user_id = ? AND read_at IS NULL", (g.user["id"],))
    db.commit()
    return jsonify({"unread": 0})


@bp.get("/api/unread")
@login_required
def unread():
    db = get_db()
    me = g.user["id"]
    return jsonify(
        {
            "messages": db.execute(
                "SELECT COUNT(*) FROM messages WHERE recipient_id = ? AND read_at IS NULL", (me,)
            ).fetchone()[0],
            "notifications": db.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND read_at IS NULL", (me,)
            ).fetchone()[0],
        }
    )
