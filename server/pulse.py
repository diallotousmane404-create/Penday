"""
PENDAY — PULSE (publications) et Réel (vidéos).

Une publication (kind « post ») peut contenir du texte, jusqu'à 4 images OU 1 vidéo.
Un Réel (kind « reel ») contient exactement 1 vidéo et une légende facultative.
J'aime, commentaires, enregistrements et partages fonctionnent pareil pour les deux.
Une publication peut appartenir à un cercle (circle_id, voir circles.py) : elle n'apparaît
alors que dans ce cercle et sur le profil de son auteur, pas dans le fil général.

Les fichiers sont d'abord envoyés par POST /api/media, puis rattachés à la
publication avec « media_ids ».
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from common import (
    author,
    delete_files,
    error,
    field_text,
    get_db,
    iso,
    login_required,
    page_params,
    read_json,
    write_action,
)
from notifications import notify, unnotify_like

bp = Blueprint("pulse", __name__)

BODY_MAX = 2000
COMMENT_MAX = 1000
MAX_IMAGES = 4

POST_SELECT = """
SELECT p.id, p.kind, p.body, p.created_at, p.edited_at, p.user_id, p.circle_id,
       u.name AS author_name, u.avatar AS author_avatar, c.name AS circle_name,
       (SELECT COUNT(*) FROM likes    x WHERE x.post_id = p.id) AS likes,
       (SELECT COUNT(*) FROM comments x WHERE x.post_id = p.id) AS comments,
       (SELECT COUNT(*) FROM shares   x WHERE x.post_id = p.id) AS shares,
       EXISTS (SELECT 1 FROM likes x WHERE x.post_id = p.id AND x.user_id = :me) AS liked,
       EXISTS (SELECT 1 FROM saves x WHERE x.post_id = p.id AND x.user_id = :me) AS saved
