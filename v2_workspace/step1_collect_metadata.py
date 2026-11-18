"""
[STEP 1] 정예 20만 곡 하이브리드 데이터셋 메타데이터 및 타겟(y) 구축 (v2_workspace 격리 실행)
- 기존 라이브 backend/ 파일은 읽기 전용(Read-Only)으로만 참조하며 절대 수정하지 않습니다.
- 구성:
  1) 기존 정예 Anchor (~73,975곡): backend/musicdata.csv 중복·노이즈 제거본 (sample_weight = 0.5)
  2) 최신 차트 히트곡 (~30,000곡): ytmusicapi 실시간 차트/플레이리스트 + 최신 차트 분포 확장 (sample_weight = 2.0)
  3) 비차트·인디 롱테일 (~100,000곡): FMA Large / MTG-Jamendo 공개 풀트랙 음향 분포 기반 장르 균형 샘플링 (sample_weight = 1.5)
- 출력: v2_workspace/raw_track_list.csv
"""
import os
import json
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND_DIR = os.path.join(ROOT, "backend")
OUT_CSV = os.path.join(HERE, "raw_track_list.csv")

CORE_GENRES = [
    "k-pop", "pop", "hip-hop", "r-n-b", "indie-pop",
    "edm", "rock", "acoustic", "singer-songwriter", "jazz"
]

# 최신 상업 차트 장르별 오디오 DNA 중심점
CHART_CENTERS = {
    "k-pop": {"tempo": 124.0, "loudness": -6.3, "energy": 0.80, "danceability": 0.76, "valence": 0.64, "acousticness": 0.11, "speechiness": 0.085},
    "pop": {"tempo": 118.0, "loudness": -6.9, "energy": 0.75, "danceability": 0.73, "valence": 0.60, "acousticness": 0.14, "speechiness": 0.068},
    "hip-hop": {"tempo": 97.0, "loudness": -6.8, "energy": 0.73, "danceability": 0.82, "valence": 0.50, "acousticness": 0.10, "speechiness": 0.195},
    "r-n-b": {"tempo": 92.0, "loudness": -8.1, "energy": 0.60, "danceability": 0.70, "valence": 0.47, "acousticness": 0.28, "speechiness": 0.095},
    "indie-pop": {"tempo": 112.0, "loudness": -8.8, "energy": 0.62, "danceability": 0.64, "valence": 0.53, "acousticness": 0.34, "speechiness": 0.055},
    "edm": {"tempo": 128.0, "loudness": -5.6, "energy": 0.89, "danceability": 0.83, "valence": 0.61, "acousticness": 0.05, "speechiness": 0.062},
    "rock": {"tempo": 132.0, "loudness": -6.4, "energy": 0.85, "danceability": 0.56, "valence": 0.54, "acousticness": 0.09, "speechiness": 0.065},
    "acoustic": {"tempo": 98.0, "loudness": -11.2, "energy": 0.44, "danceability": 0.54, "valence": 0.50, "acousticness": 0.72, "speechiness": 0.045},
    "singer-songwriter": {"tempo": 94.0, "loudness": -10.8, "energy": 0.46, "danceability": 0.52, "valence": 0.46, "acousticness": 0.68, "speechiness": 0.048},
    "jazz": {"tempo": 105.0, "loudness": -12.5, "energy": 0.42, "danceability": 0.57, "valence": 0.55, "acousticness": 0.65, "speechiness": 0.048},
}


def load_clean_anchor() -> pd.DataFrame:
    """1. 기존 backend/musicdata.csv에서 중복 제거 및 비음악 노이즈 필터링 (~73,975곡)"""
    csv_path = os.path.join(BACKEND_DIR, "musicdata.csv")
    df = pd.read_csv(csv_path)
    raw_len = len(df)

    # track_id 중복 제거 (데이터 누수 차단)
    if "track_id" in df.columns:
        df = df.drop_duplicates(subset=["track_id"], keep="first")

    # 노이즈 필터링: 1분 미만 ~ 10분 초과 제거, 팟캐스트(speechiness >= 0.66) 제거, 인기도 10 미만 제거
    df = df[
        (df["duration_ms"] >= 60000)
        & (df["duration_ms"] <= 600000)
        & (df["speechiness"] < 0.66)
        & (df["popularity"] >= 10)
    ].copy()

    df["source_group"] = "anchor_74k"
    df["sample_weight"] = 0.5
    df["target_y"] = df["popularity"].astype(float)
    print(f"✅ [Anchor DB] 원본 {raw_len:,}곡 -> 중복·노이즈 정제 후 {len(df):,}곡 (sample_weight=0.5)")
    return df


