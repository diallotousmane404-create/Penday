"""
PENDAY — fichiers envoyés (images et vidéos des publications et des Réels).

  POST /api/media   (multipart, champ « file ») → enregistre le fichier, renvoie son id
  GET  /media/<nom> → sert le fichier (connexion requise, lecture par morceaux/Range)

Le type est déterminé par le CONTENU du fichier (signature), jamais par son nom
ni par le type annoncé par le navigateur. SVG et HTML sont refusés (risque de scripts).
Le fichier reste « non publié » jusqu'à ce qu'une publication l'utilise
(champ media_ids) ; les fichiers jamais publiés sont effacés après 24 h.
"""
from __future__ import annotations

import re
import secrets

from flask import Blueprint, g, jsonify, request, send_from_directory

from common import UPLOAD_DIR, UPLOAD_MAX, error, get_db, hit, login_required

bp = Blueprint("media", __name__)

IMAGE_MAX = 5 * 1024 * 1024  # 5 Mo
VIDEO_MAX = 50 * 1024 * 1024  # 50 Mo
UPLOAD_REQUEST_MAX = VIDEO_MAX + 1024 * 1024  # fichier + enveloppe multipart

NAME_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|gif|webp|mp4|webm)$")
MIME_BY_EXT = {
    "jpg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "mp4": "video/mp4",
    "webm": "video/webm",
}
# Marques « ftyp » qui sont des images ou du QuickTime, pas du MP4 lisible partout.
NOT_MP4_BRANDS = {b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"avif", b"qt  "}


def sniff(head: bytes) -> tuple[str, str] | None:
    """(kind, extension) d'après les premiers octets, ou None si type non accepté."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image", "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "webp"
    if head[4:8] == b"ftyp" and head[8:12] not in NOT_MP4_BRANDS:
        return "video", "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video", "webm"
    return None


AVATAR_MAX = 2 * 1024 * 1024  # 2 Mo


def save_upload(file, allowed=("image", "video"), image_max=IMAGE_MAX, video_max=VIDEO_MAX):
    """
    Enregistre le fichier reçu s'il est accepté (type vérifié sur le contenu, taille limitée).
    Renvoie (info, None) ou (None, (message, code_http)).
    """
    head = file.stream.read(16)
    file.stream.seek(0)
    detected = sniff(head)
    if detected is None or detected[0] not in allowed:
        if allowed == ("image",):
            return None, ("Format non accepté. Images : JPEG, PNG, GIF, WebP.", 415)
        return None, ("Format non accepté. Images : JPEG, PNG, GIF, WebP. Vidéos : MP4, WebM.", 415)
    kind, ext = detected

    name = f"{secrets.token_hex(16)}.{ext}"
    path = UPLOAD_DIR / name
    file.save(path)
    size = path.stat().st_size
    limit = image_max if kind == "image" else video_max
    if size == 0 or size > limit:
        path.unlink(missing_ok=True)
        megabytes = limit // (1024 * 1024)
        return None, (f"Fichier trop volumineux ({megabytes} Mo maximum pour une {'image' if kind == 'image' else 'vidéo'}).", 413)
    return {"name": name, "kind": kind, "mime": MIME_BY_EXT[ext], "size": size}, None


@bp.post("/api/media")
@login_required
def upload():
    if hit("upload", g.user["id"], UPLOAD_MAX, 600):
        return error("Trop d'envois. Réessayez dans quelques minutes.", 429)

    file = request.files.get("file")
    if file is None:
        return error("Aucun fichier reçu (champ « file »).", 400)

    info, problem = save_upload(file)
    if problem:
        return error(*problem)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO media (user_id, filename, kind, mime, size) VALUES (?, ?, ?, ?, ?)",
        (g.user["id"], info["name"], info["kind"], info["mime"], info["size"]),
    )
    db.commit()
    return (
        jsonify({"media": {"id": cursor.lastrowid, "kind": info["kind"], "mime": info["mime"], "size": info["size"],
                           "url": f"/media/{info['name']}"}}),
        201,
    )


@bp.get("/media/<name>")
@login_required
def serve(name: str):
    if not NAME_RE.match(name):
        return error("Introuvable.", 404)
    response = send_from_directory(
        UPLOAD_DIR, name, mimetype=MIME_BY_EXT[name.rsplit(".", 1)[1]], conditional=True, max_age=86400
    )
    response.headers["Cache-Control"] = "private, max-age=86400"
    response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
