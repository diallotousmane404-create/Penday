"""
PENDAY — Option : Opportunités et Projets.

Opportunités : emploi, stage, bourse, concours, formation, appel à projets.
  Recherche (q) et filtres : type, country, open (seulement celles dont la date limite n'est pas passée).
Projets : une catégorie (texte libre, courte), une description, un lieu, et
  « partners_wanted » + « partner_profile » pour la recherche de partenaires.
  Recherche (q) et filtres : category, partners (seulement ceux qui cherchent des partenaires).

Tout utilisateur connecté peut publier ; seul l'auteur peut supprimer son annonce.
"""
from __future__ import annotations

from datetime import date

from flask import Blueprint, g, jsonify, request

from common import (
    author,
    clean_date,
    clean_url,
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

bp = Blueprint("options", __name__)

OPPORTUNITY_TYPES = {
    "emploi": "Offre d'emploi",
    "stage": "Stage",
    "bourse": "Bourse",
    "concours": "Concours",
    "formation": "Formation",
    "appel_projets": "Appel à projets",
}


# ---------------------------------------------------------------- Opportunités
OPP_SELECT = """
SELECT o.*, u.name AS author_name, u.avatar AS author_avatar FROM opportunities o JOIN users u ON u.id = o.user_id
"""


def serialize_opportunity(row) -> dict:
    deadline = row["deadline"]
    return {
        "id": row["id"],
        "type": row["type"],
        "type_label": OPPORTUNITY_TYPES.get(row["type"], row["type"]),
        "title": row["title"],
        "organization": row["organization"],
        "description": row["description"],
        "location": row["location"],
        "country": row["country"],
        "deadline": deadline,
        "expired": bool(deadline and deadline < date.today().isoformat()),
        "link": row["link"],
        "created_at": iso(row["created_at"]),
        "author": author(row["user_id"], row["author_name"], row["author_avatar"]),
        "mine": row["user_id"] == g.user["id"],
    }


@bp.get("/api/opportunities/types")
@login_required
def opportunity_types():
    return jsonify({"types": [{"id": k, "label": v} for k, v in OPPORTUNITY_TYPES.items()]})


@bp.get("/api/opportunities")
@login_required
def list_opportunities():
    limit, before = page_params()
    where, params = [], {"limit": limit}

    q = request.args.get("q", "").strip()
    if q:
        where.append(
            "(o.title LIKE :q ESCAPE '\\' OR o.organization LIKE :q ESCAPE '\\' "
            "OR o.description LIKE :q ESCAPE '\\' OR o.location LIKE :q ESCAPE '\\')"
        )
        params["q"] = like_pattern(q[:100])
    type_ = request.args.get("type", "").strip()
    if type_:
        if type_ not in OPPORTUNITY_TYPES:
            return error("Type d'opportunité inconnu.", 400)
        where.append("o.type = :type")
        params["type"] = type_
    country = request.args.get("country", "").strip()
    if country:
        where.append("o.country LIKE :country ESCAPE '\\'")
        params["country"] = like_pattern(country[:100])
    if request.args.get("open") == "1":
        where.append("(o.deadline IS NULL OR o.deadline >= :today)")
        params["today"] = date.today().isoformat()
    if before is not None:
        where.append("o.id < :before")
        params["before"] = before

    sql = OPP_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY o.id DESC LIMIT :limit"
    rows = get_db().execute(sql, params).fetchall()
    return jsonify(
        {
            "opportunities": [serialize_opportunity(r) for r in rows],
            "next_before": rows[-1]["id"] if len(rows) == limit else None,
        }
    )


@bp.get("/api/opportunities/<int:opp_id>")
@login_required
def get_opportunity(opp_id: int):
    row = get_db().execute(OPP_SELECT + " WHERE o.id = ?", (opp_id,)).fetchone()
    if row is None:
        return error("Opportunité introuvable.", 404)
    return jsonify({"opportunity": serialize_opportunity(row)})


def parse_opportunity(data: dict):
    """Valide le JSON d'une opportunité → (valeurs, erreurs par champ)."""
    fields: dict = {}
    type_ = data.get("type")
    if type_ not in OPPORTUNITY_TYPES:
        fields["type"] = "Type obligatoire : " + ", ".join(OPPORTUNITY_TYPES) + "."
        type_ = ""
    values = {
        "type": type_,
        "title": field_text(data, "title", "Le titre", fields, min_len=3, max_len=150),
        "organization": field_text(data, "organization", "L'organisation", fields, min_len=2, max_len=150),
        "description": field_text(data, "description", "La description", fields, min_len=10, max_len=3000),
        "location": field_text(data, "location", "Le lieu", fields, max_len=100, required=False),
        "country": field_text(data, "country", "Le pays", fields, max_len=60, required=False),
        "deadline": clean_date(data, "deadline", "La date limite", fields),
        "link": clean_url(data, "link", "Le lien", fields),
    }
    return values, fields


@bp.post("/api/opportunities")
@write_action
def create_opportunity():
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    v, fields = parse_opportunity(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO opportunities (user_id, type, title, organization, description, location, country, deadline, link) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (g.user["id"], v["type"], v["title"], v["organization"], v["description"], v["location"], v["country"],
         v["deadline"], v["link"]),
    )
    db.commit()
    row = db.execute(OPP_SELECT + " WHERE o.id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"opportunity": serialize_opportunity(row)}), 201


@bp.put("/api/opportunities/<int:opp_id>")
@write_action
def update_opportunity(opp_id: int):
    """Remplace tous les champs de son annonce (mêmes règles qu'à la création)."""
    db = get_db()
    owner = db.execute("SELECT user_id FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
    if owner is None:
        return error("Opportunité introuvable.", 404)
    if owner["user_id"] != g.user["id"]:
        return error("Vous ne pouvez modifier que vos annonces.", 403)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    v, fields = parse_opportunity(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db.execute(
        "UPDATE opportunities SET type = ?, title = ?, organization = ?, description = ?, location = ?, country = ?, "
        "deadline = ?, link = ? WHERE id = ?",
        (v["type"], v["title"], v["organization"], v["description"], v["location"], v["country"], v["deadline"],
         v["link"], opp_id),
    )
    db.commit()
    return jsonify({"opportunity": serialize_opportunity(db.execute(OPP_SELECT + " WHERE o.id = ?", (opp_id,)).fetchone())})


@bp.delete("/api/opportunities/<int:opp_id>")
@write_action
def delete_opportunity(opp_id: int):
    return delete_owned("opportunities", opp_id, "Opportunité introuvable.", "Vous ne pouvez supprimer que vos annonces.")


# ---------------------------------------------------------------- Projets
PROJ_SELECT = """
SELECT p.*, u.name AS author_name, u.avatar AS author_avatar FROM projects p JOIN users u ON u.id = p.user_id
"""


def serialize_project(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "category": row["category"],
        "description": row["description"],
        "location": row["location"],
        "partners_wanted": bool(row["partners_wanted"]),
        "partner_profile": row["partner_profile"],
        "created_at": iso(row["created_at"]),
        "author": author(row["user_id"], row["author_name"], row["author_avatar"]),
        "mine": row["user_id"] == g.user["id"],
    }


@bp.get("/api/projects/categories")
@login_required
def project_categories():
    """Catégories réellement utilisées par les projets publiés, avec leur nombre de projets."""
    rows = get_db().execute(
        "SELECT MIN(category) AS category, COUNT(*) AS n FROM projects "
        "GROUP BY category COLLATE NOCASE ORDER BY category COLLATE NOCASE"
    ).fetchall()
    return jsonify({"categories": [{"name": r["category"], "count": r["n"]} for r in rows]})


@bp.get("/api/projects")
@login_required
def list_projects():
    limit, before = page_params()
    where, params = [], {"limit": limit}

    q = request.args.get("q", "").strip()
    if q:
        where.append(
            "(p.title LIKE :q ESCAPE '\\' OR p.description LIKE :q ESCAPE '\\' OR p.category LIKE :q ESCAPE '\\' "
            "OR p.location LIKE :q ESCAPE '\\' OR p.partner_profile LIKE :q ESCAPE '\\')"
        )
        params["q"] = like_pattern(q[:100])
    category = request.args.get("category", "").strip()
    if category:
        where.append("p.category = :category COLLATE NOCASE")
        params["category"] = category
    if request.args.get("partners") == "1":
        where.append("p.partners_wanted = 1")
    if before is not None:
        where.append("p.id < :before")
        params["before"] = before

    sql = PROJ_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY p.id DESC LIMIT :limit"
    rows = get_db().execute(sql, params).fetchall()
    return jsonify(
        {"projects": [serialize_project(r) for r in rows], "next_before": rows[-1]["id"] if len(rows) == limit else None}
    )


@bp.get("/api/projects/<int:project_id>")
@login_required
def get_project(project_id: int):
    row = get_db().execute(PROJ_SELECT + " WHERE p.id = ?", (project_id,)).fetchone()
    if row is None:
        return error("Projet introuvable.", 404)
    return jsonify({"project": serialize_project(row)})


def parse_project(data: dict):
    """Valide le JSON d'un projet → (valeurs, erreurs par champ)."""
    fields: dict = {}
    wanted = data.get("partners_wanted", False)
    if not isinstance(wanted, bool):
        fields["partners_wanted"] = "Valeur vrai/faux attendue."
        wanted = False
    values = {
        "title": field_text(data, "title", "Le titre", fields, min_len=3, max_len=150),
        "category": field_text(data, "category", "La catégorie", fields, min_len=2, max_len=50),
        "description": field_text(data, "description", "La description", fields, min_len=10, max_len=3000),
        "location": field_text(data, "location", "Le lieu", fields, max_len=100, required=False),
        "wanted": int(wanted),
        "profile": field_text(data, "partner_profile", "Le profil recherché", fields, max_len=1000, required=False),
    }
    if values["profile"] and not wanted and "partners_wanted" not in fields:
        fields["partner_profile"] = "Le profil recherché n'a de sens que si vous cherchez des partenaires."
    return values, fields


@bp.post("/api/projects")
@write_action
def create_project():
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    v, fields = parse_project(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO projects (user_id, title, category, description, location, partners_wanted, partner_profile) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (g.user["id"], v["title"], v["category"], v["description"], v["location"], v["wanted"], v["profile"]),
    )
    db.commit()
    row = db.execute(PROJ_SELECT + " WHERE p.id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"project": serialize_project(row)}), 201


@bp.put("/api/projects/<int:project_id>")
@write_action
def update_project(project_id: int):
    """Remplace tous les champs de son projet (mêmes règles qu'à la création)."""
    db = get_db()
    owner = db.execute("SELECT user_id FROM projects WHERE id = ?", (project_id,)).fetchone()
    if owner is None:
        return error("Projet introuvable.", 404)
    if owner["user_id"] != g.user["id"]:
        return error("Vous ne pouvez modifier que vos projets.", 403)
    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)
    v, fields = parse_project(data)
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)
    db.execute(
        "UPDATE projects SET title = ?, category = ?, description = ?, location = ?, partners_wanted = ?, "
        "partner_profile = ? WHERE id = ?",
        (v["title"], v["category"], v["description"], v["location"], v["wanted"], v["profile"], project_id),
    )
    db.commit()
    return jsonify({"project": serialize_project(db.execute(PROJ_SELECT + " WHERE p.id = ?", (project_id,)).fetchone())})


@bp.delete("/api/projects/<int:project_id>")
@write_action
def delete_project(project_id: int):
    return delete_owned("projects", project_id, "Projet introuvable.", "Vous ne pouvez supprimer que vos projets.")


# ---------------------------------------------------------------- commun
def delete_owned(table: str, row_id: int, missing: str, forbidden: str):
    db = get_db()
    row = db.execute(f"SELECT user_id FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        return error(missing, 404)
    if row["user_id"] != g.user["id"]:
        return error(forbidden, 403)
    db.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
    db.commit()
    return "", 204