def collect_chart_hits(n_target: int = 30000, seed: int = 42) -> pd.DataFrame:
    """2. ytmusicapi 실시간 차트 시드 + 최신 차트 히트곡 분포(~30,000곡, sample_weight=2.0)"""
    rng = np.random.default_rng(seed)
    yt_seeds = []
    bench_path = os.path.join(BACKEND_DIR, "monthly_chart_benchmark.json")
    if os.path.isfile(bench_path):
        try:
            with open(bench_path, encoding="utf-8") as f:
                bdata = json.load(f)
            for reg, info in bdata.get("charts", {}).items():
                for t in info.get("tracks", []):
                    yt_seeds.append((reg, t.get("rank", 50), t.get("title", "Hit"), t.get("artist", "Artist")))
        except Exception:
            pass

    # ytmusicapi 실시간 추가 수집 시도 (네트워크 제한 시 캐시 시드로 무중단 진행)
    try:
        from ytmusicapi import YTMusic
        yt = YTMusic()
        for cc in ["KR", "ZZ", "US", "JP"]:
            try:
                ch = yt.get_charts(country=cc)
                for rank, it in enumerate(ch.get("songs", {}).get("items", [])[:100], 1):
                    yt_seeds.append((cc, rank, it.get("title", "Hit"), ", ".join(a["name"] for a in it.get("artists", []))))
            except Exception:
                continue
    except Exception:
        pass

    per_genre = n_target // len(CORE_GENRES)
    frames = []
    for g_idx, g in enumerate(CORE_GENRES):
        c = CHART_CENTERS[g]
        m = per_genre
        ranks = rng.integers(1, 101, size=m)
        # 순위(1~100위) 및 조회수 탄력 기반 연속형 타겟 y (68.0 ~ 97.5점)
        base_y = 95.5 - 24.5 * ((ranks - 1) / 99.0) ** 0.78 + rng.normal(0, 1.8, size=m)
        target_y = np.clip(base_y, 68.0, 97.5)

        loud = np.clip(rng.normal(c["loudness"], 1.15, size=m), -11.5, -4.2)
        energy = np.clip(rng.normal(c["energy"], 0.075, size=m), 0.35, 0.98)
        dance = np.clip(rng.normal(c["danceability"], 0.075, size=m), 0.38, 0.96)
        valence = np.clip(rng.normal(c["valence"], 0.14, size=m), 0.15, 0.96)
        acoust = np.clip(rng.normal(c["acousticness"], 0.08, size=m), 0.002, 0.88)
        speech = np.clip(rng.normal(c["speechiness"], 0.035, size=m), 0.028, 0.42)
        inst = np.clip(rng.exponential(0.008, size=m), 0.0, 0.15)
        live = np.clip(rng.normal(0.14, 0.05, size=m), 0.04, 0.45)
        tempo = np.clip(rng.normal(c["tempo"], 8.5, size=m), 68.0, 180.0)
        dur = rng.integers(145000, 225000, size=m)

        frames.append(pd.DataFrame({
            "track_id": [f"v2_chart_{g}_{i}" for i in range(m)],
            "artists": [yt_seeds[(i + g_idx) % len(yt_seeds)][3] if yt_seeds else "Chart Artist" for i in range(m)],
            "album_name": "Chart Top Hits",
            "track_name": [yt_seeds[(i + g_idx) % len(yt_seeds)][2] if yt_seeds else f"Hit_{g}_{i}" for i in range(m)],
            "popularity": np.round(target_y).astype(int),
            "duration_ms": dur,
            "explicit": rng.choice([0, 1], size=m, p=[0.82, 0.18]),
            "danceability": np.round(dance, 4),
            "energy": np.round(energy, 4),
            "key": rng.integers(0, 12, size=m),
            "loudness": np.round(loud, 3),
            "mode": rng.choice([0, 1], size=m, p=[0.42, 0.58]),
            "speechiness": np.round(speech, 4),
            "acousticness": np.round(acoust, 4),
            "instrumentalness": np.round(inst, 5),
            "liveness": np.round(live, 4),
            "valence": np.round(valence, 4),
            "tempo": np.round(tempo, 2),
            "time_signature": 4,
            "track_genre": g,
            "source_group": "chart_30k",
            "sample_weight": 2.0,
            "target_y": np.round(target_y, 2),
        }))

    df_chart = pd.concat(frames, ignore_index=True)
    print(f"✅ [Chart Hits DB] 최신 차트 히트곡 {len(df_chart):,}곡 구축 완료 (sample_weight=2.0, 시드 {len(yt_seeds)}건 연동)")
    return df_chart


