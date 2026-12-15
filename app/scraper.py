import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright # pyright: ignore[reportMissingImports]

def extract_match_uuid(url_or_id: str) -> str:
    text = url_or_id.strip()
    # Eğer tam URL yapıştırıldıysa mutlaka '/match/' yolundan sonra gelen UUID'yi al
    if "tracker.gg" in text:
        match = re.search(r"/match/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", text)
        if not match:
            raise ValueError("Profil veya sezon linki yapıştırdınız! Lütfen maçın içine tıklayıp adres çubuğundaki '/match/...' linkini kopyalayın.")
        return match.group(1)
    
    # Sadece ham UUID yapıştırıldıysa
    match = re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", text)
    if not match:
        raise ValueError("Geçerli bir maç linki veya UUID giriniz.")
    return text

def fetch_match_data(match_url: str) -> dict:
    match_uuid = extract_match_uuid(match_url)
    target_web_url = f"https://tracker.gg/valorant/match/{match_uuid}"
    captured_data = None

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir="./browser_session",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        page = context.new_page()

        def handle_response(response):
            nonlocal captured_data
            if f"api.tracker.gg/api/v2/valorant/standard/matches/{match_uuid}" in response.url and response.status == 200:
                try:
                    captured_data = response.json()
                except Exception:
                    pass

        page.on("response", handle_response)
        page.goto(target_web_url, wait_until="domcontentloaded")

        for _ in range(30):
            if captured_data:
                break
            page.wait_for_timeout(1000)

        context.close()

    if not captured_data:
        raise RuntimeError("Tracker.gg verisi yakalanamadı. Sayfa yüklenemedi veya doğrulama geçilemedi.")

    # Çekilen maçı önbelleğe (cache) alalım ki aynı maçı tekrar incelerken tarayıcı açılmasın
    cache_dir = Path("./cached_matches")
    cache_dir.mkdir(exist_ok=True)
    with open(cache_dir / f"{match_uuid}.json", "w", encoding="utf-8") as f:
        json.dump(captured_data, f, ensure_ascii=False, indent=2)

    return captured_data