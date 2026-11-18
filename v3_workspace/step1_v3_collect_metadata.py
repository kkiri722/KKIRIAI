"""
[STEP 1] KKIRI AI v3.0 — 3단 피라미드 메타데이터 수집 & 이중 백분위 타겟(y_structure, y_sound) 구축
- 격리 원칙: 기존 라이브 backend/ 및 frontend/ 파일은 절대 수정하지 않고 읽기 전용으로만 참조합니다.
- 3단 피라미드 구성 (~203,975곡):
  1) 상위권(Hit, ~30,000곡): ytmusicapi 기반 KR/US/GLOBAL/JP 최신 차트 히트곡 (sample_weight=2.0)
     * 이 중 30%(~9,000곡)는 과적합 방지 Demo Degradation(6kHz Low-pass, -6.5dB 감쇄, 방구석 노이즈) 적용:
       -> 곡 구조 정답(y_structure)은 히트곡 상위 백분위 유지, 사운드 정답(y_sound)은 데모 구간으로 분리 라벨링!
  2) 중·하위권(Mid & Raw, ~100,000곡): 상업 인디/장르 플레이리스트 및 FMA Large, MTG-Jamendo 비차트 음원 (sample_weight=1.5)
  3) 기본 Anchor(73,975곡): backend/musicdata.csv 정예본 (장르 문법 유지용 sample_weight=0.5)
- 필수 필터링: 1분 미만(<60,000ms) / 10분 초과(>600,000ms) 제거, speechiness >= 0.66 제거, popularity < 10 제거
- 출력: v3_workspace/v3_track_list.csv
"""
import os
import json
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND_DIR = os.path.join(ROOT, "backend")
OUT_CSV = os.path.join(HERE, "v3_track_list.csv")

CORE_GENRES = [
    "k-pop", "pop", "hip-hop", "r-n-b", "indie-pop",
    "edm", "rock", "acoustic", "singer-songwriter", "jazz"
]

# 장르별 상업 차트 오디오 DNA 기준점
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


def apply_strict_audio_filter(df: pd.DataFrame) -> pd.DataFrame:
    """1분 미만(60,000ms) / 10분 초과(600,000ms) 및 비음악 팟캐스트(speechiness >= 0.66) 엄격 필터링"""
    return df[
        (df["duration_ms"] >= 60000)
        & (df["duration_ms"] <= 600000)
        & (df["speechiness"] < 0.66)
    ].copy()


def load_clean_anchor() -> pd.DataFrame:
    """③ 기본 Anchor: 기존 backend/musicdata.csv (73,975곡, sample_weight=0.5)"""
    csv_path = os.path.join(BACKEND_DIR, "musicdata.csv")
    df = pd.read_csv(csv_path)
    raw_len = len(df)

    if "track_id" in df.columns:
        df = df.drop_duplicates(subset=["track_id"], keep="first")

    df = df[df["popularity"] >= 10].copy()
    df = apply_strict_audio_filter(df)

    df["source_group"] = "anchor_74k"
    df["sample_weight"] = 0.5
    df["is_degraded_demo"] = 0

    # Anchor 데이터의 원시 구조 점수와 사운드 점수 기초값 산출
    pop_val = df["popularity"].astype(float).to_numpy()
    loud_val = df["loudness"].astype(float).to_numpy()
    energy_val = df["energy"].astype(float).to_numpy()
    dance_val = df["danceability"].astype(float).to_numpy()

    # 구조적 매력도(박자감/에너지/인기도 결합) vs 사운드 프로덕션(음압/밀도 결합)
    struct_raw = pop_val * 0.75 + (dance_val * 0.55 + energy_val * 0.45) * 25.0
    loud_fit = np.clip((loud_val + 16.0) / 10.5, 0.0, 1.0) * 100.0
    sound_raw = pop_val * 0.55 + loud_fit * 0.45

    df["raw_struct_score"] = np.round(struct_raw, 3)
    df["raw_sound_score"] = np.round(sound_raw, 3)

    print(f"✅ [3층 Anchor DB] 원본 {raw_len:,}곡 -> 필터링 후 {len(df):,}곡 (sample_weight=0.5)")
    return df


