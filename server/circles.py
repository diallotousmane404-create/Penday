"""
PENDAY — Cercle (communautés).

Tout utilisateur connecté peut créer un cercle (nom unique, description), voir tous les cercles
et les rejoindre ou les quitter. Seuls les membres publient dans un cercle ; ces publications
apparaissent dans le cercle (et sur le profil de leur auteur), pas dans le fil général. J'aime,
commentaires et enregistrement fonctionnent comme partout (routes /api/posts/...).
Seul le créateur peut modifier ou supprimer son cercle (cela supprime ses publications).

  GET    /api/circles?q=&mine=1        liste (mine=1 : ceux que j'ai rejoints)
  POST   /api/circles                  créer {name, description} (le créateur en devient membre)
  GET    /api/circles/<id>             détail
  PUT    /api/circles/<id>             modifier (créateur) {name, description}
  DELETE /api/circles/<id>             supprimer (créateur)
  PUT / DELETE /api/circles/<id>/membership   rejoindre / quitter
  GET    /api/circles/<id>/members     membres (50 premiers, du plus ancien au plus récent)
  GET    /api/circles/<id>/posts       publications du cercle
  POST   /api/circles/<id>/posts       publier dans le cercle (membres seulement)
"""
from __future__ import annotations

import sqlite3

from flask import Blueprint, g, jsonify, request

