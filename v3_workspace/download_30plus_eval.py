"""
v3.0 확장 블라인드 테스트셋(30곡+) 다운로드 스크립트 (v3_workspace/blind_eval_audio/)
- 그룹 A: 2024~2026 최신 트렌드 메가히트곡 (yt-dlp 오디오 추출)
- 그룹 D: 비차트 인디 / 로우파이 / 어쿠스틱 습작 오디오 (10곡+)
"""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "blind_eval_audio")
os.makedirs(OUT_DIR, exist_ok=True)

# (그룹, 파일명, 장르힌트, 유튜브 검색 쿼리)
TARGETS = [
    # 그룹 A: 2024~2026 최신 메가히트곡 (7곡 추가 -> 로컬 5곡과 합쳐 총 12곡)
    ("A_HIT", "hit_aespa_Supernova.mp3", "k-pop", "ytsearch1:aespa Supernova official audio"),
    ("A_HIT", "hit_aespa_Whiplash.mp3", "k-pop", "ytsearch1:aespa Whiplash official audio"),
    ("A_HIT", "hit_ILLIT_Magnetic.mp3", "k-pop", "ytsearch1:ILLIT Magnetic official audio"),
    ("A_HIT", "hit_NewJeans_SuperShy.mp3", "k-pop", "ytsearch1:NewJeans Super Shy official audio"),
    ("A_HIT", "hit_NewJeans_HowSweet.mp3", "k-pop", "ytsearch1:NewJeans How Sweet official audio"),
    ("A_HIT", "hit_ROSE_APT.mp3", "pop", "ytsearch1:ROSE Bruno Mars APT official audio"),
    ("A_HIT", "hit_Sabrina_Espresso.mp3", "pop", "ytsearch1:Sabrina Carpenter Espresso official audio"),
    # 그룹 D: 비차트 인디 / 로우파이 / 어쿠스틱 습작 (12곡)
    ("D_RAW", "raw_01_bedroom_demo.mp3", "indie", "ytsearch1:bedroom pop rough demo original song"),
    ("D_RAW", "raw_02_acoustic_home.mp3", "acoustic", "ytsearch1:acoustic guitar original song home recording"),
    ("D_RAW", "raw_03_piano_sketch.mp3", "acoustic", "ytsearch1:sad piano ballad original song demo"),
    ("D_RAW", "raw_04_lofi_unmixed.mp3", "r-n-b", "ytsearch1:lofi chill beat type beat unmixed"),
    ("D_RAW", "raw_05_indie_band_raw.mp3", "rock", "ytsearch1:indie rock rehearsal demo original"),
    ("D_RAW", "raw_06_rap_freestyle.mp3", "hip-hop", "ytsearch1:raw vocal rap demo one take microphone"),
    ("D_RAW", "raw_07_folk_guitar.mp3", "acoustic", "ytsearch1:singer songwriter voice memo demo acoustic"),
    ("D_RAW", "raw_08_ambient_sketch.mp3", "indie", "ytsearch1:ambient lo-fi sketch tape recording"),
    ("D_RAW", "raw_09_garage_punk.mp3", "rock", "ytsearch1:garage band practice rough recording"),
    ("D_RAW", "raw_10_rnb_voicenote.mp3", "r-n-b", "ytsearch1:rnb singing voice memo demo"),
    ("D_RAW", "raw_11_edm_wip.mp3", "edm", "ytsearch1:unfinished edm project wip screen recording"),
    ("D_RAW", "raw_12_ukulele_home.mp3", "acoustic", "ytsearch1:ukulele original song home recording"),
]


def main():
    for grp, fname, genre, query in TARGETS:
        out_path = os.path.join(OUT_DIR, fname)
        if os.path.isfile(out_path) and os.path.getsize(out_path) > 50000:
            print(f"⏩ [이미 존재] {fname}")
            continue
        print(f"⬇️ [{grp}] 다운로드 중: {fname} ...")
        cmd = [
            r"c:\Users\yhns\Desktop\hitsong\.venv\Scripts\yt-dlp.exe",
            "--no-playlist",
            "--js-runtimes", "node",
            "-x",
            "--audio-format", "mp3",
            "--audio-quality", "128K",
            "-o", out_path.replace(".mp3", ".%(ext)s"),
            query,
        ]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if os.path.isfile(out_path):
                print(f"   ✅ 완료 ({os.path.getsize(out_path)//1024} KB)")
            else:
                print(f"   ⚠️ 실패: {r.stderr[:120]}")
        except Exception as e:
            print(f"   ⚠️ 예외: {e}")


if __name__ == "__main__":
    main()