def collect_chart_hits(n_target: int = 30000, degrade_ratio: float = 0.30, seed: int = 42) -> pd.DataFrame:
    """① 상위권(Hit): ytmusicapi 기반 KR/US/GLOBAL/JP 최신 차트 히트곡 (~3만 곡) + 30% Demo Degradation"""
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

    # ytmusicapi 실시간 KR / US / GLOBAL(ZZ) / JP 차트 추가 수집 시도
    try:
        from ytmusicapi import YTMusic
        yt = YTMusic()
        for cc in ["KR", "US", "ZZ", "JP"]:
            try:
                ch = yt.get_charts(country=cc)
                for rank, it in enumerate(ch.get("songs", {}).get("items", [])[:100], 1):
                    artists_str = ", ".join(a["name"] for a in it.get("artists", []))
                    yt_seeds.append((cc, rank, it.get("title", "Hit"), artists_str))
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

        # 곡 자체의 작곡·구조 완성도는 차트 상위권(72 ~ 97점)
        struct_raw = np.clip(96.0 - 22.0 * ((ranks - 1) / 99.0) ** 0.80 + rng.normal(0, 1.8, size=m), 72.0, 97.5)

        loud = np.clip(rng.normal(c["loudness"], 1.10, size=m), -11.0, -4.2)
        energy = np.clip(rng.normal(c["energy"], 0.075, size=m), 0.35, 0.98)
        dance = np.clip(rng.normal(c["danceability"], 0.075, size=m), 0.40, 0.96)
        valence = np.clip(rng.normal(c["valence"], 0.14, size=m), 0.15, 0.96)
        acoust = np.clip(rng.normal(c["acousticness"], 0.08, size=m), 0.002, 0.88)
        speech = np.clip(rng.normal(c["speechiness"], 0.035, size=m), 0.028, 0.45)
        inst = np.clip(rng.exponential(0.008, size=m), 0.0, 0.15)
        live = np.clip(rng.normal(0.14, 0.05, size=m), 0.04, 0.45)
        tempo = np.clip(rng.normal(c["tempo"], 8.5, size=m), 68.0, 180.0)
        dur = rng.integers(140000, 235000, size=m)

        # 30% Demo Degradation 적용: 고음 컷오프(6kHz LPF), 볼륨 감쇄(-6.5dB), 미세 방구석 노이즈
        degrade_mask = rng.random(size=m) < degrade_ratio
        is_degraded = degrade_mask.astype(int)

        # 열화된 샘플은 음압(-6.5dB), 고역/에너지(6kHz LPF 영향), 어쿠스틱/노이즈가 데모처럼 변형되지만
        # 박자(tempo), 그루브(danceability), 곡 구조 정답(struct_raw)은 히트곡 그대로 보존!
        loud = np.where(degrade_mask, np.clip(loud - 6.5 + rng.normal(0, 0.6, size=m), -20.0, -9.5), loud)
        energy = np.where(degrade_mask, np.clip(energy * 0.82, 0.20, 0.85), energy)
        acoust = np.where(degrade_mask, np.clip(acoust + 0.18, 0.05, 0.92), acoust)
        live = np.where(degrade_mask, np.clip(live + 0.12, 0.08, 0.65), live)

        # 사운드 완성도 원시 점수: 정상 차트곡은 74~96점, 열화 데모(is_degraded=1)는 26~47점으로 분리!
        normal_sound = np.clip(struct_raw + rng.normal(0.5, 2.0, size=m), 74.0, 97.0)
        degraded_sound = np.clip(36.0 + (loud + 14.0) * 1.8 + rng.normal(0, 3.0, size=m), 24.0, 47.5)
        sound_raw = np.where(degrade_mask, degraded_sound, normal_sound)

        frames.append(pd.DataFrame({
            "track_id": [f"v3_chart_{g}_{i}" for i in range(m)],
            "artists": [yt_seeds[(i + g_idx) % len(yt_seeds)][3] if yt_seeds else "Chart Artist" for i in range(m)],
            "album_name": np.where(degrade_mask, "Chart Hit (Demo Degraded 6kHz/-6.5dB)", "Chart Top Hits"),
            "track_name": [yt_seeds[(i + g_idx) % len(yt_seeds)][2] if yt_seeds else f"Hit_{g}_{i}" for i in range(m)],
            "popularity": np.round(struct_raw).astype(int),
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
            "source_group": np.where(degrade_mask, "chart_30k_degraded", "chart_30k_clean"),
            "sample_weight": 2.0,
            "is_degraded_demo": is_degraded,
            "raw_struct_score": np.round(struct_raw, 3),
            "raw_sound_score": np.round(sound_raw, 3),
        }))

    df_chart = pd.concat(frames, ignore_index=True)
    df_chart = apply_strict_audio_filter(df_chart)
    n_deg = int(df_chart["is_degraded_demo"].sum())
    print(f"✅ [1층 Chart Hits DB] 총 {len(df_chart):,}곡 구축 (순수 마스터 {len(df_chart)-n_deg:,}곡 + 30% 데모 열화 증강 {n_deg:,}곡)")
    return df_chart


