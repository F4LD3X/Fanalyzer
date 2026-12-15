import json
from pathlib import Path
from datetime import datetime
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.scraper import fetch_match_data, extract_match_uuid
from app.analyzer import parse_and_analyze_match

app = FastAPI(title="F4LD3X Valorant Coach Analyzer")
templates = Jinja2Templates(directory="app/templates")
CACHE_DIR = Path("./cached_matches")
CACHE_DIR.mkdir(exist_ok=True)

def get_saved_matches():
    matches = []
    for file in sorted(CACHE_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            with open(file, "r", encoding="utf-8") as f:
                data = json.load(f)
            meta = data.get("data", {}).get("metadata", {})
            map_name = meta.get("mapName", "Bilinmeyen Harita")
            date_str = meta.get("dateStarted", "")[:10]
            matches.append({
                "uuid": file.stem,
                "map_name": map_name,
                "date": date_str
            })
        except Exception:
            continue
    return matches

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "analysis": None,
            "error": None,
            "saved_matches": get_saved_matches(),
            "target_player": "F4LD3X"
        }
    )

@app.post("/analyze", response_class=HTMLResponse)
def analyze(
    request: Request,
    match_url: str = Form(""),
    target_player: str = Form("F4LD3X"),
    cached_uuid: str = Form("")
):
    try:
        if cached_uuid:
            cache_file = CACHE_DIR / f"{cached_uuid}.json"
            with open(cache_file, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
        else:
            # Birden fazla link yapıştırıldıysa (BO3 gibi) hepsini çekip sonuncusunu ekrana basalım
            lines = [line.strip() for line in match_url.splitlines() if line.strip()]
            if not lines:
                raise ValueError("Lütfen en az bir Tracker.gg maç linki giriniz.")
            
            raw_data = None
            for line in lines:
                uuid = extract_match_uuid(line)
                cache_file = CACHE_DIR / f"{uuid}.json"
                if cache_file.exists():
                    with open(cache_file, "r", encoding="utf-8") as f:
                        raw_data = json.load(f)
                else:
                    raw_data = fetch_match_data(line)

        result = parse_and_analyze_match(raw_data, target_player_or_team=target_player)
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "analysis": result,
                "error": None,
                "saved_matches": get_saved_matches(),
                "target_player": target_player
            }
        )
    except Exception as e:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "analysis": None,
                "error": str(e),
                "saved_matches": get_saved_matches(),
                "target_player": target_player
            }
        )