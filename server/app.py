"""
PENDAY — serveur

  - sert les fichiers du site : index, login, register, css/, js/, assets/ (publics)
    et pages/ (réservé aux utilisateurs connectés) ;
  - authentification : /api/register, /api/login, /api/logout, /api/me ;
  - PULSE et Réel (pulse.py), fichiers envoyés (media.py), Discussions (messages.py),
    Opportunités et Projets (options.py), profil et photo (profile.py), notifications
    (notifications.py), Cercle (circles.py). Voir server/API.md.

Lancement :
  pip install -r server/requirements.txt
  python server/app.py          (puis ouvrir http://localhost:5000)

Variables d'environnement (toutes facultatives) :
  PENDAY_HOST (127.0.0.1), PENDAY_PORT (5000), PENDAY_DB (server/penday.db),
  PENDAY_UPLOADS (server/uploads), PENDAY_SECRET_KEY (sinon générée une fois
  dans server/.secret_key), PENDAY_COOKIE_SECURE=1 (à activer derrière HTTPS),
  PENDAY_SEED=0 (ne pas publier la vidéo fournie avec le site, assets/videos/reel-01.mp4),
  PENDAY_PROXY=1 (derrière le relais d'un hébergeur : vraie adresse du visiteur),
  PENDAY_RATE_MAX / PENDAY_RATE_WINDOW (essais de connexion),
  PENDAY_WRITE_MAX (actions d'écriture par minute), PENDAY_UPLOAD_MAX (envois / 10 min).
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import sqlite3
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

import common
import circles
import media
import messages
import notifications
import options
import accounts
import pulse
from common import (
    JSON_MAX,
    SERVER_DIR,
    SITE_DIR,
    current_user,
    error,
    get_db,
    init_db,
    is_rate_limited,
    read_json,
    record_attempt,
    text,
)

# Seuls ces éléments du site sont servis. Le dossier server/ (base de données,
# clé secrète, code, fichiers envoyés) n'est JAMAIS accessible par le navigateur.
PUBLIC_FILES = {"index.html", "login.html", "register.html"}
PUBLIC_DIRS = {"pages", "css", "js", "assets"}
# Dossiers réservés aux utilisateurs connectés : sans session, on renvoie vers login.html.
PROTECTED_DIRS = {"pages"}

# Mêmes règles que le formulaire (js/interactions.js), revérifiées côté serveur.
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
NAME_MIN, NAME_MAX = 2, 100
EMAIL_MAX = 254
PASSWORD_MIN, PASSWORD_MAX = 8, 128  # max : évite de faire hacher des textes énormes


def load_secret_key() -> str:
    key = os.environ.get("PENDAY_SECRET_KEY")
    if key:
        return key
    key_file = SERVER_DIR / ".secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    try:
        key_file.chmod(0o600)
    except OSError:
        pass  # Windows : droits non gérés de la même façon
    return key


app = Flask(__name__, static_folder=None)  # le service des fichiers est fait à la main, plus bas
app.config.update(
    SECRET_KEY=load_secret_key(),
    MAX_CONTENT_LENGTH=media.UPLOAD_REQUEST_MAX,  # plafond le plus haut ; abaissé à JSON_MAX hors envoi de fichier
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("PENDAY_COOKIE_SECURE") == "1",
)
if os.environ.get("PENDAY_PROXY") == "1":
    # Derrière un hébergeur (Render, etc.) : l'adresse du visiteur, le nom du site et
    # https viennent des en-têtes du relais. Sans cela, tous les visiteurs auraient
    # la même adresse pour la limite de tentatives.
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.teardown_appcontext(common.close_db)
for module in (media, pulse, messages, options, accounts, notifications, circles):
    app.register_blueprint(module.bp)

# scrypt si ce Python le propose (cas normal), sinon PBKDF2 : le serveur démarre
# ainsi même sur un Python compilé sans scrypt (certaines installations Android).
HASH_METHOD = "scrypt" if hasattr(hashlib, "scrypt") else "pbkdf2:sha256"

# Hache factice : on le vérifie même si l'e-mail n'existe pas, pour que la
# réponse prenne le même temps (on ne révèle pas quels e-mails sont inscrits).
DUMMY_HASH = generate_password_hash("penday-dummy-password", method=HASH_METHOD)


@app.before_request
def guard():
    # Écritures : refuse les requêtes venant d'un autre site (en plus du cookie SameSite=Lax).
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            return error("Origine refusée.", 403)
    # Hors envoi de fichier, une requête ne dépasse jamais 16 Ko.
    if request.endpoint != "media.upload":
        request.max_content_length = JSON_MAX


public_user = accounts.self_user  # le compte connecté, vu par lui-même


def start_session(user_id: int) -> None:
    session.clear()  # nouvelle session à chaque connexion (évite la fixation de session)
    session["user_id"] = user_id


# ---------------------------------------------------------------- authentification
@app.post("/api/register")
def register():
    if is_rate_limited("register"):
        return error("Trop de tentatives. Réessayez dans quelques minutes.", 429)
    record_attempt("register")

    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)

    name = text(data, "name").strip()
    email = text(data, "email").strip().lower()
    password = text(data, "password")

    fields = {}
    if not NAME_MIN <= len(name) <= NAME_MAX:
        fields["name"] = f"Saisissez votre nom complet ({NAME_MIN} à {NAME_MAX} caractères)."
    if len(email) > EMAIL_MAX or not EMAIL_RE.match(email):
        fields["email"] = "Saisissez une adresse e-mail valide."
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        fields["password"] = f"Le mot de passe doit contenir entre {PASSWORD_MIN} et {PASSWORD_MAX} caractères."
    if fields:
        return error("Veuillez corriger les champs signalés.", 400, fields)

    db = get_db()
    try:
        cursor = db.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, generate_password_hash(password, method=HASH_METHOD)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return error(
            "Un compte existe déjà avec cette adresse e-mail.",
            409,
            {"email": "Un compte existe déjà avec cette adresse e-mail."},
        )

    start_session(cursor.lastrowid)
    row = db.execute("SELECT id, name, email, bio, avatar FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"user": public_user(row)}), 201


@app.post("/api/login")
def login():
    if is_rate_limited("login"):
        return error("Trop de tentatives. Réessayez dans quelques minutes.", 429)

    data = read_json()
    if data is None:
        return error("Requête invalide.", 400)

    email = text(data, "email").strip().lower()
    password = text(data, "password")
    if not email or not password or len(password) > PASSWORD_MAX:
        record_attempt("login")
        return error("Adresse e-mail ou mot de passe incorrect.", 401)

    row = get_db().execute(
        "SELECT id, name, email, bio, avatar, password_hash FROM users WHERE email = ?", (email,)
    ).fetchone()

    valid = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password)
    if not row or not valid:
        record_attempt("login")
        return error("Adresse e-mail ou mot de passe incorrect.", 401)

    start_session(row["id"])
    return jsonify({"user": public_user(row)})


@app.post("/api/logout")
def logout():
    session.clear()
    return "", 204


@app.get("/api/me")
def me():
    row = current_user()
    if row is None:
        return error("Non connecté.", 401)
    return jsonify({"user": public_user(row)})


# ---------------------------------------------------------------- fichiers du site
@app.get("/")
def home():
    # Arrivée sur le site : la page de connexion (index.html), ou l'accueil si l'on est déjà connecté.
    if current_user() is not None:
        return redirect("/pages/pulse.html")
    return send_from_directory(SITE_DIR, "index.html")


def is_public(filename: str) -> bool:
    """Vrai seulement pour un fichier du site explicitement autorisé."""
    parts = filename.split("/")
    # Refuse « .. », « . », segments vides et fichiers cachés (.secret_key, .git…)
    if any(part == "" or part.startswith(".") for part in parts):
        return False
    # Deuxième garde-fou : on vérifie le chemin réel (liens symboliques compris).
    try:
        relative = (SITE_DIR / filename).resolve().relative_to(SITE_DIR.resolve())
    except (ValueError, OSError):
        return False
    if relative.as_posix() in PUBLIC_FILES:
        return True
    return len(relative.parts) > 1 and relative.parts[0] in PUBLIC_DIRS


@app.get("/<path:filename>")
def site_files(filename: str):
    if not is_public(filename):
        abort(404)
    protected = filename.split("/", 1)[0] in PROTECTED_DIRS
    if protected and current_user() is None:
        return redirect("/login.html")
    response = send_from_directory(SITE_DIR, filename)
    if protected:
        response.headers["Cache-Control"] = "no-store"  # pas de copie après déconnexion
    return response


# ---------------------------------------------------------------- réponses communes
@app.after_request
def add_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/api/"):
        return error("Introuvable.", 404)
    return "Page introuvable", 404


@app.errorhandler(405)
def method_not_allowed(_e):
    return error("Méthode non autorisée.", 405)


@app.errorhandler(413)
def too_large(_e):
    return error("Requête trop volumineuse.", 413)


@app.errorhandler(500)
def server_error(_e):
    return error("Erreur interne du serveur.", 500)


init_db()


# ---------------------------------------------------------------- vidéo fournie avec le site
SITE_EMAIL = "penday@site.invalid"  # adresse non valable : personne ne peut s'y connecter
SITE_VIDEO = SERVER_DIR.parent / "assets" / "videos" / "reel-01.mp4"


def seed_site_reel() -> None:
    """
    Publie la vidéo fournie avec le site (assets/videos/reel-01.mp4) comme un vrai Réel,
    au nom du compte « PENDAY », pour qu'elle ait j'aime, commentaires et favoris comme
    les autres. Ne fait rien si elle existe déjà ou si PENDAY_SEED=0 (tests).
    """
    if os.environ.get("PENDAY_SEED") == "0" or not SITE_VIDEO.is_file():
        return
    filename = hashlib.md5(b"penday-site-reel-01").hexdigest() + ".mp4"
    with sqlite3.connect(common.DB_PATH) as db:
        db.execute("PRAGMA foreign_keys = ON")
        if db.execute("SELECT 1 FROM media WHERE filename = ?", (filename,)).fetchone():
            return
        row = db.execute("SELECT id FROM users WHERE email = ?", (SITE_EMAIL,)).fetchone()
        if row:
            user_id = row[0]
        else:
            # mot de passe « ! » : ce n'est pas un hachage valable, la connexion est donc impossible
            user_id = db.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)", ("PENDAY", SITE_EMAIL, "!")
            ).lastrowid
        target = common.UPLOAD_DIR / filename
        if not target.exists():
            shutil.copyfile(SITE_VIDEO, target)
        post_id = db.execute("INSERT INTO posts (user_id, kind, body) VALUES (?, 'reel', ?)", (user_id, "")).lastrowid
        db.execute(
            "INSERT INTO media (user_id, post_id, filename, kind, mime, size) VALUES (?, ?, ?, 'video', 'video/mp4', ?)",
            (user_id, post_id, filename, target.stat().st_size),
        )


seed_site_reel()

if __name__ == "__main__":
    host = os.environ.get("PENDAY_HOST", "127.0.0.1")
    port = int(os.environ.get("PENDAY_PORT", "5000"))
    print(f"PENDAY → http://{'localhost' if host == '127.0.0.1' else host}:{port}")
    app.run(host=host, port=port, debug=False)
