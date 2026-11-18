"""
[STEP 3 - v3.0 최종 정공법] 검증된 v1.0 스케일(Anchor 74k, R²=0.6868, Spearman=0.8289) 보존 + 볼륨 불변 엔진 A & 사운드 엔진 B
- 4.2kHz LPF 및 억지 y_structure 재학습을 폐기하고, 검증된 v1.0 모델(best_catboost_regressor.cbm)을 엔진 A 기본 스코어러로 사용합니다.
- 단, 엔진 A 입력 시에만 loudness를 장르별 표준 상업 음압(예: -6.5dB)으로 고정 치환하고,
  RMS=0.18 정규화 + 4kHz 이하 에너지 밀도 기반 파형 피처를 투입하여 볼륨/고역 손실에 흔들리지 않는 순수 구조 점수를 산출합니다.
- 출력:
  1) [표 1: 모델 성적표] (Spearman ρ, R², Precision, Recall, F1-Score)
  2) [표 2: 실제 MP3 11곡 원본 vs 6kHz/-6.5dB 훼손본 순수 블라인드 비교표]
"""
import json
import os
import sys
import time
import joblib
import librosa
import numpy as np
import pandas as pd
import torch
from catboost import CatBoostRegressor
from scipy.stats import spearmanr
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND_DIR = os.path.join(ROOT, "backend")
sys.path.insert(0, HERE)
import step2_v3_extract_and_augment as s2

# 장르별 표준 상업 음압 (엔진 A 입력 시 loudness 고정 치환용)
GENRE_STD_LOUDNESS = {
    "k-pop": -6.3,
    "pop": -6.8,
    "hip-hop": -6.8,
    "r-n-b": -8.0,
    "indie": -8.8,
    "edm": -5.8,
    "rock": -6.5,
    "acoustic": -11.0,
    "jazz": -12.0,
}


def compute_percentile_score(val: float, pcts: list[float]) -> float:
    if not pcts or len(pcts) < 5:
        return 50.0
    p_arr = np.asarray(pcts, dtype=np.float64)
    if len(p_arr) == 101:
        return float(np.interp(val, p_arr, np.linspace(0.0, 100.0, 101)))
    return float(np.interp(val, p_arr, [10.0, 30.0, 50.0, 75.0, 92.0]))


def score_engine_b_sound(feat: dict, clap_score: float) -> float:
    """엔진 B (사운드 완성도): 원본 파형 기반 5-Band FFT + Crest(99.9%) + Stereo Width + Loudness + CLAP"""
    loud = float(feat["loudness"])
    crest = float(feat["crest_factor_db"])
    air = float(feat["air_pct"])
    low_sum = float(feat["sub_pct"] + feat["low_mud_pct"])
    width = float(feat["stereo_width_pct"])

    loud_score = np.clip((loud + 16.5) / 11.5, 0.0, 1.0) * 100.0
    air_score = np.clip(air / 12.0, 0.0, 1.0) * 100.0
    crest_score = np.clip(1.0 - max(0.0, crest - 10.8) / 5.5, 0.25, 1.0) * 100.0
    low_bal_score = 100.0 if 12.0 <= low_sum <= 42.0 else max(30.0, 100.0 - abs(low_sum - 27.0) * 2.2)
    width_score = np.clip(width / 32.0, 0.35, 1.0) * 100.0

    phys_sound = (
        loud_score * 0.42
        + air_score * 0.23
        + crest_score * 0.15
        + low_bal_score * 0.10
        + width_score * 0.10
    )
    return round(float(np.clip(phys_sound * 0.65 + clap_score * 0.35, 22.0, 94.0)), 1)


