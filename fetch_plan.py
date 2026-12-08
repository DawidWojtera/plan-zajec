import json
import urllib.request
import urllib.parse
from datetime import datetime, timezone

# Parametry z Twojego zapytania
BASE_URL = "https://wu.apol.edu.pl/wsrest/rest/phz/harmonogram/zajecia"
GRUPY = [
    25184, 25180, 25181, 25182, 25183, 25185, 23813, 23814, 23815, 23816,
    23817, 23818, 16705, 25050, 25046, 25047, 25048, 25049, 17681, 19970,
    23722, 25051, 25212, 18693, 21218, 22442, 25295, 25296, 25297, 25298,
    25299, 25300
]

DATA_OD = "2026-10-01T00:00:00"
DATA_DO = "2027-04-15T00:00:00"

def fetch_all():
    all_items = []
    start = 0
    limit = 200
    page = 1

    while True:
        params = [("idGrupa", str(g)) for g in GRUPY]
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
        # Pomijamy zajęcia oznaczone jako nieodbyte
        if status == "status nieodbyte":
            continue

        grupa = (item.get("grupa") or "").strip()
        dydaktyk = (item.get("dydaktyk") or "").strip()
        sala = (item.get("nazwaSali") or "").strip()
        typ = (item.get("typPrzedmiotu") or "").strip()
        przedmiot = (item.get("przedmiot") or "").strip()

        # Usuwamy powtórzony typ z końca nazwy przedmiotu (np. " - Wykład")
        suffix = f" - {typ}"
        if typ and przedmiot.endswith(suffix):
            przedmiot = przedmiot[:-len(suffix)].strip()

        # Klucz do usuwania duplikatów (np. podwójne ID jednostki)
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

if __name__ == "__main__":
    raw = fetch_all()
    plan = clean_data(raw)
    output = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(plan),
        "zajecia": plan
    }
    with open("plan.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Zapisano {len(plan)} zajęć do plan.json")