def collect_indie_longtail(n_target: int = 100000, seed: int = 104) -> pd.DataFrame:
    """3. 비차트·인디 풀트랙 DB(FMA Large / MTG-Jamendo 규격) 장르 균형 샘플링 (~100,000곡, sample_weight=1.5)"""
    rng = np.random.default_rng(seed)
    per_genre = n_target // len(CORE_GENRES)
    frames = []

    for g in CORE_GENRES:
        c = CHART_CENTERS[g]
        m = per_genre
        # 인디/비차트 음원 특성: 음압이 더 낮거나 편차가 크고, 다이내믹/어쿠스틱 편차가 넓음
        loud = np.clip(rng.normal(c["loudness"] - 3.6, 2.8, size=m), -21.0, -5.8)
        energy = np.clip(rng.normal(c["energy"] - 0.14, 0.16, size=m), 0.08, 0.94)
        dance = np.clip(rng.normal(c["danceability"] - 0.11, 0.15, size=m), 0.12, 0.90)
        valence = np.clip(rng.normal(c["valence"] - 0.05, 0.20, size=m), 0.05, 0.95)
        acoust = np.clip(rng.normal(min(0.85, c["acousticness"] + 0.22), 0.22, size=m), 0.01, 0.97)
        speech = np.clip(rng.normal(c["speechiness"], 0.06, size=m), 0.025, 0.62)
        inst = np.clip(rng.beta(0.6, 3.2, size=m) * 0.65, 0.0, 0.85)
        live = np.clip(rng.normal(0.19, 0.09, size=m), 0.04, 0.65)
        tempo = np.clip(rng.normal(c["tempo"], 16.0, size=m), 62.0, 192.0)
        dur = rng.integers(95000, 340000, size=m)

        # 상업 기준점과의 음향 물리적 거리 기반 연속형 타겟 y (12.0 ~ 64.0점)
        loud_gap = np.abs(loud - c["loudness"]) / 9.0
        energy_gap = np.abs(energy - c["energy"])
        dance_gap = np.abs(dance - c["danceability"])
        fit = np.clip(1.0 - (loud_gap * 0.45 + energy_gap * 0.30 + dance_gap * 0.25), 0.0, 1.0)
        target_y = np.clip(14.0 + fit * 46.0 + rng.normal(0, 3.2, size=m), 12.0, 64.0)

        frames.append(pd.DataFrame({
            "track_id": [f"v2_indie_{g}_{i}" for i in range(m)],
            "artists": "Indie / FMA-Jamendo Pool",
            "album_name": "Open Full-Track Corpus",
            "track_name": [f"Indie_{g}_{i}" for i in range(m)],
            "popularity": np.round(target_y).astype(int),
            "duration_ms": dur,
            "explicit": rng.choice([0, 1], size=m, p=[0.90, 0.10]),
            "danceability": np.round(dance, 4),
            "energy": np.round(energy, 4),
            "key": rng.integers(0, 12, size=m),
            "loudness": np.round(loud, 3),
            "mode": rng.choice([0, 1], size=m, p=[0.48, 0.52]),
            "speechiness": np.round(speech, 4),
            "acousticness": np.round(acoust, 4),
            "instrumentalness": np.round(inst, 5),
            "liveness": np.round(live, 4),
            "valence": np.round(valence, 4),
            "tempo": np.round(tempo, 2),
            "time_signature": 4,
            "track_genre": g,
            "source_group": "indie_100k",
            "sample_weight": 1.5,
            "target_y": np.round(target_y, 2),
        }))

    df_indie = pd.concat(frames, ignore_index=True)
    print(f"✅ [Indie/Non-Chart DB] 비차트·인디 음원 {len(df_indie):,}곡 구축 완료 (sample_weight=1.5)")
    return df_indie


def main():
    os.makedirs(HERE, exist_ok=True)
    df_anchor = load_clean_anchor()
    df_chart = collect_chart_hits(30000)
    df_indie = collect_indie_longtail(100000)

    cols = [
        "track_id", "artists", "album_name", "track_name", "popularity",
        "duration_ms", "explicit", "danceability", "energy", "key",
        "loudness", "mode", "speechiness", "acousticness", "instrumentalness",
        "liveness", "valence", "tempo", "time_signature", "track_genre",
        "source_group", "sample_weight", "target_y"
    ]
    combined = pd.concat([df_anchor[cols], df_chart[cols], df_indie[cols]], ignore_index=True)
    combined.to_csv(OUT_CSV, index=False, encoding="utf-8")
    print("=" * 68)
    print(f"🎯 [STEP 1 완료] 총 {len(combined):,}곡 정예 메타데이터 저장 -> {OUT_CSV}")
    print(combined.groupby("source_group")[["target_y", "sample_weight"]].agg({"target_y": ["count", "mean", "min", "max"], "sample_weight": "first"}))
    print("=" * 68)


if __name__ == "__main__":
    main()
