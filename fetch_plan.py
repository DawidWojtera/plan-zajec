import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# --- KONFIGURACJA ---
GITHUB_OWNER = "DawidWojtera"
GITHUB_REPO = "plan-zajec"
GITHUB_TOKEN = "TUTAJ_WKLEJ_SWOJ_TOKEN"

BASE_URL = "https://wu.apol.edu.pl/wsrest/rest/phz/harmonogram/zajecia"

# Dynamiczny zakres dat — płynnie obejmuje bieżący oraz kolejny semestr
now_utc = datetime.now(timezone.utc)
DATA_OD = (now_utc - timedelta(days=14)).strftime("%Y-%m-%dT00:00:00")
DATA_DO = (now_utc + timedelta(days=210)).strftime("%Y-%m-%dT00:00:00")


def gh_headers():
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "HA-Plan-Updater"
    }


def load_kierunki():
    api_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/kierunki.json"
    req = urllib.request.Request(api_url, headers=gh_headers())
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        raw_text = base64.b64decode(payload["content"]).decode("utf-8")
        return json.loads(raw_text).get("profile", [])


def fetch_for_groups(grupy):
    all_items = []
    start = 0
    limit = 200
    page = 1

    while True:
        params = [("idGrupa", str(g)) for g in grupy]
        params += [
            ("idNauczyciel", "0"),
            ("idJednostkaPanelJednostka", "0"),
            ("dataOd", DATA_OD),
            ("dataDo", DATA_DO),
            ("widok", "STUDENT"),
            ("authUzytkownikId", "0"),
            ("page", str(page)),
            ("start", str(start)),
            ("limit", str(limit)),
        ]
        url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://wu.apol.edu.pl/wu/extPages/prezentacja_harmonogramu_zajec/index.html"
        })

        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        batch = data.get("result", [])
        all_items.extend(batch)
        total = data.get("totalResultCount", 0)

        if len(all_items) >= total or not batch:
            break
        start += limit
        page += 1

    return all_items


def clean_data(raw_items):
    seen = set()
    cleaned = []

    for item in raw_items:
        status = (item.get("status") or "").strip().lower()
        if status == "status nieodbyte":
            continue

        grupa = (item.get("grupa") or "").strip()
        dydaktyk = (item.get("dydaktyk") or "").strip()
        sala = (item.get("nazwaSali") or "").strip()
        typ = (item.get("typPrzedmiotu") or "").strip()
        przedmiot = (item.get("przedmiot") or "").strip()

        suffix = f" - {typ}"
        if typ and przedmiot.endswith(suffix):
            przedmiot = przedmiot[:-len(suffix)].strip()

        dedup_key = (
            item.get("dataZajec"),
            item.get("godzinaOd"),
            item.get("godzinaDo"),
            przedmiot,
            dydaktyk,
            grupa
        )
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        cleaned.append({
            "idGrupa": item.get("_NW_uczestnikGrupa"),
            "grupa": grupa,
            "data": item.get("dataZajec"),
            "od": item.get("godzinaOd"),
            "do": item.get("godzinaDo"),
            "przedmiot": przedmiot,
            "typ": typ,
            "godziny": float(item.get("liczbaGodzin") or 0),
            "dydaktyk": dydaktyk,
            "sala": "KNO / Online" if sala == "brak sali" else sala,
            "temat": (item.get("temat") or "").strip(),
            "status": status if status != "brak statusu" else ""
        })

    cleaned.sort(key=lambda x: (x["data"], x["od"], x["przedmiot"]))
    return cleaned


def push_file_to_github(repo_path, plan_list, label):
    api_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{repo_path}"
    headers = gh_headers()

    sha = None
    old_zajecia = None
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            existing = json.loads(resp.read().decode("utf-8"))
            sha = existing.get("sha")
            old_raw = base64.b64decode(existing.get("content", "")).decode("utf-8")
            old_zajecia = json.loads(old_raw).get("zajecia")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise

    if old_zajecia == plan_list:
        print(f"[{label}] Brak zmian.")
        return

    output = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(plan_list),
        "zajecia": plan_list
    }
    content_str = json.dumps(output, ensure_ascii=False, indent=2)
    payload = {
        "message": f"Aktualizacja planu: {label}",
        "content": base64.b64encode(content_str.encode("utf-8")).decode("utf-8")
    }
    if sha:
        payload["sha"] = sha

    put_req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="PUT"
    )
    with urllib.request.urlopen(put_req, timeout=20) as resp:
        print(f"[{label}] Zaktualizowano {repo_path} (HTTP {resp.status})")


if __name__ == "__main__":
    profile_list = load_kierunki()
    for prof in profile_list:
        grupy = prof.get("idGrupa") or []
        if not grupy:
            continue
        prof_id = prof["id"]
        label = f"{prof.get('kierunek', prof_id)} ({prof.get('rocznik', '')})"
        raw = fetch_for_groups(grupy)
        plan = clean_data(raw)
        push_file_to_github(f"plans/{prof_id}.json", plan, label)
