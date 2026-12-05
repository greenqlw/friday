"""Берёт ссылки из queue.json, достаёт треки из Яндекс Музыки и добавляет их в data.json."""
import json
import re
import uuid
import urllib.request
from datetime import datetime, timezone

API = "https://api.music.yandex.net/"
HEADERS = {
    "User-Agent": "Yandex-Music-API",
    "X-Yandex-Music-Client": "YandexMusicAndroid/24023621",
    "Accept": "application/json",
}


def get(path):
    req = urllib.request.Request(API + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["result"]


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def name(t):
    return (t.get("title") or "Без названия") + (" (%s)" % t["version"] if t.get("version") else "")


def artists(t):
    return ", ".join(a.get("name", "") for a in t.get("artists", []) if a.get("name"))


def fetch_tracks(url):
    m = re.search(r"/track/(\d+)", url)
    a = re.search(r"/album/(\d+)", url)
    out = []
    if m:
        for t in get("tracks/" + m.group(1)):
            alb = (t.get("albums") or [{}])[0].get("title", "")
            out.append((t, alb))
    elif a:
        res = get("albums/%s/with-tracks" % a.group(1))
        for vol in res.get("volumes", []):
            for t in vol:
                out.append((t, res.get("title", "")))
    else:
        raise ValueError("Не похоже на ссылку на трек или альбом")
    if not out:
        raise ValueError("В ответе нет треков")
    return out


queue = load("queue.json", {"items": []})
data = load("data.json", {"updated": None, "weeks": []})
weeks = data.get("weeks") or []
changed = False

for q in queue.get("items", []):
    if q.get("error"):
        continue
    try:
        tracks = fetch_tracks(q["url"])
        week = next((w for w in weeks if w.get("date") == q["date"]), None)
        if week is None:
            week = {"date": q["date"], "items": []}
            weeks.append(week)
        have = {i.get("ym") for i in week["items"] if i.get("ym")}
        for t, alb in tracks:
            ym = str(t.get("id")).split(":")[0]
            if ym in have:
                continue
            have.add(ym)
            week["items"].append({
                "id": uuid.uuid4().hex[:10],
                "type": "track",
                "ym": ym,
                "title": name(t),
                "artist": artists(t),
                "album": alb,
                "done": False,
            })
        q["done"] = True
        changed = True
        print("OK:", q["url"], len(tracks), "треков")
    except Exception as e:  # ошибка попадёт в админку
        q["error"] = ("%s: %s" % (type(e).__name__, e))[:200]
        changed = True
        print("ОШИБКА:", q["url"], q["error"])

queue["items"] = [q for q in queue.get("items", []) if not q.get("done")]

if changed:
    weeks.sort(key=lambda w: w.get("date", ""), reverse=True)
    data["weeks"] = weeks
    data["updated"] = datetime.now(timezone.utc).isoformat()
    save("data.json", data)
    save("queue.json", queue)
