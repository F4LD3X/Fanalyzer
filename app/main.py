import json
import re
from pathlib import Path
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.scraper import fetch_match_data, extract_match_uuid
from app.vlr import cached_vlr_maps, extract_vlr_ids, fetch_vlr_match, is_vlr_url
from app.analyzer import parse_and_analyze_match

app = FastAPI(title="F4LD3X Valorant Coach Analyzer")
templates = Jinja2Templates(directory="app/templates")
CACHE_DIR = Path("./cached_matches")
CACHE_DIR.mkdir(exist_ok=True)

def load_cached(key: str) -> dict:
    cache_file = CACHE_DIR / f"{key}.json"
    if not re.fullmatch(r"[\w-]+", key) or not cache_file.exists():
        raise ValueError("Kayıtlı maç bulunamadı.")
    with open(cache_file, "r", encoding="utf-8") as f:
        return json.load(f)

def match_label(key: str, data: dict) -> dict:
    meta = data.get("data", {}).get("metadata", {})
    teams = meta.get("teams") or {}
    return {
        "uuid": key,
        "map_name": meta.get("mapName", "Bilinmeyen Harita"),
        "date": (meta.get("dateStarted") or "")[:10],
        "teams": " vs ".join(t["tag"] or t["name"] for t in teams.values())
    }

def get_saved_matches():
    matches = []
    vlr_matches = set()
    for file in sorted(CACHE_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        key = file.stem
        map_count = 1
        if key.startswith("vlr-"):
            # Serinin haritaları arşivde tek düğmede toplanır, ilk harita açılır
            match_id = key.split("-")[1]
            if match_id in vlr_matches:
                continue
            vlr_matches.add(match_id)
            maps = cached_vlr_maps(match_id)
            key, map_count = maps[0], len(maps)
        try:
            label = match_label(key, load_cached(key))
        except Exception:
            continue
        if map_count > 1:
            label["map_name"] = f"{map_count} harita"
        matches.append(label)
    return matches

def resolve_links(text: str) -> tuple[list[str], str]:
    """Yapıştırılan linkleri indirir; (tüm harita anahtarları, ilk açılacak harita) döndürür."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Lütfen en az bir Tracker.gg veya vlr.gg maç linki giriniz.")

    keys = []
    selected = None
    for line in lines:
        if is_vlr_url(line):
            match_id, game_id = extract_vlr_ids(line)
            new_keys = fetch_vlr_match(line)
            wanted = f"vlr-{match_id}-{game_id}"
            if selected is None and wanted in new_keys:
                selected = wanted
        else:
            uuid = extract_match_uuid(line)
            if not (CACHE_DIR / f"{uuid}.json").exists():
                fetch_match_data(line)
            new_keys = [uuid]
        keys.extend(k for k in new_keys if k not in keys)
    return keys, selected or keys[0]

def render(request: Request, **context):
    base = {
        "analysis": None,
        "error": None,
        "saved_matches": get_saved_matches(),
        "target_player": "F4LD3X"
    }
    return templates.TemplateResponse(request=request, name="index.html", context={**base, **context})

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return render(request)

@app.post("/analyze", response_class=HTMLResponse)
def analyze(
    request: Request,
    match_url: str = Form(""),
    target_player: str = Form("F4LD3X"),
    cached_uuid: str = Form(""),
    series: str = Form(""),
    team_id: str = Form("")
):
    try:
        if cached_uuid:
            current = cached_uuid
            keys = [k for k in series.split(",") if k]
            if not keys and current.startswith("vlr-"):
                keys = cached_vlr_maps(current.split("-")[1])
            if current not in keys:
                keys = [current]
        else:
            keys, current = resolve_links(match_url)

        result = parse_and_analyze_match(
            load_cached(current), target_player_or_team=target_player, team_id=team_id or None
        )
        return render(
            request,
            analysis=result,
            target_player=target_player,
            current_uuid=current,
            series=[match_label(k, load_cached(k)) for k in keys],
            series_keys=",".join(keys),
            team_chosen=bool(team_id)
        )
    except Exception as e:
        return render(request, error=str(e), target_player=target_player)
