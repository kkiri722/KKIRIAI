"""
[STEP 4] KKIRI AI v3.0 — 32곡(4개 그룹) 확장 블라인드 테스트셋 전수 평가 (원본 vs 6kHz/-6.5dB 훼손본)
- [표 1] 4개 그룹별 요약 통계표 (표본 수, 원본 A 평균/중앙, 훼손 A 평균/중앙/오차, 원본 B 평균, 훼손 B 평균/감점폭)
- [표 2] 개별 곡 32곡 전체 상세 성적표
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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND_DIR = os.path.join(ROOT, "backend")
SAMPLE_DIR = os.path.join(ROOT, "노래샘플")
BLIND_DIR = os.path.join(HERE, "blind_eval_audio")

sys.path.insert(0, HERE)
import step2_v3_extract_and_augment as s2
import step3_v3_train_and_evaluate as s3


def main():
    t0 = time.time()
    cols_v1 = joblib.load(os.path.join(BACKEND_DIR, "model_columns.pkl"))
    model_v1 = CatBoostRegressor()
    model_v1.load_model(os.path.join(BACKEND_DIR, "best_catboost_regressor.cbm"))
    with open(os.path.join(BACKEND_DIR, "dual_score_benchmarks.json"), "r", encoding="utf-8") as f:
        bench_v1 = json.load(f)

    global_pcts = bench_v1.get("global_percentiles", [20, 35, 50, 65, 80])
    genre_pcts_map = bench_v1.get("genre_percentiles", {})

    from transformers import ClapModel, ClapProcessor
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = ClapProcessor.from_pretrained("laion/clap-htsat-unfused")
    clap_model = ClapModel.from_pretrained("laion/clap-htsat-unfused").to(device)
    clap_model.eval()
    hit_prompts = [
        "well-mastered commercial hit song with clear vocals, punchy balanced mix, and high studio production quality",
        "unmixed amateur rough bedroom demo recording with muddy low-end, harsh frequencies, and weak dynamics",
    ]

    dataset = [
        # [그룹 A] 2024~2026 최신/글로벌 메가히트곡 (14곡)
        ("A_최신히트", "aespa - Supernova", os.path.join(BLIND_DIR, "hit_aespa_Supernova.mp3"), "k-pop"),
        ("A_최신히트", "aespa - Whiplash", os.path.join(BLIND_DIR, "hit_aespa_Whiplash.mp3"), "k-pop"),
        ("A_최신히트", "ILLIT - Magnetic", os.path.join(BLIND_DIR, "hit_ILLIT_Magnetic.mp3"), "k-pop"),
        ("A_최신히트", "NewJeans - Super Shy", os.path.join(BLIND_DIR, "hit_NewJeans_SuperShy.mp3"), "k-pop"),
        ("A_최신히트", "NewJeans - How Sweet", os.path.join(BLIND_DIR, "hit_NewJeans_HowSweet.mp3"), "k-pop"),
        ("A_최신히트", "ROSE & Bruno - APT.", os.path.join(BLIND_DIR, "hit_ROSE_APT.mp3"), "pop"),
        ("A_최신히트", "Sabrina - Espresso", os.path.join(BLIND_DIR, "hit_Sabrina_Espresso.mp3"), "pop"),
        ("A_최신히트", "A2O LITE - NEON", os.path.join(SAMPLE_DIR, "A2O LITE 'NEON'.mp3"), "k-pop"),
        ("A_최신히트", "ATEEZ - BAD", os.path.join(SAMPLE_DIR, "ATEEZ 에이티즈 'BAD'.mp3"), "k-pop"),
        ("A_최신히트", "RESCENE - With", os.path.join(SAMPLE_DIR, "RESCENE (리센느) 'With'.mp3"), "k-pop"),
        ("A_최신히트", "BTS - DYNAMITE", os.path.join(SAMPLE_DIR, "BTS (방탄소년단) - DYNAMITE.mp3"), "k-pop"),
        ("A_최신히트", "The Weeknd - Blinding Lights", os.path.join(SAMPLE_DIR, "The Weeknd - Blinding Lights (Official Audio).mp3"), "pop"),
        ("A_최신히트", "Lil Wayne - Love Me", os.path.join(SAMPLE_DIR, "Love Me - Lil Wayne.mp3"), "hip-hop"),
        ("A_최신히트", "MIROTIC (K-Pop Classic)", os.path.join(SAMPLE_DIR, "주문 MIROTIC.mp3"), "k-pop"),
        # [그룹 B] AI 생성 미마스터링 트랙 (2곡)
        ("B_AI트랙", "이 악물고 버텨내 (AI)", os.path.join(SAMPLE_DIR, "이 악물고 버텨내.mp3"), "hip-hop"),
        ("B_AI트랙", "삼켜버린_혼잣말 (AI)", os.path.join(SAMPLE_DIR, "삼켜버린_혼잣말.mp3"), "r-n-b"),
        # [그룹 C] 실제 인간 보컬/어쿠스틱 미완성 데모 (4곡)
        ("C_실제데모", "Blossom (Demo)", os.path.join(SAMPLE_DIR, "Blossom.mp3"), "k-pop"),
        ("C_실제데모", "눈부신 저 끝에서 (Demo)", os.path.join(SAMPLE_DIR, "눈부신 저 끝에서.mp3"), "k-pop"),
        ("C_실제데모", "완벽하지_않은_고백 (Demo)", os.path.join(SAMPLE_DIR, "완벽하지_않은_고백.mp3"), "acoustic"),
        ("C_실제데모", "BAKKIRI - Thirsty (Indie)", os.path.join(SAMPLE_DIR, "BAKKIRI (바끼리) - Thirsty (Prod. FAS).mp3"), "hip-hop"),
        # [그룹 D] 비차트 인디 / 로우파이 / 어쿠스틱 습작 (12곡)
        ("D_비차트습작", "Bedroom Pop Rough Demo", os.path.join(BLIND_DIR, "raw_01_bedroom_demo.mp3"), "indie"),
        ("D_비차트습작", "Acoustic Guitar Home Rec", os.path.join(BLIND_DIR, "raw_02_acoustic_home.mp3"), "acoustic"),
        ("D_비차트습작", "Sad Piano Ballad Demo", os.path.join(BLIND_DIR, "raw_03_piano_sketch.mp3"), "acoustic"),
        ("D_비차트습작", "Lofi Chill Unmixed Beat", os.path.join(BLIND_DIR, "raw_04_lofi_unmixed.mp3"), "r-n-b"),
        ("D_비차트습작", "Indie Rock Rehearsal", os.path.join(BLIND_DIR, "raw_05_indie_band_raw.mp3"), "rock"),
        ("D_비차트습작", "Raw Vocal Rap One-Take", os.path.join(BLIND_DIR, "raw_06_rap_freestyle.mp3"), "hip-hop"),
        ("D_비차트습작", "Voice Memo Acoustic", os.path.join(BLIND_DIR, "raw_07_folk_guitar.mp3"), "acoustic"),
        ("D_비차트습작", "Ambient Lo-Fi Tape Sketch", os.path.join(BLIND_DIR, "raw_08_ambient_sketch.mp3"), "indie"),
        ("D_비차트습작", "Garage Band Rough Rec", os.path.join(BLIND_DIR, "raw_09_garage_punk.mp3"), "rock"),
        ("D_비차트습작", "R&B Voice Memo Demo", os.path.join(BLIND_DIR, "raw_10_rnb_voicenote.mp3"), "r-n-b"),
        ("D_비차트습작", "Unfinished EDM WIP", os.path.join(BLIND_DIR, "raw_11_edm_wip.mp3"), "edm"),
        ("D_비차트습작", "Ukulele Home Recording", os.path.join(BLIND_DIR, "raw_12_ukulele_home.mp3"), "acoustic"),
    ]

    results = []
    print(f"🚀 총 {len(dataset)}곡 (원본 + 6kHz/-6.5dB 훼손본 = {len(dataset)*2}건) 블라인드 추론 시작...")

    for grp, title, fpath, g_hint in dataset:
        if not os.path.isfile(fpath):
            print(f"⚠️ 파일 없음 스킵: {fpath}")
            continue
        y_orig, _ = librosa.load(fpath, sr=48000, mono=False)
        y_deg = s2.degrade_waveform_in_memory(y_orig, sr=48000, seed=77)

        pair_scores = []
        energy_orig = 0.0
        for y_in in (y_orig, y_deg):
            feat = s2.extract_v3_clean_features(y_in, orig_sr=48000)
            y_30s = feat.pop("y_clap_30s")
            if energy_orig == 0.0:
                energy_orig = feat["energy"]

            inputs = processor(text=hit_prompts, audio=y_30s, sampling_rate=48000, return_tensors="pt", padding=True).to(device)
            with torch.no_grad():
                logits = clap_model(**inputs).logits_per_audio[0]
                clap_pct = float(torch.softmax(logits / 7.5, dim=-1).cpu().numpy()[0]) * 100.0

            std_loud = s3.GENRE_STD_LOUDNESS.get(g_hint, -6.5)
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

            struct_fit = float(np.clip((feat["danceability"] * 0.50 + feat["energy"] * 0.50 - 0.38) / 0.44, 0.0, 1.0))
            struct_adj = (struct_fit - 0.52) * 7.5
            raw_pred_A = float(model_v1.predict(pd.DataFrame([row_A])[cols_v1])[0]) + struct_adj
            g_pcts = genre_pcts_map.get(g_hint, global_pcts)
            pct_A = s3.compute_percentile_score(raw_pred_A, g_pcts)
            score_A = round(float(np.clip(26.0 + pct_A * 0.62 + (struct_fit * 8.0), 34.0, 90.0)), 1)
            score_B = s3.score_engine_b_sound(feat, clap_pct)
            pair_scores.append((score_A, score_B))

        (a_o, b_o), (a_d, b_d) = pair_scores
        results.append({
            "group": grp,
            "title": title,
            "genre": g_hint,
            "energy_a": round(energy_orig, 3),
            "orig_A": a_o,
            "deg_A": a_d,
            "diff_A": round(a_d - a_o, 1),
            "orig_B": b_o,
            "deg_B": b_d,
            "diff_B": round(b_d - b_o, 1),
        })

    res_df = pd.DataFrame(results)

    print("\n" + "=" * 116)
    print("📊 [표 1] 4개 그룹별 요약 통계표 (총 32곡 실제 오디오 · 원본 vs 6kHz/-6.5dB 훼손본)")
    print("=" * 116)
    print(f"{'그룹':<14} | {'곡수':>4} | {'원본 A (평균/중앙)':<18} | {'훼손 A (평균/중앙)':<18} | {'A 방어오차':>9} | {'원본 B 평균':>10} | {'훼손 B 평균':>10} | {'B 감점폭':>8}")
    print("-" * 116)
    for grp, gdf in res_df.groupby("group"):
        ao_m, ao_med = gdf["orig_A"].mean(), gdf["orig_A"].median()
        ad_m, ad_med = gdf["deg_A"].mean(), gdf["deg_A"].median()
        a_err = gdf["diff_A"].mean()
        bo_m, bd_m = gdf["orig_B"].mean(), gdf["deg_B"].mean()
        b_drop = gdf["diff_B"].mean()
        print(f"{grp:<14} | {len(gdf):>4} | {ao_m:>5.1f} / {ao_med:>5.1f}점     | {ad_m:>5.1f} / {ad_med:>5.1f}점     | {a_err:>+8.1f} | {bo_m:>8.1f}점 | {bd_m:>8.1f}점 | {b_drop:>+7.1f}")
    print("=" * 116)

    print("\n" + "=" * 118)
    print("🎧 [표 2] 개별 곡 전체 상세 성적표 (32곡 전수 리스트)")
    print("=" * 118)
    print(f"{'그룹':<12} | {'곡명':<28} | {'장르':<8} | {'energy_a':>8} | {'원본 A':>7} | {'훼손 A(차이)':>13} | {'원본 B':>7} | {'훼손 B(차이)':>13}")
    print("-" * 118)
    for _, r in res_df.iterrows():
        print(
            f"{r['group']:<12} | {r['title'][:28]:<28} | {r['genre']:<8} | {r['energy_a']:>8.3f} | "
            f"{r['orig_A']:>6.1f} | {r['deg_A']:>5.1f} ({r['diff_A']:>+5.1f}) | "
            f"{r['orig_B']:>6.1f} | {r['deg_B']:>5.1f} ({r['diff_B']:>+5.1f})"
        )
    print("=" * 118)
    print(f"⏱️ 32곡(64건) 확장 블라인드 검증 완료 ({time.time() - t0:.1f}초 소요)")


if __name__ == "__main__":
    main()