from common import (
    author,
    delete_files,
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
from pulse import create as create_post, paged_posts

bp = Blueprint("circles", __name__)

NAME_MIN, NAME_MAX = 3, 60
DESC_MIN, DESC_MAX = 10, 500

CIRCLE_SELECT = """
SELECT c.id, c.name, c.description, c.created_at, c.user_id,
       u.name AS creator_name, u.avatar AS creator_avatar,
       (SELECT COUNT(*) FROM circle_members m WHERE m.circle_id = c.id) AS members,
       (SELECT COUNT(*) FROM posts p WHERE p.circle_id = c.id) AS posts,
       EXISTS (SELECT 1 FROM circle_members m WHERE m.circle_id = c.id AND m.user_id = :me) AS joined
FROM circles c JOIN users u ON u.id = c.user_id
"""


def serialize(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "created_at": iso(row["created_at"]),
        "creator": author(row["user_id"], row["creator_name"], row["creator_avatar"]),
        "members": row["members"],
        "posts": row["posts"],
        "joined": bool(row["joined"]),
        "mine": row["user_id"] == g.user["id"],
    }


def fetch_circle(circle_id: int):
    return get_db().execute(CIRCLE_SELECT + " WHERE c.id = :id", {"id": circle_id, "me": g.user["id"]}).fetchone()


def parse(data: dict):
    fields: dict = {}
    name = field_text(data, "name", "Le nom", fields, min_len=NAME_MIN, max_len=NAME_MAX)
    description = field_text(data, "description", "La description", fields, min_len=DESC_MIN, max_len=DESC_MAX)
    return name, description, fields


NAME_TAKEN = {"name": "Un cercle porte déjà ce nom."}


@bp.get("/api/circles")
@login_required
def list_circles():
    limit, before = page_params()
    where, params = [], {"me": g.user["id"], "limit": limit}
    q = request.args.get("q", "").strip()
    if q:
        where.append("(c.name LIKE :q ESCAPE '\\' OR c.description LIKE :q ESCAPE '\\')")
        params["q"] = like_pattern(q[:100])
    if request.args.get("mine") == "1":
        where.append("EXISTS (SELECT 1 FROM circle_members m WHERE m.circle_id = c.id AND m.user_id = :me)")
    if before is not None:
        where.append("c.id < :before")
        params["before"] = before
    sql = CIRCLE_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY c.id DESC LIMIT :limit"
    rows = get_db().execute(sql, params).fetchall()
    return jsonify({"circles": [serialize(r) for r in rows], "next_before": rows[-1]["id"] if len(rows) == limit else None})


@bp.post("/api/circles")
@write_action
def create_circle():
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    name, description, fields = parse(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db = get_db()
    try:
        cursor = db.execute(
            "INSERT INTO circles (user_id, name, description) VALUES (?, ?, ?)", (g.user["id"], name, description)
        )
    except sqlite3.IntegrityError:
        return error(NAME_TAKEN["name"], 409, NAME_TAKEN)
    db.execute("INSERT INTO circle_members (circle_id, user_id) VALUES (?, ?)", (cursor.lastrowid, g.user["id"]))
    db.commit()
    return jsonify({"circle": serialize(fetch_circle(cursor.lastrowid))}), 201


@bp.get("/api/circles/<int:circle_id>")
@login_required
def get_circle(circle_id: int):
    row = fetch_circle(circle_id)
    if row is None:
        return error("Cercle introuvable.", 404)
    return jsonify({"circle": serialize(row)})


@bp.put("/api/circles/<int:circle_id>")
@write_action
def update_circle(circle_id: int):
    row = fetch_circle(circle_id)
    if row is None:
        return error("Cercle introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Seul le créateur peut modifier le cercle.", 403)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    name, description, fields = parse(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db = get_db()
    try:
        db.execute("UPDATE circles SET name = ?, description = ? WHERE id = ?", (name, description, circle_id))
    except sqlite3.IntegrityError:
        return error(NAME_TAKEN["name"], 409, NAME_TAKEN)
    db.commit()
    return jsonify({"circle": serialize(fetch_circle(circle_id))})


@bp.delete("/api/circles/<int:circle_id>")
@write_action
def delete_circle(circle_id: int):
    row = fetch_circle(circle_id)
    if row is None:
        return error("Cercle introuvable.", 404)
    if row["user_id"] != g.user["id"]:
        return error("Seul le créateur peut supprimer le cercle.", 403)
    db = get_db()
    names = [
        m["filename"]
        for m in db.execute(
            "SELECT filename FROM media WHERE post_id IN (SELECT id FROM posts WHERE circle_id = ?)", (circle_id,)
        )
    ]
    db.execute("DELETE FROM circles WHERE id = ?", (circle_id,))  # cascade : membres, publications, commentaires, fichiers
    db.commit()
    delete_files(names)
    return "", 204


def membership(circle_id: int, join: bool):
    if fetch_circle(circle_id) is None:
        return error("Cercle introuvable.", 404)
    db = get_db()
    if join:
        db.execute("INSERT OR IGNORE INTO circle_members (circle_id, user_id) VALUES (?, ?)", (circle_id, g.user["id"]))
    else:
        db.execute("DELETE FROM circle_members WHERE circle_id = ? AND user_id = ?", (circle_id, g.user["id"]))
    db.commit()
    count = db.execute("SELECT COUNT(*) FROM circle_members WHERE circle_id = ?", (circle_id,)).fetchone()[0]
    return jsonify({"joined": join, "members": count})


@bp.put("/api/circles/<int:circle_id>/membership")
@write_action
def join_circle(circle_id: int):
    return membership(circle_id, True)


@bp.delete("/api/circles/<int:circle_id>/membership")
@write_action
def leave_circle(circle_id: int):
    return membership(circle_id, False)


@bp.get("/api/circles/<int:circle_id>/members")
@login_required
def list_members(circle_id: int):
    if fetch_circle(circle_id) is None:
        return error("Cercle introuvable.", 404)
    rows = get_db().execute(
        "SELECT u.id, u.name, u.avatar FROM circle_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.circle_id = ? ORDER BY m.joined_at, u.id LIMIT 50",
        (circle_id,),
    ).fetchall()
    return jsonify({"members": [author(r["id"], r["name"], r["avatar"]) for r in rows]})


@bp.get("/api/circles/<int:circle_id>/posts")
@login_required
def circle_posts(circle_id: int):
    if fetch_circle(circle_id) is None:
        return error("Cercle introuvable.", 404)
    return paged_posts("p.circle_id = :cid", {"cid": circle_id})


@bp.post("/api/circles/<int:circle_id>/posts")
@write_action
def publish_in_circle(circle_id: int):
    row = fetch_circle(circle_id)
    if row is None:
        return error("Cercle introuvable.", 404)
    if not row["joined"]:
        return error("Rejoignez le cercle pour y publier.", 403)
    return create_post("post", circle_id)
