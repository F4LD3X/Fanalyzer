"""vlr.gg maçlarını çeker ve analyzer'ın okuduğu Tracker.gg formatına çevirir.

Kill zamanları vlr.gg'nin "2D Replay" sekmesinden (tab=logs), K/D/A, ACS, ADR ve
KAST ise genel bakış sekmesinden gelir. Her harita ayrı bir kayıt olarak saklanır.
"""
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterator

import httpx

CACHE_DIR = Path("./cached_matches")
VOID_TAGS = {"img", "br", "input", "meta", "link", "hr", "source", "wbr", "area", "col", "embed"}


class Node:
    def __init__(self, tag: str, attrs: dict):
        self.tag = tag
        self.attrs = attrs
        self.classes = set((attrs.get("class") or "").split())
        self.children: list = []

    def walk(self) -> Iterator["Node"]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def find_all(self, *classes: str) -> list["Node"]:
        wanted = set(classes)
        return [n for n in self.walk() if wanted <= n.classes]

    def find(self, *classes: str) -> "Node | None":
        wanted = set(classes)
        return next((n for n in self.walk() if wanted <= n.classes), None)

    def text(self) -> str:
        parts = [c.text() if isinstance(c, Node) else c for c in self.children]
        return " ".join(" ".join(parts).split())


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse_html(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html)
    return builder.root


def is_vlr_url(text: str) -> bool:
    return "vlr.gg" in text.lower()


def extract_vlr_ids(url: str) -> tuple[str, str | None]:
    """Linkten (maç id, varsa seçili harita id) döndürür."""
    match = re.search(r"vlr\.gg/(\d+)(?:[/?#]|$)", url.strip(), re.IGNORECASE)
    if not match:
        raise ValueError("Geçerli bir vlr.gg maç linki değil. Örnek: https://www.vlr.gg/542272/nrg-vs-fnatic-...")
    game = re.search(r"[?&]game=(\d+)", url)
    return match.group(1), game.group(1) if game else None


def clock_to_ms(clock: str) -> int:
    minutes, seconds = clock.split(":")
    return (int(minutes) * 60 + int(seconds)) * 1000


def _text(node: Node | None) -> str:
    return node.text() if node else ""


