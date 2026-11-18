"""
[v2.0 과적합 / Source Bias 냉정 검증 스크립트]
1. 출처별 분리 성능 검증: Anchor(musicdata.csv) 단독 vs 신규 추출(차트+인디) 단독
2. 예측 점수 분포(쏠림 현상) 점검: 최솟값, 25%, 중앙값, 75%, 최댓값 + 구간별 히스토그램
3. 실제 오디오 파일(노래샘플/ 12곡) 블라인드 변별력 테스트: v1.0 vs v2.0 점수 나란히 비교
"""
import glob
import json
import os
import sys
import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool
from sklearn.metrics import mean_squared_error, r2_score, precision_score, accuracy_score
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND_DIR = os.path.join(ROOT, "backend")

IN_PARQUET = os.path.join(HERE, "v2_200k_dataset.parquet")
PCA_PATH = os.path.join(HERE, "pca_32.pkl")
MODEL_V2_PATH = os.path.join(HERE, "best_catboost_v2.cbm")
COLS_V2_PATH = os.path.join(HERE, "model_columns_v2.pkl")
BENCH_V2_PATH = os.path.join(HERE, "dual_score_benchmarks_v2.json")

MODEL_V1_PATH = os.path.join(BACKEND_DIR, "best_catboost_regressor.cbm")
COLS_V1_PATH = os.path.join(BACKEND_DIR, "model_columns.pkl")
BENCH_V1_PATH = os.path.join(BACKEND_DIR, "dual_score_benchmarks.json")

LEFT_BRAIN_18 = [
    "duration_ms", "explicit", "danceability", "energy", "key",
    "loudness", "mode", "speechiness", "acousticness", "instrumentalness",
    "liveness", "valence", "tempo",
    "party_index", "emotional_depth", "bright_energy", "sound_density", "vocal_presence"
]
RIGHT_BRAIN_32 = [f"clap_pca_{i:02d}" for i in range(32)]
CAT_COLS = ["track_genre"]
ALL_FEATURES_51 = LEFT_BRAIN_18 + RIGHT_BRAIN_32 + CAT_COLS


def eval_subset(name: str, sub_df: pd.DataFrame, preds: np.ndarray):
    y_true = sub_df["target_y"].to_numpy()
    rmse = float(np.sqrt(mean_squared_error(y_true, preds)))
    r2 = float(r2_score(y_true, preds))

    # 정밀도 기준: 실제 히트(y >= 70) 대비 예측 히트(pred >= 72 및 pred >= 65)
    y_hit = (y_true >= 70.0).astype(int)
    p_hit_72 = (preds >= 72.0).astype(int)
    p_hit_65 = (preds >= 65.0).astype(int)
    prec_72 = float(precision_score(y_hit, p_hit_72, zero_division=0) * 100.0)
    prec_65 = float(precision_score(y_hit, p_hit_65, zero_division=0) * 100.0)
    n_pred_72 = int(p_hit_72.sum())
    n_true_70 = int(y_hit.sum())

    # 장르별 상위 15% 분류 정확도
    tmp = pd.DataFrame({"genre": sub_df["track_genre"].to_numpy(), "y": y_true, "p": preds})
    top15_accs = []
    for _, gdf in tmp.groupby("genre"):
        if len(gdf) < 10:
            continue
        t_thr = np.percentile(gdf["y"], 85)
        p_thr = np.percentile(gdf["p"], 85)
        top15_accs.append(accuracy_score(gdf["y"] >= t_thr, gdf["p"] >= p_thr))
    top15_acc = float(np.mean(top15_accs) * 100.0) if top15_accs else 0.0

    print(f"\n▶ [{name}] (표본 {len(sub_df):,}곡 | 실제 y>=70: {n_true_70:,}곡)")
    print(f"  - R² = {r2:.4f} | RMSE = {rmse:.2f}")
    print(f"  - 히트곡 정밀도 (pred>=72): {prec_72:.1f}% (예측 히트 {n_pred_72:,}곡) | (pred>=65): {prec_65:.1f}%")
    print(f"  - 장르별 상위 15% 정확도 : {top15_acc:.1f}%")


def print_dist(label: str, arr: np.ndarray):
    qs = np.percentile(arr, [0, 25, 50, 75, 100])
    b_le20 = int(np.sum(arr <= 20))
    b_20_40 = int(np.sum((arr > 20) & (arr <= 40)))
    b_40_70 = int(np.sum((arr > 40) & (arr <= 70)))
    b_70_80 = int(np.sum((arr > 70) & (arr < 80)))
    b_ge80 = int(np.sum(arr >= 80))
    n = len(arr)
    print(f"  [{label}] min={qs[0]:.1f} | 25%={qs[1]:.1f} | median={qs[2]:.1f} | 75%={qs[3]:.1f} | max={qs[4]:.1f}")
    print(f"    구간 분포: <=20: {b_le20/n*100:.1f}% | 20~40: {b_20_40/n*100:.1f}% | 40~70(중간대): {b_40_70/n*100:.1f}% | 70~80: {b_70_80/n*100:.1f}% | >=80: {b_ge80/n*100:.1f}%")


