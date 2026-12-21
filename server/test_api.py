"""
Tests de l'API PENDAY (base de données et fichiers temporaires, rien n'est touché dans penday.db).

Lancement :  python server/test_api.py        (ou  cd server && python -m unittest -v)
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="penday-test-")
os.environ.update(
    PENDAY_DB=f"{_TMP}/test.db",
    PENDAY_UPLOADS=f"{_TMP}/uploads",
    PENDAY_SECRET_KEY="test-secret",
    PENDAY_SEED="0",
    PENDAY_RATE_MAX="1000",
    PENDAY_WRITE_MAX="1000",
    PENDAY_UPLOAD_MAX="1000",
)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import media  # noqa: E402
from app import app  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64


def new_user(name="Awa Diop"):
    """Client de test connecté avec un compte tout neuf."""
    client = app.test_client()
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/register", json={"name": name, "email": email, "password": "motdepasse1"})
    assert r.status_code == 201, r.get_json()
    client.user = r.get_json()["user"]
    return client


def upload(client, data=JPEG, filename="x.bin", content_type="application/octet-stream"):
    return client.post("/api/media", data={"file": (io.BytesIO(data), filename, content_type)}, content_type="multipart/form-data")


def media_id(client, data=JPEG):
    r = upload(client, data)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["media"]["id"]


class Base(unittest.TestCase):
    def setUp(self):
        self.a = new_user("Awa Diop")
        self.b = new_user("Moussa Keita")

    def post(self, client=None, **payload):
        r = (client or self.a).post("/api/posts", json=payload)
        self.assertEqual(r.status_code, 201, r.get_json())
        return r.get_json()["post"]


class TestAccess(unittest.TestCase):
    def test_every_data_route_requires_login(self):
        anon = app.test_client()
        routes = [
            ("GET", "/api/posts"), ("POST", "/api/posts"), ("GET", "/api/posts/1"), ("DELETE", "/api/posts/1"),
            ("GET", "/api/reels"), ("POST", "/api/reels"), ("GET", "/api/saved"),
            ("PUT", "/api/posts/1/like"), ("DELETE", "/api/posts/1/like"), ("PUT", "/api/posts/1/save"),
            ("DELETE", "/api/posts/1/save"), ("POST", "/api/posts/1/share"),
            ("GET", "/api/posts/1/comments"), ("POST", "/api/posts/1/comments"), ("DELETE", "/api/comments/1"),
            ("POST", "/api/media"), ("GET", "/media/" + "a" * 32 + ".jpg"),
            ("GET", "/api/users?q=aa"), ("GET", "/api/conversations"), ("GET", "/api/messages/unread"),
            ("GET", "/api/messages/1"), ("POST", "/api/messages/1"),
            ("GET", "/api/opportunities"), ("GET", "/api/opportunities/types"), ("POST", "/api/opportunities"),
            ("GET", "/api/opportunities/1"), ("DELETE", "/api/opportunities/1"),
            ("GET", "/api/projects"), ("GET", "/api/projects/categories"), ("POST", "/api/projects"),
            ("GET", "/api/projects/1"), ("DELETE", "/api/projects/1"),
            ("PATCH", "/api/posts/1"), ("PATCH", "/api/comments/1"), ("PUT", "/api/opportunities/1"), ("PUT", "/api/projects/1"),
            ("GET", "/api/users/1"), ("GET", "/api/users/1/posts"), ("PATCH", "/api/me"), ("POST", "/api/me/avatar"),
            ("DELETE", "/api/me/avatar"), ("GET", "/api/notifications"), ("POST", "/api/notifications/read"),
            ("GET", "/api/unread"), ("GET", "/api/circles"), ("POST", "/api/circles"), ("GET", "/api/circles/1"),
            ("PUT", "/api/circles/1"), ("DELETE", "/api/circles/1"), ("PUT", "/api/circles/1/membership"),
            ("DELETE", "/api/circles/1/membership"), ("GET", "/api/circles/1/members"), ("GET", "/api/circles/1/posts"),
            ("POST", "/api/circles/1/posts"),
        ]
        for method, url in routes:
            r = anon.open(url, method=method, json={} if method in ("POST", "PUT", "PATCH") else None)
            self.assertEqual(r.status_code, 401, f"{method} {url} → {r.status_code}")

    def test_server_folder_and_uploads_not_served(self):
        c = new_user()
        for url in ("/server/app.py", "/server/uploads/x.jpg", "/server/.secret_key", "/css/../server/app.py",
                    "/css/%2e%2e/server/app.py", "/uploads/x.jpg"):
            self.assertEqual(c.get(url).status_code, 404, url)

    def test_cross_site_write_refused(self):
        c = new_user()
        r = c.post("/api/posts", json={"body": "x"}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)
        r = c.post("/api/posts", json={"body": "ok"}, headers={"Origin": "http://localhost"})
        self.assertEqual(r.status_code, 201)

    def test_json_body_limit(self):
        c = new_user()
        r = c.post("/api/posts", json={"body": "x" * 20000})
        self.assertEqual(r.status_code, 413)

    def test_non_json_refused(self):
        c = new_user()
        r = c.post("/api/posts", data="body=hello", content_type="application/x-www-form-urlencoded")
        self.assertEqual(r.status_code, 400)


class TestPosts(Base):
    def test_create_and_read(self):
        p = self.post(body="  Bonjour Dakar  ")
        self.assertEqual(p["body"], "Bonjour Dakar")
        self.assertEqual(p["kind"], "post")
        self.assertEqual(p["author"], {"id": self.a.user["id"], "name": "Awa Diop", "avatar": None})
        self.assertTrue(p["mine"])
        self.assertEqual((p["likes"], p["comments"], p["shares"]), (0, 0, 0))
        self.assertTrue(p["created_at"].endswith("Z"))
        seen = self.b.get(f"/api/posts/{p['id']}").get_json()["post"]
        self.assertFalse(seen["mine"])
        self.assertNotIn("email", seen["author"])

    def test_validation(self):
        for payload in ({}, {"body": ""}, {"body": "   "}, {"body": 123}, {"body": "x" * 2001}):
            r = self.a.post("/api/posts", json=payload)
            self.assertEqual(r.status_code, 400, payload)
            self.assertIn("body", r.get_json()["fields"])
        self.assertEqual(self.a.post("/api/posts", json={"body": "x" * 2000}).status_code, 201)
        self.assertEqual(self.a.post("/api/posts", json=[1]).status_code, 400)

    def test_text_is_stored_verbatim_never_as_html(self):
        payload = "<script>alert(1)</script> & \"quotes\""
        p = self.post(body=payload)
        self.assertEqual(p["body"], payload)  # c'est au navigateur d'utiliser textContent
        r = self.a.get("/api/posts")
        self.assertEqual(r.mimetype, "application/json")

    def test_feed_newest_first_and_pagination(self):
        ids = [self.post(body=f"post {i}")["id"] for i in range(5)]
        r = self.a.get("/api/posts?limit=2").get_json()
        self.assertEqual([p["id"] for p in r["posts"]], [ids[4], ids[3]])
        self.assertEqual(r["next_before"], ids[3])
        r = self.a.get(f"/api/posts?limit=2&before={r['next_before']}").get_json()
        self.assertEqual([p["id"] for p in r["posts"]], [ids[2], ids[1]])
        r = self.a.get(f"/api/posts?limit=50&before={ids[1]}").get_json()
        self.assertIn(ids[0], [p["id"] for p in r["posts"]])
        self.assertIsNone(r["next_before"])
        self.assertEqual(self.a.get("/api/posts?limit=abc&before=zz").status_code, 200)
        self.assertLessEqual(len(self.a.get("/api/posts?limit=9999").get_json()["posts"]), 50)

    def test_feed_excludes_reels(self):
        vid = media_id(self.a, MP4)
        reel = self.a.post("/api/reels", json={"media_ids": [vid]}).get_json()["post"]
        self.assertNotIn(reel["id"], [p["id"] for p in self.a.get("/api/posts").get_json()["posts"]])
        self.assertIn(reel["id"], [p["id"] for p in self.a.get("/api/reels").get_json()["posts"]])

    def test_get_unknown_and_delete_rules(self):
        self.assertEqual(self.a.get("/api/posts/99999999").status_code, 404)
        self.assertEqual(self.a.get("/api/posts/abc").status_code, 404)
        p = self.post(body="à moi")
        self.assertEqual(self.b.delete(f"/api/posts/{p['id']}").status_code, 403)
        self.assertEqual(self.a.get(f"/api/posts/{p['id']}").status_code, 200)
        self.assertEqual(self.a.delete(f"/api/posts/{p['id']}").status_code, 204)
        self.assertEqual(self.a.get(f"/api/posts/{p['id']}").status_code, 404)
        self.assertEqual(self.a.delete(f"/api/posts/{p['id']}").status_code, 404)

    def test_delete_cascades(self):
        p = self.post(body="x")
        self.b.put(f"/api/posts/{p['id']}/like")
        self.b.put(f"/api/posts/{p['id']}/save")
        cid = self.b.post(f"/api/posts/{p['id']}/comments", json={"body": "hi"}).get_json()["comment"]["id"]
        self.a.delete(f"/api/posts/{p['id']}")
        self.assertEqual(self.b.delete(f"/api/comments/{cid}").status_code, 404)
        self.assertEqual(self.b.get("/api/saved").get_json()["posts"], [])


class TestMedia(Base):
    def test_upload_formats_by_content(self):
        for data, kind in ((JPEG, "image"), (PNG, "image"), (b"GIF89a" + b"\0" * 20, "image"),
                           (b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 20, "image"), (MP4, "video"), (WEBM, "video")):
            r = upload(self.a, data, filename="innocent.txt", content_type="text/plain")
            self.assertEqual(r.status_code, 201, data[:12])
            self.assertEqual(r.get_json()["media"]["kind"], kind)

    def test_dangerous_or_unknown_content_refused_whatever_the_name(self):
        bad = {
            "svg": b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "html": b"<html><script>alert(1)</script></html>",
            "text": b"just text",
            "exe": b"MZ\x90\x00" + b"\0" * 50,
            "heic": b"\x00\x00\x00\x18ftypheic" + b"\0" * 50,
            "empty": b"",
        }
        for label, data in bad.items():
            r = upload(self.a, data, filename="photo.jpg", content_type="image/jpeg")
            self.assertEqual(r.status_code, 415, label)

    def test_no_file_and_size_limits(self):
        self.assertEqual(self.a.post("/api/media", data={}, content_type="multipart/form-data").status_code, 400)
        big = JPEG + b"\0" * media.IMAGE_MAX
        self.assertEqual(upload(self.a, big).status_code, 413)
        self.assertEqual(upload(self.a, JPEG + b"\0" * (media.IMAGE_MAX - len(JPEG))).status_code, 201)
        self.assertEqual(os.listdir(common.UPLOAD_DIR).count("x"), 0)
        # un refus ne laisse aucun fichier derrière lui
        before = set(os.listdir(common.UPLOAD_DIR))
        upload(self.a, big)
        self.assertEqual(set(os.listdir(common.UPLOAD_DIR)), before)

    def test_serve_requires_login_range_and_headers(self):
        url = upload(self.a, MP4).get_json()["media"]["url"]
        self.assertEqual(app.test_client().get(url).status_code, 401)
        r = self.b.get(url)
        self.assertEqual((r.status_code, r.mimetype, r.data), (200, "video/mp4", MP4))
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        r = self.b.get(url, headers={"Range": "bytes=0-9"})
        self.assertEqual((r.status_code, len(r.data)), (206, 10))
        self.assertEqual(self.b.get("/media/..%2fapp.py").status_code, 404)
        self.assertEqual(self.b.get("/media/" + "0" * 32 + ".jpg").status_code, 404)
        self.assertEqual(self.b.get("/media/evil.html").status_code, 404)

    def test_attach_rules(self):
        img1, img2 = media_id(self.a), media_id(self.a, PNG)
        vid = media_id(self.a, MP4)
        p = self.post(body="", media_ids=[img1, img2])
        self.assertEqual([m["kind"] for m in p["media"]], ["image", "image"])
        self.assertTrue(all(m["url"].startswith("/media/") for m in p["media"]))
        # déjà utilisé
        r = self.a.post("/api/posts", json={"body": "x", "media_ids": [img1]})
        self.assertEqual(r.status_code, 400)
        # fichier de quelqu'un d'autre
        other = media_id(self.b)
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": [other]}).status_code, 400)
        # inexistant, doublon, mauvais types, trop nombreux
        for ids in ([999999], [vid, vid], ["a"], [True], "1", [1] * 5):
            self.assertEqual(self.a.post("/api/posts", json={"body": "x", "media_ids": ids}).status_code, 400, ids)
        five = [media_id(self.a) for _ in range(5)]
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": five}).status_code, 400)
        # vidéo + image interdit ; vidéo seule OK ; 4 images OK
        img3 = media_id(self.a)
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": [vid, img3]}).status_code, 400)
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": [vid]}).status_code, 201)
        four = [media_id(self.a) for _ in range(4)]
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": four}).status_code, 201)

    def test_failed_post_does_not_consume_media(self):
        img = media_id(self.a)
        self.assertEqual(self.a.post("/api/posts", json={"body": "x" * 3000, "media_ids": [img]}).status_code, 400)
        self.assertEqual(self.a.post("/api/posts", json={"media_ids": [img]}).status_code, 201)

    def test_delete_post_removes_files(self):
        r = upload(self.a, JPEG).get_json()["media"]
        name = r["url"].rsplit("/", 1)[1]
        pid = self.post(media_ids=[r["id"]])["id"]
        self.assertTrue((Path(common.UPLOAD_DIR) / name).exists())
        self.a.delete(f"/api/posts/{pid}")
        self.assertFalse((Path(common.UPLOAD_DIR) / name).exists())
        self.assertEqual(self.a.get(r["url"]).status_code, 404)

    def test_orphan_cleanup(self):
        r = upload(self.a, JPEG).get_json()["media"]
        name = r["url"].rsplit("/", 1)[1]
        common.cleanup_orphan_media()  # trop récent : conservé
        self.assertTrue((Path(common.UPLOAD_DIR) / name).exists())
        common.cleanup_orphan_media("+1 day")  # simule 24 h plus tard
        self.assertFalse((Path(common.UPLOAD_DIR) / name).exists())
        # un fichier publié n'est jamais effacé
        r = upload(self.a, JPEG).get_json()["media"]
        self.post(media_ids=[r["id"]])
        common.cleanup_orphan_media("+1 day")
        self.assertEqual(self.a.get(r["url"]).status_code, 200)


class TestReels(Base):
    def test_reel_rules(self):
        vid, img = media_id(self.a, MP4), media_id(self.a)
        self.assertEqual(self.a.post("/api/reels", json={"body": "légende"}).status_code, 400)
        self.assertEqual(self.a.post("/api/reels", json={"media_ids": [img]}).status_code, 400)
        self.assertEqual(self.a.post("/api/reels", json={"media_ids": [vid, img]}).status_code, 400)
        r = self.a.post("/api/reels", json={"body": "Ma légende", "media_ids": [vid]})
        self.assertEqual(r.status_code, 201)
        reel = r.get_json()["post"]
        self.assertEqual((reel["kind"], reel["body"], reel["media"][0]["kind"]), ("reel", "Ma légende", "video"))
        # j'aime et commentaires fonctionnent aussi sur un Réel
        self.assertEqual(self.b.put(f"/api/posts/{reel['id']}/like").get_json(), {"liked": True, "likes": 1})
        self.assertEqual(self.b.post(f"/api/posts/{reel['id']}/comments", json={"body": "top"}).status_code, 201)
        got = self.a.get("/api/reels").get_json()["posts"][0]
        self.assertEqual((got["likes"], got["comments"]), (1, 1))

    def test_reel_pagination(self):
        ids = [self.a.post("/api/reels", json={"media_ids": [media_id(self.a, MP4)]}).get_json()["post"]["id"] for _ in range(3)]
        r = self.a.get("/api/reels?limit=2").get_json()
        self.assertEqual([p["id"] for p in r["posts"]], [ids[2], ids[1]])
        self.assertEqual(r["next_before"], ids[1])


class TestInteractions(Base):
    def test_like_idempotent_and_per_user(self):
        p = self.post(body="x")
        url = f"/api/posts/{p['id']}/like"
        self.assertEqual(self.a.put(url).get_json(), {"liked": True, "likes": 1})
        self.assertEqual(self.a.put(url).get_json(), {"liked": True, "likes": 1})
        self.assertEqual(self.b.put(url).get_json(), {"liked": True, "likes": 2})
        self.assertEqual(self.a.delete(url).get_json(), {"liked": False, "likes": 1})
        self.assertEqual(self.a.delete(url).get_json(), {"liked": False, "likes": 1})
        self.assertFalse(self.a.get(f"/api/posts/{p['id']}").get_json()["post"]["liked"])
        self.assertTrue(self.b.get(f"/api/posts/{p['id']}").get_json()["post"]["liked"])

    def test_save_is_private_and_listed(self):
        p1, p2 = self.post(body="1"), self.post(body="2")
        self.assertEqual(self.b.put(f"/api/posts/{p1['id']}/save").get_json(), {"saved": True})
        self.assertEqual([p["id"] for p in self.b.get("/api/saved").get_json()["posts"]], [p1["id"]])
        self.assertEqual(self.a.get("/api/saved").get_json()["posts"], [])
        self.assertTrue(self.b.get(f"/api/posts/{p1['id']}").get_json()["post"]["saved"])
        self.assertFalse(self.a.get(f"/api/posts/{p1['id']}").get_json()["post"]["saved"])
        self.b.delete(f"/api/posts/{p1['id']}/save")
        self.assertEqual(self.b.get("/api/saved").get_json()["posts"], [])
        self.assertEqual(p2["saved"], False)

    def test_share_counts_once_per_user(self):
        p = self.post(body="x")
        url = f"/api/posts/{p['id']}/share"
        self.assertEqual(self.a.post(url).get_json()["shares"], 1)
        self.assertEqual(self.a.post(url).get_json()["shares"], 1)
        self.assertEqual(self.b.post(url).get_json()["shares"], 2)

    def test_unknown_post_everywhere(self):
        for method, suffix in (("PUT", "like"), ("DELETE", "like"), ("PUT", "save"), ("DELETE", "save"),
                               ("POST", "share"), ("GET", "comments")):
            r = self.a.open(f"/api/posts/987654/{suffix}", method=method)
            self.assertEqual(r.status_code, 404, f"{method} {suffix}")
        self.assertEqual(self.a.post("/api/posts/987654/comments", json={"body": "x"}).status_code, 404)

    def test_comments(self):
        p = self.post(body="x")
        url = f"/api/posts/{p['id']}/comments"
        for bad in ({}, {"body": " "}, {"body": "x" * 1001}, {"body": 5}):
            self.assertEqual(self.b.post(url, json=bad).status_code, 400, bad)
        ids = []
        for i in range(3):
            r = self.b.post(url, json={"body": f"c{i}"})
            self.assertEqual(r.status_code, 201)
            ids.append(r.get_json()["comment"]["id"])
        self.assertEqual(r.get_json()["total"], 3)
        self.assertTrue(r.get_json()["comment"]["mine"])
        listing = self.a.get(url + "?limit=2").get_json()
        self.assertEqual([c["body"] for c in listing["comments"]], ["c0", "c1"])  # ordre chronologique
        self.assertEqual((listing["total"], listing["next_after"]), (3, ids[1]))
        rest = self.a.get(f"{url}?after={listing['next_after']}").get_json()
        self.assertEqual([c["body"] for c in rest["comments"]], ["c2"])
        self.assertFalse(rest["comments"][0]["mine"])
        self.assertNotIn("email", rest["comments"][0]["author"])
        self.assertEqual(self.a.get(f"/api/posts/{p['id']}").get_json()["post"]["comments"], 3)
        # suppression : l'auteur du commentaire seulement (pas même l'auteur de la publication)
        self.assertEqual(self.a.delete(f"/api/comments/{ids[0]}").status_code, 403)
        self.assertEqual(self.b.delete(f"/api/comments/{ids[0]}").status_code, 204)
        self.assertEqual(self.b.delete(f"/api/comments/{ids[0]}").status_code, 404)
        self.assertEqual(self.a.get(url).get_json()["total"], 2)


class TestMessages(Base):
    def send(self, client, to, body):
        return client.post(f"/api/messages/{to}", json={"body": body})

    def test_send_read_and_unread(self):
        a, b = self.a.user["id"], self.b.user["id"]
        r = self.send(self.a, b, "Salut Moussa")
        self.assertEqual(r.status_code, 201)
        m = r.get_json()["message"]
        self.assertEqual((m["from_me"], m["body"], m["read"]), (True, "Salut Moussa", False))
        self.send(self.a, b, "Tu es là ?")
        self.assertEqual(self.b.get("/api/messages/unread").get_json(), {"unread": 2})
        self.assertEqual(self.a.get("/api/messages/unread").get_json(), {"unread": 0})
        convs = self.b.get("/api/conversations").get_json()["conversations"]
        self.assertEqual(len(convs), 1)
        self.assertEqual((convs[0]["user"]["id"], convs[0]["unread"], convs[0]["last_message"]["body"]), (a, 2, "Tu es là ?"))
        t = self.b.get(f"/api/messages/{a}").get_json()
        self.assertEqual([x["body"] for x in t["messages"]], ["Salut Moussa", "Tu es là ?"])  # chronologique
        self.assertTrue(all(not x["from_me"] for x in t["messages"]))
        self.assertEqual(self.b.get("/api/messages/unread").get_json(), {"unread": 0})
        self.assertEqual(self.b.get("/api/conversations").get_json()["conversations"][0]["unread"], 0)
        # l'expéditeur voit « lu »
        seen = self.a.get(f"/api/messages/{b}").get_json()["messages"]
        self.assertTrue(all(x["read"] and x["from_me"] for x in seen))

    def test_two_way_and_conversation_list_per_peer(self):
        c = new_user("Fatou Sow")
        a, b = self.a.user["id"], self.b.user["id"]
        self.send(self.a, b, "1")
        self.send(self.b, a, "2")
        self.send(c, a, "3")
        self.send(self.a, b, "4")
        convs = self.a.get("/api/conversations").get_json()["conversations"]
        self.assertEqual([(x["user"]["name"], x["last_message"]["body"]) for x in convs],
                         [("Moussa Keita", "4"), ("Fatou Sow", "3")])
        self.assertEqual({x["user"]["name"]: x["unread"] for x in convs}, {"Moussa Keita": 1, "Fatou Sow": 1})
        # la conversation A↔B ne contient jamais le message de C
        t = self.a.get(f"/api/messages/{b}").get_json()["messages"]
        self.assertEqual([x["body"] for x in t], ["1", "2", "4"])
        self.assertEqual([x["from_me"] for x in t], [True, False, True])

    def test_third_party_cannot_read(self):
        c = new_user("Fatou Sow")
        self.send(self.a, self.b.user["id"], "secret")
        # c lit « sa » conversation avec a ou b : vide, jamais le message de a↔b
        for other in (self.a, self.b):
            self.assertEqual(c.get(f"/api/messages/{other.user['id']}").get_json()["messages"], [])
        self.assertEqual(c.get("/api/conversations").get_json()["conversations"], [])

    def test_polling_after_and_paging(self):
        b = self.b.user["id"]
        ids = [self.send(self.a, b, f"m{i}").get_json()["message"]["id"] for i in range(5)]
        t = self.a.get(f"/api/messages/{b}?limit=2").get_json()
        self.assertEqual([m["body"] for m in t["messages"]], ["m3", "m4"])
        older = self.a.get(f"/api/messages/{b}?limit=2&before={t['next_before']}").get_json()
        self.assertEqual([m["body"] for m in older["messages"]], ["m1", "m2"])
        new = self.a.get(f"/api/messages/{b}?after={ids[2]}").get_json()
        self.assertEqual([m["body"] for m in new["messages"]], ["m3", "m4"])
        self.assertEqual(self.a.get(f"/api/messages/{b}?after={ids[4]}").get_json()["messages"], [])
        self.assertEqual(self.a.get(f"/api/messages/{b}?after=zz").status_code, 400)

    def test_validation(self):
        b = self.b.user["id"]
        for bad in ({}, {"body": "  "}, {"body": "x" * 2001}, {"body": []}):
            self.assertEqual(self.a.post(f"/api/messages/{b}", json=bad).status_code, 400, bad)
        self.assertEqual(self.send(self.a, self.a.user["id"], "moi").status_code, 400)
        self.assertEqual(self.send(self.a, 99999999, "x").status_code, 404)
        self.assertEqual(self.a.get(f"/api/messages/{self.a.user['id']}").status_code, 404)
        self.assertEqual(self.a.get("/api/messages/99999999").status_code, 404)

    def test_user_search(self):
        for q in ("", "a", " m "):
            self.assertEqual(self.a.get("/api/users", query_string={"q": q}).status_code, 400, q)
        unique = uuid.uuid4().hex[:8]
        target = new_user(f"Zorro{unique}")  # nom unique : les autres tests créent beaucoup de « Moussa Keita »
        r = self.a.get("/api/users", query_string={"q": unique.upper()}).get_json()["users"]
        self.assertEqual([u["id"] for u in r], [target.user["id"]])
        self.assertEqual(len(self.a.get("/api/users?q=moussa").get_json()["users"]), 20)  # plafond de 20 résultats
        self.assertTrue(all(set(u) == {"id", "name", "avatar"} for u in r))  # jamais d'e-mail
        self.assertNotIn(self.a.user["id"], [u["id"] for u in self.a.get("/api/users?q=awa").get_json()["users"]])
        self.assertEqual(self.a.get("/api/users", query_string={"q": "%%"}).get_json()["users"], [])  # % littéral
        self.assertEqual(self.a.get("/api/users", query_string={"q": "x' OR '1'='1"}).get_json()["users"], [])
        email_part = self.b.user["email"].split("@")[0]
        self.assertEqual(self.a.get("/api/users", query_string={"q": email_part}).get_json()["users"], [])


class TestOpportunities(Base):
    BASE = {"type": "stage", "title": "Stage en agronomie", "organization": "AgriTech SN",
            "description": "Stage de six mois à Thiès."}

    def create(self, client=None, **over):
        return (client or self.a).post("/api/opportunities", json={**self.BASE, **over})

    def test_types(self):
        types = self.a.get("/api/opportunities/types").get_json()["types"]
        self.assertEqual([t["id"] for t in types], ["emploi", "stage", "bourse", "concours", "formation", "appel_projets"])

    def test_create_and_read(self):
        r = self.create(location="Thiès", country="Sénégal", deadline="2999-01-31", link="https://exemple.org/offre")
        self.assertEqual(r.status_code, 201)
        o = r.get_json()["opportunity"]
        self.assertEqual((o["type_label"], o["deadline"], o["expired"], o["mine"]), ("Stage", "2999-01-31", False, True))
        got = self.b.get(f"/api/opportunities/{o['id']}").get_json()["opportunity"]
        self.assertEqual((got["title"], got["mine"], got["author"]["name"]), ("Stage en agronomie", False, "Awa Diop"))
        self.assertEqual(self.a.get("/api/opportunities/99999999").status_code, 404)

    def test_validation(self):
        bad = [
            {"type": "inconnu"}, {"type": None}, {"title": "ab"}, {"title": ""}, {"organization": ""},
            {"description": "court"}, {"description": "x" * 3001}, {"deadline": "31/01/2030"}, {"deadline": "2030-02-30"},
            {"deadline": 20300101}, {"link": "javascript:alert(1)"}, {"link": "ftp://x.org/a"}, {"link": "https://"},
            {"link": "https://a.org/ b"}, {"link": "https://a.org/" + "x" * 500}, {"location": "x" * 101},
        ]
        for over in bad:
            r = self.create(**over)
            self.assertEqual(r.status_code, 400, over)
            self.assertEqual(set(r.get_json()["fields"]), set(over), over)
        self.assertEqual(self.a.post("/api/opportunities", json={}).get_json()["fields"].keys() >= {"type", "title", "organization", "description"}, True)

    def test_search_and_filters(self):
        tag = uuid.uuid4().hex[:8]
        a = self.create(type="bourse", title=f"Bourse {tag} master", country="Mali", deadline="2000-01-01").get_json()["opportunity"]
        b = self.create(type="emploi", title=f"Ingénieur {tag}", country="Sénégal").get_json()["opportunity"]
        c = self.create(type="bourse", title=f"Bourse {tag} doctorat", country="Sénégal", deadline="2999-12-31").get_json()["opportunity"]
        d = self.create(type="stage", title="100% bénévole", description="Un stage où 100_% est pris tel quel.").get_json()["opportunity"]

        def ids(qs):
            return [o["id"] for o in self.b.get("/api/opportunities?" + qs).get_json()["opportunities"]]

        self.assertEqual(ids(f"q={tag}"), [c["id"], b["id"], a["id"]])
        self.assertEqual(ids(f"q={tag.upper()}"), [c["id"], b["id"], a["id"]])  # insensible à la casse
        self.assertEqual(ids(f"q={tag}&type=bourse"), [c["id"], a["id"]])
        self.assertEqual(ids(f"q={tag}&country=Sénégal"), [c["id"], b["id"]])
        self.assertEqual(ids(f"q={tag}&country=Mali"), [a["id"]])
        self.assertEqual(ids(f"q={tag}&open=1"), [c["id"], b["id"]])  # a est expirée ; b sans date limite
        self.assertEqual(ids(f"q={tag}&type=bourse&country=Mali&open=1"), [])
        self.assertTrue(self.b.get(f"/api/opportunities/{a['id']}").get_json()["opportunity"]["expired"])
        self.assertEqual(ids("q=100%25"), [d["id"]])  # % pris littéralement
        self.assertEqual(ids("q=%25"), [d["id"]])
        self.assertEqual(ids("q=" + "x' OR '1'='1"), [])
        self.assertEqual(self.b.get("/api/opportunities?type=nimporte").status_code, 400)

    def test_pagination_and_delete(self):
        ids = [self.create(title=f"Offre numéro {i}").get_json()["opportunity"]["id"] for i in range(3)]
        r = self.a.get("/api/opportunities?limit=2").get_json()
        self.assertEqual([o["id"] for o in r["opportunities"]], [ids[2], ids[1]])
        self.assertEqual(r["next_before"], ids[1])
        self.assertEqual(self.b.delete(f"/api/opportunities/{ids[0]}").status_code, 403)
        self.assertEqual(self.a.delete(f"/api/opportunities/{ids[0]}").status_code, 204)
        self.assertEqual(self.a.delete(f"/api/opportunities/{ids[0]}").status_code, 404)
        self.assertEqual(self.a.get(f"/api/opportunities/{ids[0]}").status_code, 404)


class TestProjects(Base):
    BASE = {"title": "Ferme solaire de village", "category": "Énergie",
            "description": "Alimenter un village en électricité solaire."}

    def create(self, client=None, **over):
        return (client or self.a).post("/api/projects", json={**self.BASE, **over})

    def test_create_read_delete(self):
        r = self.create(location="Kayes", partners_wanted=True, partner_profile="Ingénieur électricien")
        self.assertEqual(r.status_code, 201)
        p = r.get_json()["project"]
        self.assertEqual((p["partners_wanted"], p["partner_profile"], p["mine"]), (True, "Ingénieur électricien", True))
        got = self.b.get(f"/api/projects/{p['id']}").get_json()["project"]
        self.assertEqual((got["title"], got["mine"]), ("Ferme solaire de village", False))
        self.assertEqual(self.b.delete(f"/api/projects/{p['id']}").status_code, 403)
        self.assertEqual(self.a.delete(f"/api/projects/{p['id']}").status_code, 204)
        self.assertEqual(self.a.get(f"/api/projects/{p['id']}").status_code, 404)
        self.assertEqual(self.a.get("/api/projects/99999999").status_code, 404)

    def test_defaults_and_validation(self):
        p = self.create().get_json()["project"]
        self.assertEqual((p["partners_wanted"], p["partner_profile"], p["location"]), (False, "", ""))
        bad = [{"title": "ab"}, {"category": "x"}, {"category": "x" * 51}, {"description": "court"},
               {"partners_wanted": "oui"}, {"partners_wanted": 1}, {"partner_profile": "Un profil"}]
        for over in bad:
            r = self.create(**over)
            self.assertEqual(r.status_code, 400, over)
            self.assertEqual(set(r.get_json()["fields"]), set(over), over)

    def test_categories_search_filters(self):
        tag = uuid.uuid4().hex[:8]
        cat = f"Cat{tag}"
        p1 = self.create(title=f"Projet {tag} un", category=cat).get_json()["project"]
        p2 = self.create(title=f"Projet {tag} deux", category=cat.upper(), partners_wanted=True,
                         partner_profile="Développeur mobile").get_json()["project"]
        p3 = self.create(title=f"Projet {tag} trois", category="Autre").get_json()["project"]

        def ids(qs):
            return [p["id"] for p in self.b.get("/api/projects?" + qs).get_json()["projects"]]

        cats = {c["name"].lower(): c["count"] for c in self.b.get("/api/projects/categories").get_json()["categories"]}
        self.assertEqual(cats[cat.lower()], 2)  # casse ignorée : une seule catégorie
        self.assertEqual(ids(f"q={tag}"), [p3["id"], p2["id"], p1["id"]])
        self.assertEqual(ids(f"q={tag}&category={cat.lower()}"), [p2["id"], p1["id"]])
        self.assertEqual(ids(f"q={tag}&partners=1"), [p2["id"]])
        self.assertEqual(ids("q=mobile&partners=1").count(p2["id"]), 1)  # recherche aussi dans le profil recherché
        self.assertEqual(ids(f"q={tag}&category=Inexistante"), [])
        self.assertEqual(ids("q=" + "x' OR '1'='1"), [])
        self.assertEqual(ids("q=%25"), [])


class TestLimits(Base):
    def test_write_rate_limit_per_user(self):
        old = common.WRITE_MAX
        try:
            common.WRITE_MAX = 3
            c = new_user()
            codes = [c.post("/api/posts", json={"body": "x"}).status_code for _ in range(5)]
            self.assertEqual(codes, [201, 201, 201, 429, 429])
            self.assertEqual(c.get("/api/posts").status_code, 200)  # lecture non limitée
            self.assertEqual(self.a.post("/api/posts", json={"body": "x"}).status_code, 201)  # autre utilisateur libre
        finally:
            common.WRITE_MAX = old

    def test_upload_rate_limit(self):
        old = media.UPLOAD_MAX
        try:
            media.UPLOAD_MAX = 2
            c = new_user()
            self.assertEqual([upload(c).status_code for _ in range(3)], [201, 201, 429])
        finally:
            media.UPLOAD_MAX = old

    def test_login_still_works_and_is_generic(self):
        c = app.test_client()
        email = f"{uuid.uuid4().hex[:8]}@example.com"
        c.post("/api/register", json={"name": "Test User", "email": email, "password": "motdepasse1"})
        c.post("/api/logout")
        self.assertEqual(c.get("/api/posts").status_code, 401)
        self.assertEqual(c.post("/api/login", json={"email": email, "password": "faux-mot-de-passe"}).status_code, 401)
        self.assertEqual(c.post("/api/login", json={"email": email, "password": "motdepasse1"}).status_code, 200)
        self.assertEqual(c.get("/api/posts").status_code, 200)


PNG_AVATAR = PNG + b"\x00" * 100


class TestMigration(unittest.TestCase):
    def test_old_database_is_upgraded_without_losing_data(self):
        import sqlite3
        path = Path(_TMP) / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                                password_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE posts (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, kind TEXT NOT NULL,
                                body TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE comments (id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
                                   body TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO users (name, email, password_hash) VALUES ('Ancien', 'old@ex.com', 'x');
            INSERT INTO posts (user_id, kind, body) VALUES (1, 'post', 'ancien texte');
        """)
        conn.commit()
        conn.close()
        old = common.DB_PATH
        try:
            common.DB_PATH = path
            common.init_db()
            common.init_db()  # relancer ne casse rien
            conn = sqlite3.connect(path)
            cols = lambda t: [r[1] for r in conn.execute(f"PRAGMA table_info({t})")]
            self.assertTrue({"bio", "avatar"} <= set(cols("users")))
            self.assertTrue({"circle_id", "edited_at"} <= set(cols("posts")))
            self.assertIn("edited_at", cols("comments"))
            self.assertEqual(conn.execute("SELECT body, circle_id FROM posts").fetchone(), ("ancien texte", None))
            self.assertEqual(conn.execute("SELECT bio FROM users").fetchone(), ("",))
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"circles", "circle_members", "notifications"} <= tables)
            conn.close()
        finally:
            common.DB_PATH = old


