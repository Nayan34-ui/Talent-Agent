import os, json, time, hashlib
import requests
from langchain_core.tools import tool

CACHE_DIR = "data/cache"
BASE_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


def _cache_path(params: dict) -> str:
    key = json.dumps(params, sort_keys=True)
    return os.path.join(CACHE_DIR, hashlib.sha1(key.encode()).hexdigest()[:16] + ".json")


def _normalise(j: dict) -> dict:
    # Adzuna ka raw response bahut bada hai; sirf kaam ke fields rakhte hain
    return {
        "id": str(j.get("id")),
        "title": j.get("title", ""),
        "company": (j.get("company") or {}).get("display_name", ""),
        "location": (j.get("location") or {}).get("display_name", ""),
        "created": j.get("created", ""),
        "salary_min": j.get("salary_min"),
        "salary_max": j.get("salary_max"),
        "salary_is_predicted": str(j.get("salary_is_predicted")) == "1",
        "contract_time": j.get("contract_time"),
        "description": j.get("description", ""),
        "url": j.get("redirect_url", ""),
    }


@tool
def search_jobs(what: str, where: str, max_days_old: int = 30,
                page: int = 1, country: str = "in") -> dict:
    """Search real job postings on Adzuna.

    Args:
        what: job title or keywords, e.g. 'data analyst'
        where: city or region, e.g. 'Bangalore'
        max_days_old: only postings newer than this many days
        page: result page number (50 postings per page)
        country: Adzuna country code, e.g. 'in', 'us', 'gb'
    """
    params = {
        "what": what.strip().lower(), "where": where.strip().lower(), "max_days_old": max_days_old,
        "results_per_page": 50, "sort_by": "date",
    }
    cache_file = _cache_path({**params, "page": page, "country": country})
    os.makedirs(CACHE_DIR, exist_ok=True)

    # 1. Pehle cache dekho (API calls limited hain)
    if os.path.exists(cache_file):
        with open(cache_file) as f:
            data = json.load(f)
        from_cache = True
    else:
        # 2. API call, 2 retries sirf temporary errors pe
        auth = {"app_id": os.environ["ADZUNA_APP_ID"].strip(),
                "app_key": os.environ["ADZUNA_APP_KEY"].strip()}
        url = BASE_URL.format(country=country, page=page)
        data, last_err = None, ""
        for attempt in range(3):
            try:
                r = requests.get(url, params={**auth, **params}, timeout=20)
                if r.status_code == 200:
                    data = r.json()
                    break
                last_err = f"HTTP {r.status_code}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break  # 401/400 retry se theek nahi hote
            except requests.RequestException as e:
                last_err = f"{type(e).__name__}"
            time.sleep(2 ** attempt)
        if data is None:
            return {"error": f"Adzuna request failed: {last_err}", "postings": []}
        with open(cache_file, "w") as f:  # sirf successful response cache hota hai
            json.dump(data, f)
        from_cache = False

    postings = [_normalise(j) for j in data.get("results", [])]
    return {
        "from_cache": from_cache,
        "total_available": data.get("count", 0),
        "returned": len(postings),
        "postings": postings,
    }