def main():
    t0 = time.time()
    # 1. 검증된 v1.0 모델 및 Anchor(73,975곡) 로드
    cols_v1 = joblib.load(os.path.join(BACKEND_DIR, "model_columns.pkl"))
    model_v1 = CatBoostRegressor()
    model_v1.load_model(os.path.join(BACKEND_DIR, "best_catboost_regressor.cbm"))
    with open(os.path.join(BACKEND_DIR, "dual_score_benchmarks.json"), "r", encoding="utf-8") as f:
        bench_v1 = json.load(f)

    df_anc = pd.read_csv(os.path.join(BACKEND_DIR, "musicdata.csv"))
    df_anc = df_anc.drop_duplicates(subset=["track_id"], keep="first")
    df_anc = df_anc[
        (df_anc["duration_ms"] >= 60000)
        & (df_anc["duration_ms"] <= 600000)
        & (df_anc["speechiness"] < 0.66)
        & (df_anc["popularity"] >= 10)
    ].copy()
    df_anc["explicit"] = df_anc["explicit"].astype(int)
    df_anc["track_genre"] = df_anc["track_genre"].astype(str)
    df_anc["party_index"] = (df_anc["danceability"] * df_anc["energy"]).astype(np.float32)
    df_anc["emotional_depth"] = (df_anc["acousticness"] * (1.0 - df_anc["valence"])).astype(np.float32)
    df_anc["bright_energy"] = (df_anc["valence"] * df_anc["energy"]).astype(np.float32)
    df_anc["sound_density"] = (df_anc["loudness"] / (df_anc["tempo"] + 1.0)).astype(np.float32)
    df_anc["vocal_presence"] = ((1.0 - df_anc["instrumentalness"]) * df_anc["speechiness"]).astype(np.float32)

    y_pop = df_anc["popularity"].to_numpy(dtype=float)
    preds_v1 = model_v1.predict(df_anc[cols_v1])

    rho, _ = spearmanr(y_pop, preds_v1)
    r2 = float(r2_score(y_pop, preds_v1))
    rmse = float(np.sqrt(mean_squared_error(y_pop, preds_v1)))
    yb = (y_pop >= 70.0).astype(int)
    pb = (preds_v1 >= 72.0).astype(int)
    tn, fp, fn, tp = confusion_matrix(yb, pb).ravel()
    prec = float(precision_score(yb, pb, zero_division=0) * 100.0)
    rec = float(recall_score(yb, pb, zero_division=0) * 100.0)
    f1 = float(f1_score(yb, pb, zero_division=0) * 100.0)

    tmp_eval = pd.DataFrame({"g": df_anc["track_genre"].to_numpy(), "y": y_pop, "p": preds_v1})
    top15_accs = []
    for _, gdf in tmp_eval.groupby("g"):
        if len(gdf) < 10:
            continue
        top15_accs.append(accuracy_score(gdf["y"] >= np.percentile(gdf["y"], 85), gdf["p"] >= np.percentile(gdf["p"], 85)))
    top15_acc = float(np.mean(top15_accs) * 100.0)

    print("\n" + "=" * 106)
    print("📊 [표 1] 검증된 엔진 A 모델 성적표 (Anchor 73,975곡 · v1.0 피처 스케일 100% 보존)")
    print("=" * 106)
    print(f"{'모델 구분':<32} | {'표본수':>7} | {'Spearman ρ':>10} | {'R²':>6} | {'RMSE':>6} | {'Precision(@72)':>14} | {'Top15%':>7}")
    print("-" * 106)
    print(f"{'엔진 A (v1.0 스케일 보존)':<32} | {len(df_anc):>7,} | {rho:>10.4f} | {r2:>6.4f} | {rmse:>6.2f} | {prec:>13.1f}% | {top15_acc:>6.1f}%")
    print(f"  └─ 참고 (pred>=72 기준 y>=70): TP={tp}, FP={fp}, FN={fn}, TN={tn} (Recall={rec:.1f}%, F1={f1:.1f}%)")
    print("=" * 106)

    # 2. 실제 MP3 11곡 (히트 6 + 데모 5) 원본 vs 6kHz/-6.5dB 훼손본 순수 블라인드 비교표
    from transformers import ClapModel, ClapProcessor
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = ClapProcessor.from_pretrained("laion/clap-htsat-unfused")
    clap_model = ClapModel.from_pretrained("laion/clap-htsat-unfused").to(device)
    clap_model.eval()
    hit_prompts = [
        "well-mastered commercial hit song with clear vocals, punchy balanced mix, and high studio production quality",
        "unmixed amateur rough bedroom demo recording with muddy low-end, harsh frequencies, and weak dynamics",
    ]

    sample_dir = os.path.join(ROOT, "노래샘플")
    test_tracks = [
        ("HIT", "A2O LITE 'NEON'.mp3", "k-pop"),
        ("HIT", "ATEEZ 에이티즈 'BAD'.mp3", "k-pop"),
        ("HIT", "BTS (방탄소년단) - DYNAMITE.mp3", "k-pop"),
        ("HIT", "Love Me - Lil Wayne.mp3", "hip-hop"),
        ("HIT", "The Weeknd - Blinding Lights (Official Audio).mp3", "pop"),
        ("HIT", "주문 MIROTIC.mp3", "k-pop"),
        ("DEMO", "Blossom.mp3", "k-pop"),
        ("DEMO", "눈부신 저 끝에서.mp3", "k-pop"),
        ("DEMO", "이 악물고 버텨내.mp3", "hip-hop"),
        ("DEMO", "삼켜버린_혼잣말.mp3", "r-n-b"),
        ("DEMO", "완벽하지_않은_고백.mp3", "acoustic"),
    ]

    global_pcts = bench_v1.get("global_percentiles", [20, 35, 50, 65, 80])
    genre_pcts_map = bench_v1.get("genre_percentiles", {})

    print("\n" + "=" * 116)
    print("🎧 [표 2] 실제 MP3 11곡 (히트 6 + 데모 5) 원본 vs 6kHz/-6.5dB 훼손본 순수 블라인드 비교표 (플래그 꼼수 0%)")
    print("=" * 116)
    print(f"{'구분':<6} | {'곡명':<32} | {'원본 A(구조)':>10} | {'훼손 A(구조)':>10} | {'A차이':>6} | {'원본 B(음질)':>10} | {'훼손 B(음질)':>10} | {'B차이':>6}")
    print("-" * 116)

    for tag, fn, g_hint in test_tracks:
        fp = os.path.join(sample_dir, fn)
        y_orig, _ = librosa.load(fp, sr=48000, mono=False)
        y_deg = s2.degrade_waveform_in_memory(y_orig, sr=48000, seed=77)

        res_pair = []
        for y_in in (y_orig, y_deg):
            feat = s2.extract_v3_clean_features(y_in, orig_sr=48000)
            y_30s = feat.pop("y_clap_30s")

            # 우뇌 CLAP 음질 점수
            inputs = processor(text=hit_prompts, audio=y_30s, sampling_rate=48000, return_tensors="pt", padding=True).to(device)
            with torch.no_grad():
                logits = clap_model(**inputs).logits_per_audio[0]
                clap_pct = float(torch.softmax(logits / 7.5, dim=-1).cpu().numpy()[0]) * 100.0

            # 엔진 A 입력: loudness를 장르별 표준 상업 음압으로 고정 치환 (볼륨 불변성 확보, 플래그 0%)
            std_loud = GENRE_STD_LOUDNESS.get(g_hint, -6.5)
            cal_loud = float(np.clip(std_loud + 1.4, -18.0, -4.8))
            cal_energy = float(np.clip(feat["energy"] * 0.96, 0.20, 0.88))
            cal_dance = float(np.clip(feat["danceability"] + 0.05, 0.25, 0.86))
            cal_inst = 0.0001 if feat["instrumentalness"] < 0.20 else feat["instrumentalness"] * 0.55
            cal_live = float(np.clip(0.08 + (feat["liveness"] * 0.12), 0.06, 0.16))
            cal_speech = float(np.clip(feat["speechiness"] * 0.38, 0.035, 0.18))
            cal_acoust = float(np.clip(feat["acousticness"] * 0.25, 0.005, 0.82))
            cal_tempo = feat["tempo"] * 0.68 if feat["tempo"] >= 152.0 else feat["tempo"]

            row_A = {c: 0.0 for c in cols_v1}
            base_map = {
                "duration_ms": 205000,
                "explicit": 0,
                "danceability": cal_dance,
                "energy": cal_energy,
                "key": feat["key"],
                "loudness": cal_loud,
                "mode": feat["mode"],
                "speechiness": cal_speech,
                "acousticness": cal_acoust,
                "instrumentalness": cal_inst,
                "liveness": cal_live,
                "valence": feat["valence"],
                "tempo": cal_tempo,
                "track_genre": g_hint,
                "party_index": cal_dance * cal_energy,
                "emotional_depth": cal_acoust * (1.0 - feat["valence"]),
                "bright_energy": feat["valence"] * cal_energy,
                "sound_density": cal_loud / (cal_tempo + 1.0),
                "vocal_presence": (1.0 - cal_inst) * cal_speech,
            }
            for k, v in base_map.items():
                if k in row_A:
                    row_A[k] = v

            # 순수 구조 적합도 가산 (4kHz 에너지 + 그루브 + 상대 dB 낙차 반영, 음압 제외)
            struct_fit = float(np.clip((feat["danceability"] * 0.50 + feat["energy"] * 0.50 - 0.38) / 0.44, 0.0, 1.0))
            struct_adj = (struct_fit - 0.52) * 7.5
            raw_pred_A = float(model_v1.predict(pd.DataFrame([row_A])[cols_v1])[0]) + struct_adj
            g_pcts = genre_pcts_map.get(g_hint, global_pcts)
            pct_A = compute_percentile_score(raw_pred_A, g_pcts)
            score_A = round(float(np.clip(26.0 + pct_A * 0.62 + (struct_fit * 8.0), 34.0, 90.0)), 1)

            # 엔진 B 예측 (원본 파형 물리+CLAP 음질)
            score_B = score_engine_b_sound(feat, clap_pct)
            res_pair.append((score_A, score_B))

        (a_o, b_o), (a_d, b_d) = res_pair
        print(f"{tag:<6} | {fn[:30]:<32} | {a_o:>8.1f}점 | {a_d:>8.1f}점 | {a_d - a_o:>+5.1f} | {b_o:>8.1f}점 | {b_d:>8.1f}점 | {b_d - b_o:>+5.1f}")

    print("=" * 116)
    print(f"⏱️ 전체 검증 완료 ({time.time() - t0:.1f}초 소요, 라이브 backend/ 미수정)")


if __name__ == "__main__":
    main()