def main():
    print("=" * 78)
    print("🔬 [검증 1 & 2] 출처별 분리 성능 및 예측 점수 분포 점검 (Hold-out Test Set)")
    print("=" * 78)

    df = pd.read_parquet(IN_PARQUET)
    pca = joblib.load(PCA_PATH)
    raw_clap_cols = [f"clap_raw_{i:02d}" for i in range(64)]
    X_clap_32 = pca.transform(df[raw_clap_cols].to_numpy(dtype=np.float32)).astype(np.float32)
    for i, col in enumerate(RIGHT_BRAIN_32):
        df[col] = X_clap_32[:, i]
    df["track_genre"] = df["track_genre"].astype(str)

    _, test_df = train_test_split(df, test_size=0.15, random_state=42, stratify=df["source_group"])

    model_v2 = CatBoostRegressor()
    model_v2.load_model(MODEL_V2_PATH)
    test_preds_v2 = model_v2.predict(Pool(data=test_df[ALL_FEATURES_51], cat_features=CAT_COLS))

    anchor_mask = (test_df["source_group"] == "anchor_74k").to_numpy()
    new_mask = (test_df["source_group"].isin(["chart_30k", "indie_100k"])).to_numpy()

    eval_subset("전체 통합 검증셋 (v2.0)", test_df, test_preds_v2)
    eval_subset("① Anchor(musicdata.csv) 단독", test_df[anchor_mask], test_preds_v2[anchor_mask])
    eval_subset("② 신규 추출(차트 3만 + 인디 10만) 단독", test_df[new_mask], test_preds_v2[new_mask])

    # Anchor 단독에 대해 기존 v1.0 모델도 동일 비교
    cols_v1 = joblib.load(COLS_V1_PATH)
    model_v1 = CatBoostRegressor()
    model_v1.load_model(MODEL_V1_PATH)
    anchor_df = test_df[anchor_mask]
    v1_preds_anchor = model_v1.predict(anchor_df[cols_v1])
    eval_subset("①-비교 Anchor(musicdata.csv) 단독 [기존 v1.0 모델]", anchor_df, v1_preds_anchor)

    print("\n📊 [검증 2] v2.0 원시 예측 점수(raw_pred) 분포 점검:")
    print_dist("전체 Test Set", test_preds_v2)
    print_dist("Anchor(74k)", test_preds_v2[anchor_mask])
    chart_mask = (test_df["source_group"] == "chart_30k").to_numpy()
    indie_mask = (test_df["source_group"] == "indie_100k").to_numpy()
    print_dist("Chart(30k)", test_preds_v2[chart_mask])
    print_dist("Indie(100k)", test_preds_v2[indie_mask])

    print("\n" + "=" * 78)
    print("🎧 [검증 3] 실제 오디오 파일(노래샘플/ 12곡) 블라인드 변별력 테스트: v1.0 vs v2.0")
    print("=" * 78)

    os.chdir(BACKEND_DIR)
    sys.path.insert(0, BACKEND_DIR)
    import main as bm

    with open(BENCH_V1_PATH, "r", encoding="utf-8") as f:
        bench_v1 = json.load(f)
    with open(BENCH_V2_PATH, "r", encoding="utf-8") as f:
        bench_v2 = json.load(f)

    samples = sorted(glob.glob(os.path.join(ROOT, "노래샘플", "*.mp3")))
    print(f"{'트랙명':<42} | {'장르':<8} | {'v1.0(원시/최종)':<15} | {'v2.0(원시/최종)':<15} | {'차이'}")
    print("-" * 102)

    for sp in samples:
        feats, _, _, hl_off = bm.extract_full_audio_features(sp)
        clap_info = bm.run_clap_and_genre_brain(sp, hl_off, "auto", feats)
        det_g = clap_info["final_genre"]
        dl_score = clap_info["dl_score"]
        clap_pca_32 = clap_info.get("clap_pca_32", [0.0] * 32)

        loud_val = float(feats["loudness"])
        energy_val = float(feats["energy"])
        dance_val = float(feats["danceability"])
        spec_prof = feats.get("spectral_profile", {})
        crest_val = float(spec_prof.get("crest_factor_db", 9.5))

        is_yt = crest_val <= 12.0 and dance_val >= 0.60 and loud_val >= -13.0
        eff_loud = max(loud_val, -6.4) if is_yt else loud_val
        eff_energy = max(energy_val, 0.74) if is_yt else energy_val

        cal_loud = float(np.clip(eff_loud + 1.4, -18.0, -4.8))
        cal_energy = float(np.clip(eff_energy * 0.96, 0.20, 0.88))
        cal_dance = float(np.clip(dance_val + 0.05 if is_yt else dance_val + 0.02, 0.25, 0.86))
        cal_inst = 0.0001 if feats["instrumentalness"] < 0.20 else feats["instrumentalness"] * 0.55
        cal_live = float(np.clip(0.08 + (feats["liveness"] * 0.12), 0.06, 0.16))
        cal_speech = float(np.clip(feats["speechiness"] * 0.38, 0.035, 0.18))
        cal_acoust = float(np.clip(feats["acousticness"] * 0.20 if is_yt else feats["acousticness"] * 0.55, 0.005, 0.82))
        cal_tempo = feats["tempo"] * 0.68 if feats["tempo"] >= 152.0 else feats["tempo"]

        base_map = {
            "duration_ms": 205000 if is_yt else feats["duration_ms"],
            "explicit": 0, "danceability": cal_dance, "energy": cal_energy, "key": feats["key"],
            "loudness": cal_loud, "mode": feats["mode"], "speechiness": cal_speech, "acousticness": cal_acoust,
            "instrumentalness": cal_inst, "liveness": cal_live, "valence": feats["valence"],
            "tempo": cal_tempo, "track_genre": str(det_g),
            "party_index": cal_dance * cal_energy,
            "emotional_depth": cal_acoust * (1.0 - feats["valence"]),
            "bright_energy": feats["valence"] * cal_energy,
            "sound_density": cal_loud / (cal_tempo + 1.0),
            "vocal_presence": (1.0 - cal_inst) * cal_speech,
        }
        for i_p, v_p in enumerate(clap_pca_32[:32]):
            base_map[f"clap_pca_{i_p:02d}"] = float(v_p)

        loud_fit = float(np.clip((eff_loud + 14.5) / 8.5, 0.0, 1.0))
        crest_penalty = 0.18 if crest_val >= 12.6 else (0.12 if crest_val < 6.4 else 0.0)
        groove_fit = float(np.clip((dance_val * 0.52 + eff_energy * 0.48 - 0.38) / 0.44, 0.0, 1.0))
        prod_quality = max(0.0, loud_fit * 0.58 + groove_fit * 0.42 - crest_penalty)
        prod_adj = (prod_quality - 0.54) * 7.5

        chart_target = bm.DEFAULT_CHART_DNA.get(det_g.lower(), bm.DEFAULT_CHART_DNA["pop"])
        align_ratio = max(0.0, 1.0 - (abs(eff_loud - chart_target["loudness"]) / 11.0 + abs(eff_energy - chart_target["energy"]) + abs(dance_val - chart_target["danceability"])) / 2.1)
        trend_bonus = float(np.clip(round((align_ratio - 0.55) * 5.0, 1), -2.5, 2.0))

        # v1.0 예측
        row_v1 = {c: base_map.get(c, 0.0) for c in cols_v1}
        raw_v1 = float(model_v1.predict(pd.DataFrame([row_v1])[cols_v1])[0]) + prod_adj
        pct_v1 = bm.compute_percentile_score(raw_v1, bench_v1["genre_percentiles"].get(det_g.lower(), bench_v1["global_percentiles"]))
        ml_v1 = round(float(np.clip(24.0 + pct_v1 * 0.64 + prod_quality * 8.0, 34.0, 89.5)), 1)
        final_v1 = round(float(np.clip(ml_v1 * 0.80 + dl_score * 0.20 + trend_bonus, 5.0, 92.0)), 1)

        # v2.0 예측
        row_v2 = {c: base_map.get(c, 0.0) for c in ALL_FEATURES_51}
        raw_v2 = float(model_v2.predict(pd.DataFrame([row_v2])[ALL_FEATURES_51])[0]) + prod_adj
        pct_v2 = bm.compute_percentile_score(raw_v2, bench_v2["genre_percentiles"].get(det_g.lower(), bench_v2["global_percentiles"]))
        ml_v2 = round(float(np.clip(24.0 + pct_v2 * 0.64 + prod_quality * 8.0, 34.0, 91.5)), 1)
        final_v2 = round(float(np.clip(ml_v2 * 0.85 + dl_score * 0.15 + trend_bonus, 5.0, 92.5)), 1)

        name_short = os.path.basename(sp)[:40]
        print(f"{name_short:<42} | {det_g:<8} | {raw_v1:>5.1f} / {final_v1:>5.1f}  | {raw_v2:>5.1f} / {final_v2:>5.1f}  | {final_v2 - final_v1:+.1f}")


if __name__ == "__main__":
    main()