class TestEdit(Base):
    def test_edit_post(self):
        p = self.post(body="Version 1")
        self.assertFalse(p["edited"])
        r = self.a.patch(f"/api/posts/{p['id']}", json={"body": "  Version 2  "})
        self.assertEqual(r.status_code, 200)
        q = r.get_json()["post"]
        self.assertEqual((q["body"], q["edited"], q["id"]), ("Version 2", True, p["id"]))
        # inchangé : pas marqué « modifié »
        same = self.post(body="Pareil")
        r = self.a.patch(f"/api/posts/{same['id']}", json={"body": "Pareil"})
        self.assertFalse(r.get_json()["post"]["edited"])

    def test_edit_post_rules(self):
        p = self.post(body="x")
        self.assertEqual(self.b.patch(f"/api/posts/{p['id']}", json={"body": "pirate"}).status_code, 403)
        self.assertEqual(self.a.patch("/api/posts/99999999", json={"body": "x"}).status_code, 404)
        self.assertEqual(self.a.patch(f"/api/posts/{p['id']}", json={}).status_code, 400)
        for bad in ("", "  ", "x" * 2001):  # sans fichier : le texte ne peut pas être vide
            r = self.a.patch(f"/api/posts/{p['id']}", json={"body": bad})
            self.assertEqual(r.status_code, 400, bad[:5])
            self.assertIn("body", r.get_json()["fields"])
        # avec un fichier, le texte peut être vidé ; les fichiers ne changent pas
        withimg = self.post(body="avec image", media_ids=[media_id(self.a)])
        r = self.a.patch(f"/api/posts/{withimg['id']}", json={"body": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.get_json()["post"]["body"], len(r.get_json()["post"]["media"])), ("", 1))

    def test_edit_reel_caption(self):
        reel = self.a.post("/api/reels", json={"body": "a", "media_ids": [media_id(self.a, MP4)]}).get_json()["post"]
        r = self.a.patch(f"/api/posts/{reel['id']}", json={"body": ""})
        self.assertEqual((r.status_code, r.get_json()["post"]["body"]), (200, ""))

    def test_edit_comment(self):
        p = self.post(body="x")
        c = self.b.post(f"/api/posts/{p['id']}/comments", json={"body": "avant"}).get_json()["comment"]
        self.assertEqual(self.a.patch(f"/api/comments/{c['id']}", json={"body": "pirate"}).status_code, 403)
        self.assertEqual(self.b.patch(f"/api/comments/{c['id']}", json={"body": " "}).status_code, 400)
        self.assertEqual(self.b.patch("/api/comments/99999999", json={"body": "x"}).status_code, 404)
        r = self.b.patch(f"/api/comments/{c['id']}", json={"body": "après"})
        self.assertEqual((r.get_json()["comment"]["body"], r.get_json()["comment"]["edited"]), ("après", True))
        listed = self.a.get(f"/api/posts/{p['id']}/comments").get_json()["comments"][0]
        self.assertEqual((listed["body"], listed["edited"]), ("après", True))

    def test_edit_opportunity(self):
        o = self.a.post("/api/opportunities", json={"type": "stage", "title": "Titre un", "organization": "Org",
                                                      "description": "Description longue.", "country": "Mali",
                                                      "link": "https://a.org"}).get_json()["opportunity"]
        url = f"/api/opportunities/{o['id']}"
        full = {"type": "bourse", "title": "Titre deux", "organization": "Org2", "description": "Nouvelle description."}
        self.assertEqual(self.b.put(url, json=full).status_code, 403)
        self.assertEqual(self.a.put("/api/opportunities/99999999", json=full).status_code, 404)
        self.assertEqual(self.a.put(url, json={**full, "type": "zzz"}).status_code, 400)
        r = self.a.put(url, json=full)
        self.assertEqual(r.status_code, 200)
        got = r.get_json()["opportunity"]
        self.assertEqual((got["type"], got["title"], got["country"], got["link"], got["id"]), ("bourse", "Titre deux", "", "", o["id"]))

    def test_edit_project(self):
        p = self.a.post("/api/projects", json={"title": "Projet un", "category": "Santé", "description": "Une description.",
                                                 "partners_wanted": True, "partner_profile": "Médecin"}).get_json()["project"]
        url = f"/api/projects/{p['id']}"
        full = {"title": "Projet deux", "category": "Santé", "description": "Autre description."}
        self.assertEqual(self.b.put(url, json=full).status_code, 403)
        self.assertEqual(self.a.put(url, json={**full, "partner_profile": "x"}).status_code, 400)
        got = self.a.put(url, json=full).get_json()["project"]
        self.assertEqual((got["title"], got["partners_wanted"], got["partner_profile"]), ("Projet deux", False, ""))


