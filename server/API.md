# API PENDAY

Toutes les routes (sauf `/api/register` et `/api/login`) exigent une session ouverte, sinon **401** `{"error": "Non connecté."}`.
Requêtes d'écriture : JSON (`Content-Type: application/json`, 16 Ko max), sauf l'envoi de fichier (multipart).
Erreurs : `{"error": "...", "fields": {"champ": "message"}}` (le détail par champ n'est présent que pour une validation, code **400**).
Dates : UTC, ISO 8601 (`2026-12-05T20:44:52Z`) ; les dates limites sont `AAAA-MM-JJ`.
Pagination : `?limit=` (défaut 20, max 50) et `?before=<id>` ; la réponse donne `next_before` (null = fin).

> **Affichage côté navigateur** : le serveur stocke les textes tels quels. Toujours les afficher avec `textContent`, jamais avec `innerHTML`.

## Authentification
| Route | Rôle |
|---|---|
| `POST /api/register` `{name,email,password}` | crée le compte et ouvre la session (201) |
| `POST /api/login` `{email,password}` | ouvre la session |
| `POST /api/logout` | ferme la session (204) |
| `GET /api/me` | utilisateur connecté |

## Fichiers (images, vidéos)
| Route | Rôle |
|---|---|
| `POST /api/media` (multipart, champ `file`) | 201 `{media:{id,kind,mime,size,url}}`. JPEG, PNG, GIF, WebP (5 Mo) ; MP4, WebM (50 Mo). Type vérifié sur le contenu. SVG/HTML refusés (415) |
| `GET /media/<nom>` | le fichier (connexion requise, lecture partielle Range pour les vidéos) |

Un fichier envoyé puis jamais publié est effacé après 24 h.

## PULSE (publications) — `kind: "post"`
| Route | Rôle |
|---|---|
| `GET /api/posts` | fil, du plus récent au plus ancien |
| `POST /api/posts` `{body?, media_ids?}` | publier : texte (2000 max) et/ou 4 images **ou** 1 vidéo (envoyées avant via `/api/media`) |
| `GET /api/posts/<id>` | une publication (post ou réel) |
| `DELETE /api/posts/<id>` | supprimer (auteur seulement, 403 sinon) ; supprime aussi ses fichiers |

Objet publication : `id, kind, body, created_at, author{id,name}, media[{id,kind,mime,url}], likes, comments, shares, liked, saved, mine`.

## Réel — `kind: "reel"`
| Route | Rôle |
|---|---|
| `GET /api/reels` | liste des vidéos |
| `POST /api/reels` `{body?, media_ids:[<une vidéo>]}` | ajouter une vidéo (légende facultative) |

## Interactions (publications et réels)
| Route | Rôle |
|---|---|
| `PUT` / `DELETE /api/posts/<id>/like` | aimer / ne plus aimer → `{liked, likes}` (répéter est sans effet) |
| `PUT` / `DELETE /api/posts/<id>/save` | enregistrer / retirer → `{saved}` (privé) |
| `GET /api/saved` | mes publications enregistrées |
| `POST /api/posts/<id>/share` | compte un partage (1 par utilisateur) → `{shared, shares}` |
| `GET /api/posts/<id>/comments?after=<id>&limit=` | commentaires, du plus ancien au plus récent → `{comments, total, next_after}` |
| `POST /api/posts/<id>/comments` `{body}` | commenter (1000 max) |
| `DELETE /api/comments/<id>` | supprimer son commentaire |

## Discussions
| Route | Rôle |
|---|---|
| `GET /api/users?q=` | chercher un utilisateur par nom (2 caractères min, 20 résultats, sans e-mail) |
| `GET /api/conversations` | une ligne par interlocuteur : `{user, last_message, unread}` |
| `GET /api/messages/unread` | `{unread}` (total non lus) |
| `GET /api/messages/<user_id>` | conversation, du plus ancien au plus récent ; `?before=<id>` pour remonter, `?after=<id>` pour les nouveaux. Marque les messages reçus comme lus |
| `POST /api/messages/<user_id>` `{body}` | envoyer (2000 max) |

Pas de temps réel : le navigateur interroge `?after=<dernier id>` à intervalle régulier.

## Option : Opportunités
Types : `emploi, stage, bourse, concours, formation, appel_projets` (`GET /api/opportunities/types`).

| Route | Rôle |
|---|---|
| `GET /api/opportunities?q=&type=&country=&open=1` | recherche et filtres (`open=1` : date limite non dépassée ou absente) |
| `GET /api/opportunities/<id>` | détail |
| `POST /api/opportunities` | `{type, title, organization, description, location?, country?, deadline?, link?}` |
| `PUT /api/opportunities/<id>` | modifier (mêmes champs que la création, remplacement complet) — auteur seulement |
| `DELETE /api/opportunities/<id>` | auteur seulement |

## Option : Projets
| Route | Rôle |
|---|---|
| `GET /api/projects?q=&category=&partners=1` | recherche et filtres (`partners=1` : ceux qui cherchent des partenaires) |
| `GET /api/projects/categories` | catégories utilisées `[{name,count}]` |
| `GET /api/projects/<id>` | détail |
| `POST /api/projects` | `{title, category, description, location?, partners_wanted?, partner_profile?}` |
| `PUT /api/projects/<id>` | modifier (mêmes champs que la création, remplacement complet) — auteur seulement |
| `DELETE /api/projects/<id>` | auteur seulement |

## Modifier ses contenus
| Route | Rôle |
|---|---|
| `PATCH /api/posts/<id>` `{body}` | modifier le texte d'une publication ou la légende d'un Réel (les fichiers ne changent pas). Auteur seulement. `edited_at` est renseigné si le texte a changé. Un texte vide est refusé s'il n'y a pas de fichier |
| `PATCH /api/comments/<id>` `{body}` | modifier son commentaire (`edited_at` renseigné) |

## Profil
Un « auteur » est partout `{id, name, avatar}` (`avatar` : adresse de la photo ou `null`). L'e-mail n'est jamais donné aux autres.

| Route | Rôle |
|---|---|
| `GET /api/users/<id>` | `{user: {id, name, bio, avatar, created_at, posts, reels, circles, mine}}` |
| `GET /api/users/<id>/posts?kind=post\|reel&limit=&before=` | publications ou Réels de cette personne, y compris celles faites dans un cercle (étiquette `circle`) |
| `PATCH /api/me` `{name?, bio?}` | modifier son nom (100 max) et sa présentation (160 max) |
| `POST /api/me/avatar` | photo de profil, `multipart` champ `file` : JPEG, PNG, GIF ou WebP, 2 Mo maximum ; remplace l'ancienne |
| `DELETE /api/me/avatar` | retirer sa photo |

## Notifications
Types : `like` (une seule par personne et par publication), `comment`. Jamais de notification pour ses propres actions ; retirer un like ou supprimer un commentaire retire la notification.

| Route | Rôle |
|---|---|
| `GET /api/notifications?limit=&before=` | `{notifications: [{id, type, actor, post:{id,kind,excerpt}, created_at, read}], next_before}` |
| `POST /api/notifications/read` | tout marquer comme lu → `{unread: 0}` |
| `GET /api/unread` | `{messages, notifications}` : les deux pastilles |

## Cercle (communautés)
Un cercle est ouvert : tout le monde le voit et peut le rejoindre ; seuls les membres y publient ; seul le créateur le modifie ou le supprime (ses publications sont supprimées avec lui). Les publications d'un cercle n'apparaissent **pas** dans `GET /api/posts` : seulement dans le cercle et sur le profil de leur auteur (champ `circle: {id, name}`).

| Route | Rôle |
|---|---|
| `GET /api/circles?q=&mine=1&limit=&before=` | liste ; chaque cercle : `{id, name, description, members, posts, joined, mine, creator, created_at}` |
| `POST /api/circles` `{name, description}` | nom 3–60 caractères, unique sans tenir compte de la casse (**409** sinon) ; description 10–500. Le créateur devient membre |
| `GET /api/circles/<id>` | détail |
| `PUT /api/circles/<id>` `{name, description}` | créateur seulement |
| `DELETE /api/circles/<id>` | créateur seulement |
| `PUT` / `DELETE /api/circles/<id>/membership` | rejoindre / quitter → `{joined, members}` |
| `GET /api/circles/<id>/members` | 50 premiers membres `[{id,name,avatar}]` |
| `GET /api/circles/<id>/posts?limit=&before=` | publications du cercle |
| `POST /api/circles/<id>/posts` | `{body?, media_ids?}` comme `POST /api/posts` ; **403** si l'on n'est pas membre |

## Limites et sécurité
- Requêtes JSON : 16 Ko maximum. Les fichiers passent seulement par `POST /api/media` (50 Mo) et `POST /api/me/avatar` (2 Mo).
- Écritures : 60 par minute et par utilisateur (**429** au-delà) ; envois de fichiers : 20 par 10 minutes.
- Requête venant d'un autre site (en-tête `Origin` différent) : **403**.
- La recherche ignore la casse pour les lettres sans accent (`a` = `A`), mais pas `é` = `É`.
- Les compteurs et limites sont en mémoire : ils repartent à zéro au redémarrage.
