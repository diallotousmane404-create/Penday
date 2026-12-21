"""
PENDAY — profil.

  GET    /api/users/<id>             profil public (nom, présentation, photo, compteurs)
  GET    /api/users/<id>/posts       ses publications (?kind=post|reel, pagination ?before=)
  PATCH  /api/me                     modifier mon nom et/ou ma présentation
  POST   /api/me/avatar              envoyer ma photo de profil (multipart, champ « file »)
  DELETE /api/me/avatar              retirer ma photo

L'e-mail n'est jamais visible par les autres utilisateurs.
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from common import (
    UPLOAD_MAX,
    avatar_url,
    delete_files,
    error,
    field_text,
    get_db,
    hit,
    iso,
    login_required,
    read_json,
    write_action,
)
from media import AVATAR_MAX, save_upload
from pulse import paged_posts

bp = Blueprint("accounts", __name__)

NAME_MIN, NAME_MAX = 2, 100
BIO_MAX = 160


def self_user(row) -> dict:
    """Le compte connecté, vu par lui-même (seul cas où l'e-mail est renvoyé)."""
    return {
        "id": row["id"], "name": row["name"], "email": row["email"],
        "bio": row["bio"], "avatar": avatar_url(row["avatar"]),
    }


def reload_me():
    return get_db().execute("SELECT id, name, email, bio, avatar FROM users WHERE id = ?", (g.user["id"],)).fetchone()


@bp.get("/api/users/<int:user_id>")
@login_required
def get_user(user_id: int):
    row = get_db().execute(
        """
        SELECT u.id, u.name, u.bio, u.avatar, u.created_at,
               (SELECT COUNT(*) FROM posts p WHERE p.user_id = u.id AND p.kind = 'post') AS posts,
               (SELECT COUNT(*) FROM posts p WHERE p.user_id = u.id AND p.kind = 'reel') AS reels,
               (SELECT COUNT(*) FROM circle_members m WHERE m.user_id = u.id) AS circles
        FROM users u WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if row is None:
        return error("Utilisateur introuvable.", 404)
    return jsonify(
        {
            "user": {
                "id": row["id"], "name": row["name"], "bio": row["bio"], "avatar": avatar_url(row["avatar"]),
                "created_at": iso(row["created_at"]), "posts": row["posts"], "reels": row["reels"],
                "circles": row["circles"], "mine": row["id"] == g.user["id"],
            }
        }
    )


@bp.get("/api/users/<int:user_id>/posts")
@login_required
def user_posts(user_id: int):
    kind = request.args.get("kind", "post")
    if kind not in ("post", "reel"):
        return error("Paramètre « kind » : post ou reel.", 400)
    if get_db().execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
        return error("Utilisateur introuvable.", 404)
    return paged_posts("p.user_id = :uid AND p.kind = :kind", {"uid": user_id, "kind": kind})


@bp.patch("/api/me")
@write_action
def update_me():
    data = read_json()
    if data is None or not ({"name", "bio"} & set(data)):
        return error("Requête invalide.", 400)
    fields: dict = {}
    name, bio = g.user["name"], g.user["bio"]
    if "name" in data:
        name = field_text(data, "name", "Le nom", fields, min_len=NAME_MIN, max_len=NAME_MAX)
    if "bio" in data:
        bio = field_text(data, "bio", "La présentation", fields, max_len=BIO_MAX, required=False)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db = get_db()
    db.execute("UPDATE users SET name = ?, bio = ? WHERE id = ?", (name, bio, g.user["id"]))
    db.commit()
    return jsonify({"user": self_user(reload_me())})


@bp.post("/api/me/avatar")
@login_required
def set_avatar():
    if hit("upload", g.user["id"], UPLOAD_MAX, 600):
        return error("Trop d'envois. Réessayez dans quelques minutes.", 429)
    file = request.files.get("file")
    if file is None:
        return error("Aucun fichier reçu (champ « file »).", 400)
    info, problem = save_upload(file, allowed=("image",), image_max=AVATAR_MAX)
    if problem:
        return error(*problem)
    db = get_db()
    old = g.user["avatar"]
    db.execute("UPDATE users SET avatar = ? WHERE id = ?", (info["name"], g.user["id"]))
    db.commit()
    if old:
        delete_files([old])
    return jsonify({"user": self_user(reload_me())})


@bp.delete("/api/me/avatar")
@write_action
def remove_avatar():
    db = get_db()
    old = g.user["avatar"]
    db.execute("UPDATE users SET avatar = NULL WHERE id = ?", (g.user["id"],))
    db.commit()
    if old:
        delete_files([old])
    return jsonify({"user": self_user(reload_me())})