class TestProfile(Base):
    def test_public_profile_and_counts(self):
        self.post(body="un")
        self.post(body="deux")
        self.a.post("/api/reels", json={"media_ids": [media_id(self.a, MP4)]})
        u = self.b.get(f"/api/users/{self.a.user['id']}").get_json()["user"]
        self.assertEqual((u["name"], u["posts"], u["reels"], u["mine"], u["avatar"], u["bio"]), ("Awa Diop", 2, 1, False, None, ""))
        self.assertNotIn("email", u)
        self.assertTrue(self.a.get(f"/api/users/{self.a.user['id']}").get_json()["user"]["mine"])
        self.assertEqual(self.a.get("/api/users/99999999").status_code, 404)

    def test_user_posts_by_kind(self):
        self.post(body="mon post")
        self.post(body="du b", client=self.b)
        reel = self.a.post("/api/reels", json={"media_ids": [media_id(self.a, MP4)]}).get_json()["post"]
        posts = self.b.get(f"/api/users/{self.a.user['id']}/posts").get_json()["posts"]
        self.assertEqual([p["body"] for p in posts], ["mon post"])
        reels = self.b.get(f"/api/users/{self.a.user['id']}/posts?kind=reel").get_json()["posts"]
        self.assertEqual([p["id"] for p in reels], [reel["id"]])
        self.assertEqual(self.b.get(f"/api/users/{self.a.user['id']}/posts?kind=x").status_code, 400)
        self.assertEqual(self.b.get("/api/users/99999999/posts").status_code, 404)

    def test_update_me(self):
        r = self.a.patch("/api/me", json={"name": "  Awa Sow  ", "bio": "Étudiante en maths"})
        self.assertEqual(r.status_code, 200)
        me = r.get_json()["user"]
        self.assertEqual((me["name"], me["bio"], me["email"]), ("Awa Sow", "Étudiante en maths", self.a.user["email"]))
        self.assertEqual(self.a.get("/api/me").get_json()["user"]["name"], "Awa Sow")
        self.assertEqual(self.b.get(f"/api/users/{self.a.user['id']}").get_json()["user"]["bio"], "Étudiante en maths")
        # modification partielle, effacer la présentation, validations
        self.assertEqual(self.a.patch("/api/me", json={"bio": ""}).get_json()["user"]["name"], "Awa Sow")
        for bad in ({}, {"name": "A"}, {"name": ""}, {"name": "x" * 101}, {"bio": "x" * 161}, {"bio": 5}, {"foo": 1}):
            self.assertEqual(self.a.patch("/api/me", json=bad).status_code, 400, bad)
        # e-mail et mot de passe ne se changent pas ici
        self.a.patch("/api/me", json={"bio": "ok", "email": "pirate@ex.com", "password": "nouveau123"})
        self.assertEqual(self.a.get("/api/me").get_json()["user"]["email"], self.a.user["email"])

    def test_avatar_lifecycle(self):
        r = self.a.post("/api/me/avatar", data={"file": (io.BytesIO(PNG_AVATAR), "moi.png")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200)
        url = r.get_json()["user"]["avatar"]
        self.assertTrue(url.startswith("/media/") and url.endswith(".png"))
        self.assertEqual(self.b.get(url).status_code, 200)
        # visible partout où l'auteur apparaît
        p = self.post(body="avec ma photo")
        self.assertEqual(p["author"]["avatar"], url)
        self.assertEqual(self.b.get(f"/api/users/{self.a.user['id']}").get_json()["user"]["avatar"], url)
        unique = "Zz" + uuid.uuid4().hex[:8]
        self.a.patch("/api/me", json={"name": unique})
        found = self.b.get("/api/users", query_string={"q": unique}).get_json()["users"]
        self.assertEqual([u["avatar"] for u in found], [url])
        # remplacer efface l'ancien fichier
        r = self.a.post("/api/me/avatar", data={"file": (io.BytesIO(JPEG), "moi.jpg")}, content_type="multipart/form-data")
        new_url = r.get_json()["user"]["avatar"]
        self.assertNotEqual(new_url, url)
        self.assertEqual(self.a.get(url).status_code, 404)
        self.assertEqual(self.a.get(new_url).status_code, 200)
        # retirer
        r = self.a.delete("/api/me/avatar")
        self.assertIsNone(r.get_json()["user"]["avatar"])
        self.assertEqual(self.a.get(new_url).status_code, 404)

    def test_avatar_rules(self):
        def send(data, name="x.bin"):
            return self.a.post("/api/me/avatar", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")
        self.assertEqual(send(MP4).status_code, 415)  # une vidéo n'est pas une photo
        self.assertEqual(send(b"<svg xmlns='http://www.w3.org/2000/svg'/>", "a.png").status_code, 415)
        self.assertEqual(send(PNG + b"\0" * (2 * 1024 * 1024)).status_code, 413)
        self.assertEqual(self.a.post("/api/me/avatar", data={}, content_type="multipart/form-data").status_code, 400)
        self.assertIsNone(self.a.get("/api/me").get_json()["user"]["avatar"])


class TestNotifications(Base):
    def test_like_and_comment_notify_owner_once(self):
        p = self.post(body="à moi")
        self.b.put(f"/api/posts/{p['id']}/like")
        self.b.put(f"/api/posts/{p['id']}/like")  # répéter ne notifie pas deux fois
        self.b.post(f"/api/posts/{p['id']}/comments", json={"body": "bravo"})
        self.assertEqual(self.a.get("/api/unread").get_json(), {"messages": 0, "notifications": 2})
        items = self.a.get("/api/notifications").get_json()["notifications"]
        self.assertEqual([i["type"] for i in items], ["comment", "like"])  # récentes d'abord
        self.assertEqual(items[0]["actor"]["name"], "Moussa Keita")
        self.assertEqual((items[0]["post"]["id"], items[0]["post"]["excerpt"], items[0]["read"]), (p["id"], "à moi", False))
        # B n'a rien reçu
        self.assertEqual(self.b.get("/api/notifications").get_json()["notifications"], [])

    def test_never_notify_yourself(self):
        p = self.post(body="x")
        self.a.put(f"/api/posts/{p['id']}/like")
        self.a.post(f"/api/posts/{p['id']}/comments", json={"body": "moi"})
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 0)

    def test_unlike_removes_notification_and_delete_comment_too(self):
        p = self.post(body="x")
        self.b.put(f"/api/posts/{p['id']}/like")
        cid = self.b.post(f"/api/posts/{p['id']}/comments", json={"body": "hop"}).get_json()["comment"]["id"]
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 2)
        self.b.delete(f"/api/posts/{p['id']}/like")
        self.b.delete(f"/api/comments/{cid}")
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 0)
        # aimer de nouveau recrée la notification
        self.b.put(f"/api/posts/{p['id']}/like")
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 1)

    def test_mark_read_and_paging_and_cascade(self):
        posts = [self.post(body=f"p{i}") for i in range(3)]
        for p in posts:
            self.b.put(f"/api/posts/{p['id']}/like")
        self.assertEqual(self.a.post("/api/notifications/read", json={}).get_json(), {"unread": 0})
        items = self.a.get("/api/notifications?limit=2").get_json()
        self.assertEqual(len(items["notifications"]), 2)
        self.assertTrue(all(n["read"] for n in items["notifications"]))
        rest = self.a.get(f"/api/notifications?before={items['next_before']}").get_json()["notifications"]
        self.assertEqual(len(rest), 1)
        # une nouvelle notification est non lue ; l'autre utilisateur n'est pas touché
        self.b.post(f"/api/posts/{posts[0]['id']}/comments", json={"body": "encore"})
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 1)
        self.assertEqual(self.b.post("/api/notifications/read", json={}).status_code, 200)
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 1)
        # supprimer la publication supprime ses notifications
        self.a.delete(f"/api/posts/{posts[0]['id']}")
        self.assertEqual(self.a.get("/api/unread").get_json()["notifications"], 0)
        self.assertEqual(len(self.a.get("/api/notifications").get_json()["notifications"]), 2)

    def test_unread_counts_messages_too(self):
        self.b.post(f"/api/messages/{self.a.user['id']}", json={"body": "coucou"})
        self.assertEqual(self.a.get("/api/unread").get_json(), {"messages": 1, "notifications": 0})


