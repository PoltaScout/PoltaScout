"""Pulls top 1000 Path of Legends players + their ranked battles, writes data/data.json."""
import json, os, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

API = "https://proxy.royaleapi.dev/v1"
KEY = os.environ["CR_API_KEY"]
KEEP_DAYS = 7

def get(path):
    for i in range(4):
        try:
            req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + KEY})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and i < 3:
                time.sleep(2 * (i + 1)); continue
            raise RuntimeError(f"{path} -> HTTP {e.code}: {e.read()[:300]}")

def top_players():
    try:
        return get("/locations/global/pathoflegend/players?limit=1000")["items"]
    except Exception as e:
        print("current leaderboard failed, using last season:", e)
        seasons = get("/locations/global/seasonsV2")["items"]
        sid = seasons[-1]["code"]
        return get(f"/locations/global/pathoflegend/{sid}/rankings/players?limit=1000")["items"]

def battlelog(tag):
    try:
        return get("/players/" + urllib.parse.quote(tag) + "/battlelog")
    except Exception as e:
        print("skip", tag, e); return []

def main():
    os.makedirs("data", exist_ok=True)
    old = {}
    if os.path.exists("data/data.json"):
        old = json.load(open("data/data.json"))
    cards = old.get("cards", {})
    battles = {b["k"]: b for b in old.get("battles", [])}
    players = top_players()
    print("players:", len(players))
    with ThreadPoolExecutor(12) as ex:
        logs = list(ex.map(lambda p: battlelog(p["tag"]), players))
    plist = []
    for p, log in zip(players, logs):
        deck = None
        for b in log:
            if b.get("type") != "pathOfLegend" or len(b["team"]) != 1:
                continue
            me, op = b["team"][0], b["opponent"][0]
            dm = sorted(c["id"] for c in me["cards"]); do = sorted(c["id"] for c in op["cards"])
            if len(dm) != 8 or len(do) != 8:
                continue
            for c in me["cards"] + op["cards"]:
                cards[str(c["id"])] = [c["name"], c.get("iconUrls", {}).get("medium", ""), c.get("elixirCost")]
            deck = deck or dm
            if me["crowns"] == op["crowns"]:
                continue
            a, z = sorted([(me["tag"], dm, me["crowns"]), (op["tag"], do, op["crowns"])])
            k = b["battleTime"] + a[0] + z[0]
            battles[k] = {"k": k, "t": b["battleTime"], "a": a[1], "b": z[1], "w": 1 if a[2] > z[2] else 0}
        plist.append({"n": p["name"], "tag": p["tag"], "r": p.get("rank"), "e": p.get("eloRating"), "d": deck})
    cut = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).strftime("%Y%m%dT%H%M%S")
    bl = [b for b in battles.values() if b["t"] >= cut]
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "cards": cards, "players": plist, "battles": bl}
    json.dump(out, open("data/data.json", "w"), separators=(",", ":"))
    print("battles kept:", len(bl))
    if not bl and not plist:
        sys.exit("no data, check API key / proxy IP")

if __name__ == "__main__":
    main()