FROM posts p
JOIN users u ON u.id = p.user_id
LEFT JOIN circles c ON c.id = p.circle_id
"""


def fetch_posts(where: str, params: dict, limit: int | None = None) -> list[dict]:
    db = get_db()
    sql = f"{POST_SELECT} WHERE {where} ORDER BY p.id DESC" + (" LIMIT :limit" if limit else "")
    rows = db.execute(sql, {**params, "me": g.user["id"], "limit": limit}).fetchall()
    media: dict[int, list] = {}
    if rows:
        ids = [r["id"] for r in rows]
        marks = ",".join("?" * len(ids))
        for m in db.execute(
            f"SELECT id, post_id, kind, mime, filename FROM media WHERE post_id IN ({marks}) ORDER BY id", ids
        ):
            media.setdefault(m["post_id"], []).append(
                {"id": m["id"], "kind": m["kind"], "mime": m["mime"], "url": f"/media/{m['filename']}"}
            )
    return [
        {
            "id": r["id"],
            "kind": r["kind"],
            "body": r["body"],
            "created_at": iso(r["created_at"]),
            "edited": r["edited_at"] is not None,
            "author": author(r["user_id"], r["author_name"], r["author_avatar"]),
            "circle": {"id": r["circle_id"], "name": r["circle_name"]} if r["circle_id"] else None,
            "media": media.get(r["id"], []),
            "likes": r["likes"],
            "comments": r["comments"],
            "shares": r["shares"],
            "liked": bool(r["liked"]),
            "saved": bool(r["saved"]),
            "mine": r["user_id"] == g.user["id"],
        }
        for r in rows
    ]


def paged_posts(where: str, params: dict):
    """Réponse paginée standard : {posts, next_before}."""
    limit, before = page_params()
    if before is not None:
        where += " AND p.id < :before"
    posts = fetch_posts(where, {**params, "before": before}, limit)
    return jsonify({"posts": posts, "next_before": posts[-1]["id"] if len(posts) == limit else None})


def post_exists(post_id: int) -> bool:
    return get_db().execute("SELECT 1 FROM posts WHERE id = ?", (post_id,)).fetchone() is not None


# ---------------------------------------------------------------- lecture
@bp.get("/api/posts")
@login_required
def list_posts():
    return paged_posts("p.kind = 'post' AND p.circle_id IS NULL", {})


@bp.get("/api/reels")
@login_required
def list_reels():
    return paged_posts("p.kind = 'reel'", {})


@bp.get("/api/posts/<int:post_id>")
@login_required
def get_post(post_id: int):
    found = fetch_posts("p.id = :id", {"id": post_id})
    if not found:
        return error("Publication introuvable.", 404)
    return jsonify({"post": found[0]})


@bp.get("/api/saved")
@login_required
def list_saved():
    return paged_posts("p.id IN (SELECT post_id FROM saves WHERE user_id = :me)", {})


# ---------------------------------------------------------------- création / modification / suppression
def parse_media_ids(raw, fields: dict) -> list[int]:
    if raw is None:
        return []
    if (
        not isinstance(raw, list)
        or len(raw) > MAX_IMAGES
        or any(not isinstance(i, int) or isinstance(i, bool) for i in raw)
        or len(set(raw)) != len(raw)
    ):
        fields["media_ids"] = f"Liste de {MAX_IMAGES} fichiers maximum, sans doublon."
        return []
    return raw


def create(kind: str, circle_id: int | None = None):
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)

    fields: dict = {}
    is_reel = kind == "reel"
    body = field_text(data, "body", "Le texte" if not is_reel else "La légende", fields, max_len=BODY_MAX, required=False)
    ids = parse_media_ids(data.get("media_ids"), fields)

    rows = []
    if ids and "media_ids" not in fields:
        marks = ",".join("?" * len(ids))
        rows = get_db().execute(
            f"SELECT id, kind FROM media WHERE id IN ({marks}) AND user_id = ? AND post_id IS NULL",
            [*ids, g.user["id"]],
        ).fetchall()
        if len(rows) != len(ids):
            fields["media_ids"] = "Fichier introuvable ou déjà utilisé."
    videos = [r for r in rows if r["kind"] == "video"]
    images = [r for r in rows if r["kind"] == "image"]

    if "media_ids" not in fields:
        if is_reel:
            if len(videos) != 1 or images:
                fields["media_ids"] = "Un Réel contient exactement une vidéo."
        else:
            if videos and (len(videos) > 1 or images):
                fields["media_ids"] = "Une publication contient une seule vidéo, ou des images (4 max)."
            elif not body and not rows:
                fields["body"] = "Écrivez un texte ou ajoutez une image ou une vidéo."

    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO posts (user_id, kind, body, circle_id) VALUES (?, ?, ?, ?)", (g.user["id"], kind, body, circle_id)
    )
    post_id = cursor.lastrowid
    if ids:
        marks = ",".join("?" * len(ids))
        updated = db.execute(
            f"UPDATE media SET post_id = ? WHERE id IN ({marks}) AND user_id = ? AND post_id IS NULL",
            [post_id, *ids, g.user["id"]],
        ).rowcount
        if updated != len(ids):  # un autre envoi a pris un fichier entre-temps
            db.rollback()
            return error("Veuillez corriger les champs signalés.", 400, {"media_ids": "Fichier introuvable ou déjà utilisé."})
    db.commit()
    return jsonify({"post": fetch_posts("p.id = :id", {"id": post_id})[0]}), 201


@bp.post("/api/posts")
@write_action
def create_post():
    return create("post")


@bp.post("/api/reels")
@write_action
def create_reel():
    return create("reel")


@bp.patch("/api/posts/<int:post_id>")
@write_action
def edit_post(post_id: int):
    """Modifier le texte (ou la légende) de sa publication. Les fichiers ne changent pas."""
    db = get_db()
    row = db.execute("SELECT user_id, kind, body FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        return error("Publication introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Vous ne pouvez modifier que vos publications.", 403)
    data = read_json()
    if data is None or "body" not in data:
        return error("Requête invalide.", 400)

    fields: dict = {}
    label = "La légende" if row["kind"] == "reel" else "Le texte"
    body = field_text(data, "body", label, fields, max_len=BODY_MAX, required=False)
    if not fields and row["kind"] == "post" and not body:
        has_media = db.execute("SELECT 1 FROM media WHERE post_id = ?", (post_id,)).fetchone()
        if not has_media:
            fields["body"] = "Cette publication n'a pas de fichier : le texte ne peut pas être vide."
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)

    if body != row["body"]:
        db.execute("UPDATE posts SET body = ?, edited_at = CURRENT_TIMESTAMP WHERE id = ?", (body, post_id))
        db.commit()
    return jsonify({"post": fetch_posts("p.id = :id", {"id": post_id})[0]})


@bp.delete("/api/posts/<int:post_id>")
@write_action
def delete_post(post_id: int):
    db = get_db()
    row = db.execute("SELECT user_id FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        return error("Publication introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Vous ne pouvez supprimer que vos publications.", 403)
    names = [m["filename"] for m in db.execute("SELECT filename FROM media WHERE post_id = ?", (post_id,))]
    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))  # supprime aussi j'aime, commentaires, médias (cascade)
    db.commit()
    delete_files(names)
    return "", 204


# ---------------------------------------------------------------- j'aime, enregistrer, partager
def set_flag(table: str, post_id: int, on: bool) -> bool:
    """Active ou retire un marqueur (j'aime, enregistré, partagé). Renvoie True si l'état a vraiment changé."""
    db = get_db()
    if on:
        changed = db.execute(
            f"INSERT OR IGNORE INTO {table} (post_id, user_id) VALUES (?, ?)", (post_id, g.user["id"])
        ).rowcount
    else:
        changed = db.execute(f"DELETE FROM {table} WHERE post_id = ? AND user_id = ?", (post_id, g.user["id"])).rowcount
    return bool(changed)


def owner_of(post_id: int) -> int:
    return get_db().execute("SELECT user_id FROM posts WHERE id = ?", (post_id,)).fetchone()["user_id"]


def count(table: str, post_id: int) -> int:
    return get_db().execute(f"SELECT COUNT(*) FROM {table} WHERE post_id = ?", (post_id,)).fetchone()[0]


@bp.put("/api/posts/<int:post_id>/like")
@write_action
def like(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    if set_flag("likes", post_id, True):
        notify(get_db(), owner_of(post_id), g.user["id"], "like", post_id)
    get_db().commit()
    return jsonify({"liked": True, "likes": count("likes", post_id)})


@bp.delete("/api/posts/<int:post_id>/like")
@write_action
def unlike(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    if set_flag("likes", post_id, False):
        unnotify_like(get_db(), owner_of(post_id), g.user["id"], post_id)
    get_db().commit()
    return jsonify({"liked": False, "likes": count("likes", post_id)})


@bp.put("/api/posts/<int:post_id>/save")
@write_action
def save(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    set_flag("saves", post_id, True)
    get_db().commit()
    return jsonify({"saved": True})


@bp.delete("/api/posts/<int:post_id>/save")
@write_action
def unsave(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    set_flag("saves", post_id, False)
    get_db().commit()
    return jsonify({"saved": False})


@bp.post("/api/posts/<int:post_id>/share")
@write_action
def share(post_id: int):
    """Compte le partage (une fois par utilisateur). Le partage vers un autre service reste côté navigateur."""
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    set_flag("shares", post_id, True)
    get_db().commit()
    return jsonify({"shared": True, "shares": count("shares", post_id)})


# ---------------------------------------------------------------- commentaires
def serialize_comment(row) -> dict:
    return {
        "id": row["id"],
        "post_id": row["post_id"],
        "body": row["body"],
        "created_at": iso(row["created_at"]),
        "edited": row["edited_at"] is not None,
        "author": author(row["user_id"], row["author_name"], row["author_avatar"]),
        "mine": row["user_id"] == g.user["id"],
    }


COMMENT_SELECT = (
    "SELECT c.id, c.post_id, c.user_id, c.body, c.created_at, c.edited_at, u.name AS author_name, u.avatar AS author_avatar "
    "FROM comments c JOIN users u ON u.id = c.user_id"
)


@bp.get("/api/posts/<int:post_id>/comments")
@login_required
def list_comments(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 100)
    except ValueError:
        limit = 50
    try:
        after = int(request.args.get("after", 0))
    except ValueError:
        after = 0
    rows = get_db().execute(
        f"{COMMENT_SELECT} WHERE c.post_id = ? AND c.id > ? ORDER BY c.id LIMIT ?", (post_id, after, limit)
    ).fetchall()
    return jsonify(
        {
            "comments": [serialize_comment(r) for r in rows],
            "total": count("comments", post_id),
            "next_after": rows[-1]["id"] if len(rows) == limit else None,
        }
    )


@bp.post("/api/posts/<int:post_id>/comments")
@write_action
def add_comment(post_id: int):
    if not post_exists(post_id):
        return error("Publication introuvable.", 404)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    fields: dict = {}
    body = field_text(data, "body", "Le commentaire", fields, max_len=COMMENT_MAX)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db = get_db()
    cursor = db.execute("INSERT INTO comments (post_id, user_id, body) VALUES (?, ?, ?)", (post_id, g.user["id"], body))
    notify(db, owner_of(post_id), g.user["id"], "comment", post_id)
    db.commit()
    row = db.execute(f"{COMMENT_SELECT} WHERE c.id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"comment": serialize_comment(row), "total": count("comments", post_id)}), 201


@bp.patch("/api/comments/<int:comment_id>")
@write_action
def edit_comment(comment_id: int):
    db = get_db()
    row = db.execute("SELECT user_id, body FROM comments WHERE id = ?", (comment_id,)).fetchone()
    if row is None:
        return error("Commentaire introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Vous ne pouvez modifier que vos commentaires.", 403)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    fields: dict = {}
    body = field_text(data, "body", "Le commentaire", fields, max_len=COMMENT_MAX)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    if body != row["body"]:
        db.execute("UPDATE comments SET body = ?, edited_at = CURRENT_TIMESTAMP WHERE id = ?", (body, comment_id))
        db.commit()
    return jsonify({"comment": serialize_comment(db.execute(f"{COMMENT_SELECT} WHERE c.id = ?", (comment_id,)).fetchone())})


@bp.delete("/api/comments/<int:comment_id>")
@write_action
def delete_comment(comment_id: int):
    db = get_db()
    row = db.execute("SELECT user_id FROM comments WHERE id = ?", (comment_id,)).fetchone()
    if row is None:
        return error("Commentaire introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Vous ne pouvez supprimer que vos commentaires.", 403)
    post_id = db.execute("SELECT post_id FROM comments WHERE id = ?", (comment_id,)).fetchone()["post_id"]
    db.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
    # une notification « commentaire » de moins (la plus récente de moi sur cette publication)
    db.execute(
        "DELETE FROM notifications WHERE id = (SELECT id FROM notifications WHERE actor_id = ? AND post_id = ? "
        "AND type = 'comment' ORDER BY id DESC LIMIT 1)",
        (g.user["id"], post_id),
    )
    db.commit()
    return "", 204
