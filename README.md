# PENDAY — « L'Afrique en mouvement. »

Réseau social : accueil (publications), Réel (vidéos), Discussions, Opportunités, Projets, Cercle, profil et notifications.

- Front-end : HTML5, CSS3, JavaScript sans framework (`css/`, `js/`, `pages/`).
- Serveur : Python, Flask et SQLite (`server/`). Les routes sont décrites dans `server/API.md`.

## Lancer

```
pip install -r server/requirements.txt
python server/app.py
```

Puis ouvrir http://localhost:5000 (pas en `file://`). Variables d'environnement : voir l'en-tête de `server/app.py`.

## Tests

```
python server/test_api.py
```
