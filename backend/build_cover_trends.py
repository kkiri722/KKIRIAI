"""
장르별 최신 차트곡의 앨범 커버 색감을 분석해 cover_trends.csv 로 저장합니다. (월 1회 정도 실행)

사용법:
    pip install Pillow
    python build_cover_trends.py

- 커버 이미지 자체는 저장하지 않고, 대표 색상/밝기/채도 '수치'만 CSV에 저장합니다.
- 서버(main.py)는 이 CSV만 읽으므로, 이미지 생성 요청 시 외부 호출이 발생하지 않습니다.
"""
import colorsys
import csv
import io
import json
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cover_trends.csv")

# 장르 -> iTunes 검색어 목록 (한국 스토어 + 글로벌 스토어)
GENRE_QUERIES = {
    "k-pop": [("k-pop hit", "kr"), ("kpop 2026", "kr"), ("k-pop new", "us")],
    "pop": [("pop hits", "us"), ("top pop 2026", "us"), ("pop new", "kr")],
    "hip-hop": [("hip hop hits", "us"), ("rap 2026", "us"), ("korean hip hop", "kr")],
    "r-n-b": [("r&b hits", "us"), ("rnb 2026", "us"), ("korean r&b", "kr")],
    "indie-pop": [("indie pop", "us"), ("indie pop 2026", "us"), ("korean indie", "kr")],
    "edm": [("edm hits", "us"), ("dance electronic 2026", "us"), ("house music", "us")],
    "rock": [("rock hits", "us"), ("alternative rock 2026", "us"), ("korean rock band", "kr")],
    "acoustic": [("acoustic", "us"), ("acoustic pop 2026", "us"), ("korean acoustic", "kr")],
    "singer-songwriter": [("singer songwriter", "us"), ("singer-songwriter 2026", "us"), ("korean ballad", "kr")],
}
LIMIT_PER_QUERY = 50


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "KKIRI-AR-Lab/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def analyze_image(raw: bytes):
    img = Image.open(io.BytesIO(raw)).convert("RGB").resize((100, 100))
    q = img.quantize(colors=5, method=Image.Quantize.MEDIANCUT)  # 대표 색 5개
    pal = q.getpalette()[:15]
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    top = []
    for c, idx in counts[:3]:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        top.append(("#%02x%02x%02x" % (r, g, b), round(c / total, 3)))
    while len(top) < 3:
        top.append(("", 0))
    px = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    hs = [colorsys.rgb_to_hsv(r / 255, g / 255, b / 255) for r, g, b in px]
    sat = sum(h[1] for h in hs) / len(hs)
    val = sum(h[2] for h in hs) / len(hs)
    return top, round(val, 3), round(sat, 3)


# 국가별 장르 차트(Top 100) 수집: 한국 편중을 줄이기 위해 글로벌 다수 국가 사용
COUNTRIES = ["us", "gb", "ca", "au", "de", "fr", "es", "it", "se", "nl", "br", "mx", "ar", "jp", "kr", "id", "ph", "th", "in", "tr", "za", "pl"]
# 우리 장르 -> iTunes 차트 장르 ID 목록
CHART_GENRE_IDS = {
    "k-pop": [51],
    "pop": [14],
    "hip-hop": [18],
    "r-n-b": [15],
    "indie-pop": [20],            # Alternative
    "edm": [17, 7],               # Dance, Electronic
    "rock": [21],
    "acoustic": [10, 5],          # Singer/Songwriter, Folk 계열 근접
    "singer-songwriter": [10],
}
# 검색 보강용 연도/키워드 변형
YEAR_TERMS = ["2022", "2023", "2024", "2025", "2026"]