def _number(text: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None


def _game_panes(page: Node) -> dict[str, Node]:
    return {n.attrs["data-game-id"]: n for n in page.find_all("vm-stats-game") if n.attrs.get("data-game-id")}


def _parse_overview_stats(pane: Node) -> dict[str, dict]:
    stats = {}
    for row in pane.find_all("ovw-row"):
        name = _text(row.find("ovw-player-name"))
        if not name:
            continue
        values = {}
        for cell in row.walk():
            col = cell.attrs.get("data-col")
            if col:
                values[col] = _number(_text(cell.find("mod-both")))
        stats[name] = values
    return stats


def _stat(value) -> dict:
    return {"value": value}


def build_map_data(match_meta: dict, game_id: str, overview_pane: Node, logs_pane: Node) -> dict | None:
    """Tek haritayı Tracker.gg benzeri JSON'a çevirir; round verisi yoksa None döner."""
    rounds = [r for r in logs_pane.find_all("lg-round") if r.find("lg-map")]
    if not rounds:
        return None

    overview = _parse_overview_stats(overview_pane)
    players: dict[str, dict] = {}
    kills: dict[str, int] = {}
    deaths: dict[str, int] = {}
    segments = []

    for round_node in rounds:
        r_num = int(round_node.attrs["data-round"])
        round_map = json.loads(round_node.find("lg-map").attrs["data-map"])
        agents = {a.attrs["src"].rsplit("/", 1)[-1].split(".")[0]: a.attrs["title"]
                  for a in round_node.find_all("lg-agent")
                  if a.attrs.get("title") and "(" not in a.attrs["title"]}
        round_players = {pid: {"team": str(p[0]), "agent": agents.get(p[1], p[1].capitalize()), "name": p[2]}
                         for pid, p in round_map["players"].items()}
        for pid, p in round_players.items():
            known = players.setdefault(pid, p)
            if known["agent"].lower() == p["agent"].lower():
                known["agent"] = p["agent"]

        winner = next((c[-1] for c in round_node.find("lg-band").classes if c.startswith("mod-win-")), None)
        if winner is None:
            raise RuntimeError(f"vlr.gg sayfa yapısı değişmiş olabilir: Round {r_num} kazananı okunamadı.")
        attackers = str(round_map["atk"])
        rows = {row.attrs.get("data-ev"): row for row in round_node.find_all("lg-row")}

        summary = {"plant": None, "defuse": None}
        for i, ev in enumerate(round_map["events"]):
            time_ms = clock_to_ms(ev["t"])
            row = rows.get(str(i))
            actor = round_players.get(str(ev.get("by")))
            if ev["type"] == "kill":
                victim = round_players[str(ev["vid"])]
                killer = actor or victim
                deaths[victim["name"]] = deaths.get(victim["name"], 0) + 1
                if killer["team"] != victim["team"]:
                    kills[killer["name"]] = kills.get(killer["name"], 0) + 1
                source = row.find("lg-source") if row else None
                segments.append({
                    "type": "player-round-kills",
                    "attributes": {
                        "round": r_num,
                        "platformUserIdentifier": killer["name"],
                        "opponentPlatformUserIdentifier": victim["name"],
                    },
                    "metadata": {
                        "roundTime": time_ms,
                        "weaponName": (source.attrs.get("title") if source else "") or "",
                        "opponentLocation": ev.get("pos"),
                        "playerLocations": [
                            {"platformUserIdentifier": round_players[str(loc[0])]["name"],
                             "location": {"x": loc[1], "y": loc[2]}}
                            for loc in ev.get("locs") or [] if str(loc[0]) in round_players
                        ],
                    },
                })
            elif ev["type"] in summary:
                summary[ev["type"]] = {
                    "roundTime": time_ms,
                    "site": _text(row.find("lg-site-text")) if row else "",
                    "platformUserIdentifier": actor["name"] if actor else None,
                    "location": ev.get("pos"),
                }

        segments.append({"type": "round-summary", "attributes": {"round": r_num}, "metadata": summary})
        for p in round_players.values():
            segments.append({
                "type": "player-round",
                "attributes": {"round": r_num, "platformUserIdentifier": p["name"]},
                "metadata": {
                    "teamId": p["team"],
                    "teamSide": "attacker" if p["team"] == attackers else "defender",
                    "hasWon": p["team"] == winner,
                },
            })

    for p in players.values():
        ov = overview.get(p["name"], {})
        k, d = ov.get("kills"), ov.get("deaths")
        segments.append({
            "type": "player-summary",
            "attributes": {"platformUserIdentifier": p["name"]},
            "metadata": {"teamId": p["team"], "agentName": p["agent"]},
            "stats": {
                "kills": _stat(k if k is not None else kills.get(p["name"], 0)),
                "deaths": _stat(d if d is not None else deaths.get(p["name"], 0)),
                "assists": _stat(ov.get("assists")),
                "scorePerRound": _stat(ov.get("acs")),
                "damagePerRound": _stat(ov.get("adr")),
                "kast": _stat(ov.get("kast")),
            },
        })

    map_node = overview_pane.find("map-name")
    map_text = _text(map_node)
    picked = _text(map_node.find("picked")) if map_node else ""
    if picked:
        map_text = map_text.replace(picked, "").strip()

    return {"data": {
        "metadata": {**match_meta, "source": "vlr", "gameId": game_id, "mapName": map_text or "Bilinmeyen Harita"},
        "segments": segments,
    }}


def parse_match_header(page: Node, match_id: str) -> dict:
    names = [_text(n.find("wf-title-med")) for n in page.find_all("match-header-link-name")]
    names += [""] * (2 - len(names))
    tags: list[str] = []
    for node in page.find_all("vlr-rounds-tag"):
        if node.text() not in tags:
            tags.append(node.text())
    date_node = page.find("moment-tz-convert")
    return {
        "matchId": match_id,
        "url": f"https://www.vlr.gg/{match_id}",
        "dateStarted": (date_node.attrs.get("data-utc-ts") or "") if date_node else "",
        "event": _text(page.find("match-header-event")),
        "status": _text(page.find("match-header-vs-note")).lower(),
        "teams": {str(i + 1): {"name": names[i] or f"Takım {i + 1}", "tag": tags[i] if i < len(tags) else ""}
                  for i in range(2)},
    }


def cached_vlr_maps(match_id: str) -> list[str]:
    """Maçın önbellekteki haritalarını oynanış sırasıyla döndürür."""
    keys = [f.stem for f in CACHE_DIR.glob(f"vlr-{match_id}-*.json")]
    return sorted(keys, key=lambda k: int(k.rsplit("-", 1)[1]))


def fetch_vlr_match(url: str) -> list[str]:
    """Maçın oynanan tüm haritalarını çekip kaydeder, kayıt anahtarlarını döndürür."""
    match_id, _ = extract_vlr_ids(url)
    cached = cached_vlr_maps(match_id)
    if cached:
        return cached

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        def get(params: dict) -> Node:
            response = client.get(f"https://www.vlr.gg/{match_id}/", params=params)
            if response.status_code == 404:
                raise ValueError(f"vlr.gg'de {match_id} numaralı maç bulunamadı.")
            response.raise_for_status()
            return parse_html(response.text)

        overview_page = get({"game": "all", "tab": "overview"})
        meta = parse_match_header(overview_page, match_id)
        if meta["status"] != "final":
            raise ValueError("Bu vlr.gg maçı henüz bitmemiş. Maç tamamlanınca tekrar deneyin.")

        played = {n.attrs["data-game-id"] for n in overview_page.find_all("vm-stats-gamesnav-item")
                  if n.attrs.get("data-disabled") == "0" and n.attrs.get("data-game-id") != "all"}
        panes = {gid: pane for gid, pane in _game_panes(overview_page).items() if gid != "all"}
        if played:
            panes = {gid: pane for gid, pane in panes.items() if gid in played}

        maps = {}
        missing = []
        for game_id, overview_pane in panes.items():
            logs_pane = _game_panes(get({"game": game_id, "tab": "logs"})).get(game_id)
            data = build_map_data(meta, game_id, overview_pane, logs_pane) if logs_pane else None
            if data:
                maps[game_id] = data
            else:
                missing.append(_text(overview_pane.find("map-name")) or game_id)

    if not maps:
        raise RuntimeError("Bu maç için vlr.gg'de round bazlı kill verisi (2D Replay) yok, analiz yapılamıyor.")

    CACHE_DIR.mkdir(exist_ok=True)
    for game_id, data in maps.items():
        data["data"]["metadata"]["missingMaps"] = missing
        path = CACHE_DIR / f"vlr-{match_id}-{game_id}.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return cached_vlr_maps(match_id)