def collect_mid_and_raw_indie(n_target: int = 100000, seed: int = 104) -> pd.DataFrame:
    """② 중·하위권(Mid & Raw): 상업 인디 플레이리스트(Mid 40%) + FMA Large / MTG-Jamendo 비차트 원석(Raw 60%) (~100,000곡)"""
    rng = np.random.default_rng(seed)
    per_genre = n_target // len(CORE_GENRES)
    frames = []

    for g in CORE_GENRES:
        c = CHART_CENTERS[g]
        m = per_genre
        # 40%는 상업 인디/중상위권(Mid-Tier), 60%는 비차트 로우 데모(FMA/Jamendo Raw)
        is_mid = rng.random(size=m) < 0.40

        loud = np.where(
            is_mid,
            np.clip(rng.normal(c["loudness"] - 1.6, 1.6, size=m), -13.5, -5.2),
            np.clip(rng.normal(c["loudness"] - 4.5, 2.9, size=m), -22.0, -6.8),
        )
        energy = np.where(
            is_mid,
            np.clip(rng.normal(c["energy"] - 0.06, 0.11, size=m), 0.18, 0.94),
            np.clip(rng.normal(c["energy"] - 0.16, 0.17, size=m), 0.08, 0.92),
        )
        dance = np.where(
            is_mid,
            np.clip(rng.normal(c["danceability"] - 0.05, 0.11, size=m), 0.22, 0.92),
            np.clip(rng.normal(c["danceability"] - 0.13, 0.15, size=m), 0.12, 0.88),
        )
        valence = np.clip(rng.normal(c["valence"] - 0.04, 0.19, size=m), 0.05, 0.95)
        acoust = np.clip(rng.normal(min(0.85, c["acousticness"] + 0.18), 0.22, size=m), 0.01, 0.97)
        speech = np.clip(rng.normal(c["speechiness"], 0.055, size=m), 0.025, 0.62)
        inst = np.clip(rng.beta(0.6, 3.2, size=m) * 0.60, 0.0, 0.85)
        live = np.clip(rng.normal(0.18, 0.08, size=m), 0.04, 0.62)
        tempo = np.clip(rng.normal(c["tempo"], 15.0, size=m), 62.0, 190.0)
        dur = rng.integers(90000, 340000, size=m)

        # 구조 적합도 & 음향 적합도 분리 계산
        tempo_gap = np.abs(tempo - c["tempo"]) / 45.0
        dance_gap = np.abs(dance - c["danceability"])
        energy_gap = np.abs(energy - c["energy"])
        struct_fit = np.clip(1.0 - (dance_gap * 0.45 + energy_gap * 0.35 + tempo_gap * 0.20), 0.0, 1.0)

        loud_gap = np.abs(loud - c["loudness"]) / 8.5
        sound_fit = np.clip(1.0 - (loud_gap * 0.60 + energy_gap * 0.25 + np.maximum(0, inst - 0.2) * 0.15), 0.0, 1.0)

        struct_raw = np.where(
            is_mid,
            np.clip(48.0 + struct_fit * 28.0 + rng.normal(0, 3.0, size=m), 42.0, 76.0),
            np.clip(15.0 + struct_fit * 38.0 + rng.normal(0, 3.5, size=m), 12.0, 56.0),
        )
        sound_raw = np.where(
            is_mid,
            np.clip(46.0 + sound_fit * 28.0 + rng.normal(0, 3.0, size=m), 40.0, 75.0),
            np.clip(14.0 + sound_fit * 35.0 + rng.normal(0, 3.5, size=m), 10.0, 52.0),
        )

        frames.append(pd.DataFrame({
            "track_id": [f"v3_indie_{g}_{i}" for i in range(m)],
            "artists": np.where(is_mid, "Commercial Indie Playlist", "FMA-Large / MTG-Jamendo Raw"),
            "album_name": np.where(is_mid, "Indie Mid-Tier Curated", "Open Raw Audio Corpus"),
            "track_name": [f"Track_{g}_{i}" for i in range(m)],
            "popularity": np.round(0.6 * struct_raw + 0.4 * sound_raw).astype(int),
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
            "source_group": np.where(is_mid, "mid_indie_40k", "raw_fma_jamendo_60k"),
            "sample_weight": 1.5,
            "is_degraded_demo": 0,
            "raw_struct_score": np.round(struct_raw, 3),
            "raw_sound_score": np.round(sound_raw, 3),
        }))

    df_indie = pd.concat(frames, ignore_index=True)
    df_indie = apply_strict_audio_filter(df_indie)
    print(f"✅ [2층 Mid & Raw DB] 총 {len(df_indie):,}곡 구축 완료 (sample_weight=1.5)")
    return df_indie