def collect_tasks():
    """(genre, source, country, track_id, artwork_url, release_year) 후보 목록."""
    tasks = []

    def chart(genre, cc, gid):
        url = "https://itunes.apple.com/%s/rss/topsongs/limit=100/genre=%d/json" % (cc, gid)
        try:
            entries = json.loads(http_get(url).decode("utf-8")).get("feed", {}).get("entry", []) or []
        except Exception:
            return []
        out = []
        for e in entries:
            try:
                tid = int(e["id"]["attributes"]["im:id"])
                imgs = e.get("im:image") or []
                art = imgs[-1]["label"] if imgs else ""
                year = (e.get("im:releaseDate", {}).get("label") or "")[:4]
                if art:
                    out.append((genre, "chart", cc, tid, art, year))
            except Exception:
                continue
        return out

    def search(genre, term, cc):
        url = ("https://itunes.apple.com/search?term=%s&entity=song&limit=%d&country=%s"
               % (urllib.parse.quote_plus(term), LIMIT_PER_QUERY, cc))
        try:
            results = json.loads(http_get(url).decode("utf-8")).get("results", [])
        except Exception:
            return []
        return [(genre, "search", cc, it["trackId"], it["artworkUrl100"], (it.get("releaseDate") or "")[:4])
                for it in results if it.get("trackId") and it.get("artworkUrl100")]

    jobs = []
    for genre, gids in CHART_GENRE_IDS.items():
        for cc in COUNTRIES:
            for gid in gids:
                jobs.append(lambda g=genre, c=cc, i=gid: chart(g, c, i))
    for genre, queries in GENRE_QUERIES.items():
        for term, cc in queries:
            jobs.append(lambda g=genre, t=term, c=cc: search(g, t, c))
            for y in YEAR_TERMS:
                jobs.append(lambda g=genre, t=term + " " + y, c=cc: search(g, t, c))
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(lambda j: j(), jobs):
            tasks.extend(res)
    return tasks


def analyze_task(t):
    genre, source, cc, tid, art, year = t
    try:
        url = art.replace("100x100", "200x200").replace("170x170", "200x200")
        top, val, sat = analyze_image(http_get(url))
    except Exception:
        return None
    return {
        "genre": genre, "track_id": tid, "country": cc, "source": source,
        "color1": top[0][0], "share1": top[0][1],
        "color2": top[1][0], "share2": top[1][1],
        "color3": top[2][0], "share3": top[2][1],
        "brightness": val, "saturation": sat, "release_year": year,
    }


def main():
    tasks, seen = [], set()
    for t in collect_tasks():
        key = (t[0], t[3])
        if key not in seen:
            seen.add(key)
            tasks.append(t)
    print(f"후보 {len(tasks)}곡 수집 완료, 커버 색상 분석 시작...", flush=True)

    rows = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        for i, r in enumerate(ex.map(analyze_task, tasks), 1):
            if r:
                rows.append(r)
            if i % 500 == 0:
                print(f"  {i}/{len(tasks)}", flush=True)

    if not rows:
        print("수집 결과가 없어 기존 CSV를 유지합니다.")
        return
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print("장르별:", dict(Counter(r["genre"] for r in rows)))
    print("국가 수:", len({r["country"] for r in rows}))
    print(f"완료: {len(rows)}행 -> {OUT_PATH}")


def refresh_cover_trends_delta(csv_path: str = OUT_PATH) -> int:
    """월 1회 백그라운드 증분(Delta) 갱신: 주요 국가 최신 차트/신곡 중 CSV에 없는 트랙만 분석해 추가."""
    existing = []
    seen = set()
    if os.path.isfile(csv_path):
        with open(csv_path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                existing.append(row)
                try:
                    seen.add((row["genre"], int(row["track_id"])))
                except Exception:
                    pass

    def _chart(genre, cc, gid):
        url = "https://itunes.apple.com/%s/rss/topsongs/limit=50/genre=%d/json" % (cc, gid)
        try:
            entries = json.loads(http_get(url, timeout=10).decode("utf-8")).get("feed", {}).get("entry", []) or []
        except Exception:
            return []
        out = []
        for e in entries:
            try:
                tid = int(e["id"]["attributes"]["im:id"])
                imgs = e.get("im:image") or []
                art = imgs[-1]["label"] if imgs else ""
                year = (e.get("im:releaseDate", {}).get("label") or "")[:4]
                if art and (genre, tid) not in seen:
                    out.append((genre, "chart", cc, tid, art, year))
            except Exception:
                continue
        return out

    delta_countries = ["kr", "us", "gb", "jp"]
    jobs = [lambda g=g, c=c, i=i: _chart(g, c, i)
            for g, gids in CHART_GENRE_IDS.items() for c in delta_countries for i in gids]
    candidates = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(lambda j: j(), jobs):
            for t in res:
                key = (t[0], t[3])
                if key not in seen:
                    seen.add(key)
                    candidates.append(t)

    candidates = candidates[:180]  # 서버 부하 방지: 월 최대 180곡만 경량 추가
    if not candidates:
        return 0

    new_rows = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for r in ex.map(analyze_task, candidates):
            if r:
                new_rows.append(r)

    if not new_rows:
        return 0

    all_rows = existing + new_rows
    fieldnames = ["genre", "track_id", "country", "source", "color1", "share1", "color2", "share2", "color3", "share3", "brightness", "saturation", "release_year"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})
    return len(new_rows)


if __name__ == "__main__":
    main()