class TestCircles(Base):
    def circle(self, client=None, **over):
        payload = {"name": f"Cercle {uuid.uuid4().hex[:6]}", "description": "Un cercle de discussion.", **over}
        return (client or self.a).post("/api/circles", json=payload)

    def test_create_read_and_creator_is_member(self):
        r = self.circle(name="Maths ZIG")
        self.assertEqual(r.status_code, 201)
        c = r.get_json()["circle"]
        self.assertEqual((c["name"], c["members"], c["posts"], c["joined"], c["mine"]), ("Maths ZIG", 1, 0, True, True))
        seen = self.b.get(f"/api/circles/{c['id']}").get_json()["circle"]
        self.assertEqual((seen["joined"], seen["mine"], seen["creator"]["name"]), (False, False, "Awa Diop"))
        self.assertEqual(self.a.get("/api/circles/99999999").status_code, 404)

    def test_validation_and_unique_name(self):
        for bad in ({"name": "ab"}, {"name": ""}, {"name": "x" * 61}, {"description": "court"}, {"description": "x" * 501}):
            r = self.circle(**bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertEqual(set(r.get_json()["fields"]), set(bad), bad)
        name = f"Unique {uuid.uuid4().hex[:6]}"
        self.assertEqual(self.circle(name=name).status_code, 201)
        r = self.circle(client=self.b, name=name.upper())  # casse ignorée
        self.assertEqual(r.status_code, 409)
        self.assertIn("name", r.get_json()["fields"])

    def test_join_leave_and_membership_counts(self):
        c = self.circle().get_json()["circle"]
        url = f"/api/circles/{c['id']}/membership"
        self.assertEqual(self.b.put(url).get_json(), {"joined": True, "members": 2})
        self.assertEqual(self.b.put(url).get_json(), {"joined": True, "members": 2})  # idempotent
        self.assertTrue(self.b.get(f"/api/circles/{c['id']}").get_json()["circle"]["joined"])
        names = [m["name"] for m in self.a.get(f"/api/circles/{c['id']}/members").get_json()["members"]]
        self.assertEqual(names, ["Awa Diop", "Moussa Keita"])
        self.assertEqual(self.b.delete(url).get_json(), {"joined": False, "members": 1})
        self.assertEqual(self.b.put("/api/circles/99999999/membership").status_code, 404)

    def test_list_search_and_mine(self):
        tag = uuid.uuid4().hex[:8]
        c1 = self.circle(name=f"Alpha {tag}").get_json()["circle"]
        c2 = self.circle(name=f"Beta {tag}", description=f"Parle de {tag} en détail.").get_json()["circle"]
        ids = lambda cl, qs: [c["id"] for c in cl.get("/api/circles?" + qs).get_json()["circles"]]
        self.assertEqual(ids(self.b, f"q={tag}"), [c2["id"], c1["id"]])
        self.assertEqual(ids(self.b, f"q={tag}&mine=1"), [])
        self.b.put(f"/api/circles/{c1['id']}/membership")
        self.assertEqual(ids(self.b, f"q={tag}&mine=1"), [c1["id"]])
        self.assertEqual(ids(self.a, f"q={tag}&mine=1"), [c2["id"], c1["id"]])
        self.assertEqual(ids(self.b, "q=%25"), [])
        page = self.b.get(f"/api/circles?q={tag}&limit=1").get_json()
        self.assertEqual((len(page["circles"]), page["next_before"]), (1, c2["id"]))

    def test_only_members_publish_and_posts_stay_in_the_circle(self):
        c = self.circle().get_json()["circle"]
        url = f"/api/circles/{c['id']}/posts"
        self.assertEqual(self.b.post(url, json={"body": "intrus"}).status_code, 403)
        r = self.a.post(url, json={"body": "bienvenue"})
        self.assertEqual(r.status_code, 201)
        post = r.get_json()["post"]
        self.assertEqual(post["circle"], {"id": c["id"], "name": c["name"]})
        # visible dans le cercle, absent du fil général, présent sur le profil
        self.assertEqual([p["id"] for p in self.b.get(url).get_json()["posts"]], [post["id"]])
        self.assertNotIn(post["id"], [p["id"] for p in self.b.get("/api/posts").get_json()["posts"]])
        self.assertIn(post["id"], [p["id"] for p in self.b.get(f"/api/users/{self.a.user['id']}/posts").get_json()["posts"]])
        # un membre peut publier avec une image, aimer, commenter
        self.b.put(f"/api/circles/{c['id']}/membership")
        img = self.b.post(url, json={"body": "", "media_ids": [media_id(self.b)]})
        self.assertEqual(img.status_code, 201)
        self.assertEqual(self.a.put(f"/api/posts/{img.get_json()['post']['id']}/like").get_json()["likes"], 1)
        self.assertEqual(self.b.post(url, json={}).status_code, 400)
        self.assertEqual(self.b.get(f"/api/circles/{c['id']}").get_json()["circle"]["posts"], 2)
        self.assertEqual(self.a.post("/api/circles/99999999/posts", json={"body": "x"}).status_code, 404)
        self.assertEqual(self.a.get("/api/circles/99999999/posts").status_code, 404)
        # quitter le cercle empêche de republier
        self.b.delete(f"/api/circles/{c['id']}/membership")
        self.assertEqual(self.b.post(url, json={"body": "retour"}).status_code, 403)

    def test_update_and_delete_by_creator_only(self):
        c = self.circle().get_json()["circle"]
        url = f"/api/circles/{c['id']}"
        new = {"name": f"Renommé {uuid.uuid4().hex[:6]}", "description": "Nouvelle description du cercle."}
        self.assertEqual(self.b.put(url, json=new).status_code, 403)
        self.assertEqual(self.b.delete(url).status_code, 403)
        self.assertEqual(self.a.put(url, json={**new, "name": "x"}).status_code, 400)
        other = self.circle().get_json()["circle"]
        self.assertEqual(self.a.put(url, json={**new, "name": other["name"]}).status_code, 409)
        self.assertEqual(self.a.put(url, json=new).get_json()["circle"]["name"], new["name"])
        self.assertEqual(self.a.put(url, json=new).status_code, 200)  # garder son propre nom est permis
        # suppression : publications, commentaires et fichiers disparaissent
        up = self.a.post(url + "/posts", json={"body": "x", "media_ids": [media_id(self.a)]}).get_json()["post"]
        fname = up["media"][0]["url"].rsplit("/", 1)[1]
        self.assertTrue((Path(common.UPLOAD_DIR) / fname).exists())
        self.assertEqual(self.a.delete(url).status_code, 204)
        self.assertFalse((Path(common.UPLOAD_DIR) / fname).exists())
        self.assertEqual(self.a.get(url).status_code, 404)
        self.assertEqual(self.a.get(f"/api/posts/{up['id']}").status_code, 404)
        self.assertEqual(self.a.delete(url).status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