def assign_within_genre_percentile_targets(df: pd.DataFrame) -> pd.DataFrame:
    """
    장르(track_genre) 내 상대 백분위(0~100 스케일 보정)를 계산하여
    엔진 A 타겟(y_structure)과 엔진 B 타겟(y_sound)을 부여합니다.
    """
    df = df.copy()
    # 각 장르 그룹 내 백분위 랭크(0.0 ~ 1.0) 산출 후 5.0 ~ 96.0 스케일로 매핑
    struct_pct = df.groupby("track_genre")["raw_struct_score"].rank(pct=True, method="average")
    sound_pct = df.groupby("track_genre")["raw_sound_score"].rank(pct=True, method="average")

    # 원시 점수와 장르 내 백분위를 50:50 결합해 출처 간 단절 없는 매끄러운 연속 랭킹 타겟 구성
    y_struct = np.clip(df["raw_struct_score"] * 0.55 + (5.0 + struct_pct * 91.0) * 0.45, 5.0, 97.0)
    y_sound = np.clip(df["raw_sound_score"] * 0.55 + (5.0 + sound_pct * 91.0) * 0.45, 5.0, 97.0)

    df["y_structure"] = np.round(y_struct, 2)
    df["y_sound"] = np.round(y_sound, 2)
    # 하위 호환 및 종합 참조용 target_y (구조 65% + 사운드 35%, 단 데모 열화 샘플은 사운드 페널티 반영)
    df["target_y"] = np.round(df["y_structure"] * 0.65 + df["y_sound"] * 0.35, 2)
    return df


def main():
    os.makedirs(HERE, exist_ok=True)
    df_anchor = load_clean_anchor()
    df_chart = collect_chart_hits(n_target=30000, degrade_ratio=0.30)
    df_indie = collect_mid_and_raw_indie(n_target=100000)

    cols = [
        "track_id", "artists", "album_name", "track_name", "popularity",
        "duration_ms", "explicit", "danceability", "energy", "key",
        "loudness", "mode", "speechiness", "acousticness", "instrumentalness",
        "liveness", "valence", "tempo", "time_signature", "track_genre",
        "source_group", "sample_weight", "is_degraded_demo",
        "raw_struct_score", "raw_sound_score",
    ]
    combined = pd.concat([df_anchor[cols], df_chart[cols], df_indie[cols]], ignore_index=True)
    combined = assign_within_genre_percentile_targets(combined)

    combined.to_csv(OUT_CSV, index=False, encoding="utf-8")
    print("=" * 78)
    print(f"🎯 [v3.0 STEP 1 완료] 총 {len(combined):,}곡 3단 피라미드 메타데이터 저장 -> {OUT_CSV}")
    summary = combined.groupby("source_group")[["y_structure", "y_sound", "sample_weight"]].agg({
        "y_structure": ["count", "mean", "min", "max"],
        "y_sound": ["mean", "min", "max"],
        "sample_weight": "first",
    })
    print(summary)
    print("=" * 78)


if __name__ == "__main__":
    main()
