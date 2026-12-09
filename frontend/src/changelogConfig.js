/**
 * =====================================================================
 * ✨ KKIRI AI 정식 출시 & 앱 소개/새소식 설정 파일
 * =====================================================================
 * - 제목, 버전, 항목, 정보란 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 안내 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true, // false 로 바꾸면 팝업을 아예 끕니다
  badge: 'GRAND OPEN · v1.5',
  title: 'KKIRI AI 정식 출시 안내',
  subtitle:
    '데모 음원 진단부터 DAW 믹싱 처방, AI 마스터링, 타이틀곡 선정, 앨범 커버·라임까지 한곳에서 끝내는 AI 사운드 스튜디오입니다.',
  items: [
    {
      step: '01',
      tag: '1곡 분석 & Deep Coach',
      color: '#1ed760',
      title: '내 곡 정밀 진단 & 1:1 DAW 믹싱 처방',
      desc: '음원을 올리면 음압·피크·보컬 선명도·15초 훅 구간을 무료로 계측하고, Deep Coach(🐚 3개)가 초(0:00) 단위 믹싱 세팅까지 짚어줍니다.',
      details: [
        '1곡 기본 분석 · 스튜디오 음향 계측 · AI 사운드 닥터 1줄 요약은 무료 이용',
        'Deep Coach(🐚 3개): 실제 구간 청음 후 Logic·Ableton·FL·Cubase·무료 플러그인 맞춤 처방',
        '분석 결과는 공유용 PNG 리포트 카드로 즉시 저장 가능',
      ],
    },
    {
      step: '02',
      tag: 'AI 마스터링 · 30초 무료 비교',
      color: '#38bdf8',
      title: '30초 무료 A/B 비교, 원클릭 AI 마스터링',
      desc: '밸런스·펀치·선명 3가지 톤으로 30초 미리듣기를 무제한 비교하고, 마음에 들 때만 풀버전 MP3(🐚 3개)·WAV(🐚 5개)로 저장하세요.',
      details: [
        '30초 하이라이트 Before/After 실시간 A/B 비교는 무제한 무료',
        '모든 출력에 스트리밍 클리핑 방지 -1.0 dBTP 정밀 리미터 적용',
        'MP3 320k (🐚 3개) · 무손실 WAV (🐚 5개) 중 원하는 포맷 선택 저장',
      ],
    },
    {
      step: '03',
      tag: '커버 · 타이틀 · 라임',
      color: '#f472b6',
      title: '곡 분위기로 앨범 커버 3종 + 타이틀 선정 & 라임',
      desc: '분석한 곡 무드와 차트 색감을 반영해 3000px 자켓 3종(🐚 15개)을 제작하고, 후보곡 10곡 타이틀 비교(🐚 5개)와 한·영 라임(무료)도 바로 쓸 수 있습니다.',
      details: [
        'AI 앨범 커버(🐚 15개): 결과 화면에서 깨짐 없는 3000px 폰트·필름 마감·9:16 릴스형 실시간 편집',
        '타이틀곡 선정(🐚 5개): 2~10곡 동시 비교로 4대 전략별 1위 곡과 추천 트랙 순서 제시',
        '한·영 라임 체커(무료): 최대 16마디 운율 하이라이트 및 ? 빈칸 단어 추천',
      ],
    },
  ],
  info: {
    heading: '스튜디오 기본 정보',
    rows: [
      {
        label: '🎁 런칭 무료 혜택',
        text: '가입 웰컴 조개 4개 + 첫 1곡 분석 시 6개 = 총 조개 10개 무료 (이후 매일 1곡 분석 시 +1개)',
      },
      {
        label: '🔒 미발매 음원 보안',
        text: '업로드한 오디오는 분석·마스터링 직후 서버에서 즉시 영구 삭제(Zero-Retention)되며 외부 공개·학습에 쓰이지 않습니다.',
      },
      {
        label: '📁 지원 포맷 & 문의',
        text: '25MB 이하 MP3·WAV·M4A·FLAC 지원 · 이용 가이드·FAQ·1:1 문의는 우측 상단 [마이페이지]에서 확인',
      },
    ],
  },
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'GRAND OPEN · v1.5',
  title: 'Welcome to KKIRI AI Studio',
  subtitle:
    'Your all-in-one AI sound studio — from track diagnostics & DAW mixing coach to AI mastering, title picking, cover art & rhymes.',
  items: [
    {
      step: '01',
      tag: 'Track Analysis & Deep Coach',
      color: '#1ed760',
      title: 'Studio Diagnostics & 1:1 DAW Mixing Coach',
      desc: 'Measure LUFS, True Peak, vocal clarity, and 15s viral hooks for free, then unlock Deep Coach (3 🐚) for timestamped DAW knob prescriptions.',
      details: [
        'Single Track Scoring, Studio Pro Metering & 1-line AI Sound Doctor takeaways are always free',
        'Deep Coach (3 🐚): Audio audition & knob-level fixes tailored to Logic, Ableton, FL, Cubase & free plugins',
        'Export shareable PNG Report Cards directly from your analysis view',
      ],
    },
    {
      step: '02',
      tag: 'AI Mastering · Free 30s Preview',
      color: '#38bdf8',
      title: 'One-Click AI Mastering with 30s A/B Preview',
      desc: 'Compare 30-second Before/After previews across Balanced, Punch, and Bright tones for free, and export MP3 (3 🐚) or WAV (5 🐚) only when ready.',
      details: [
        'Unlimited free 30-second highlight Before/After A/B auditioning',
        'Every master applies a streaming-safe -1.0 dBTP True-Peak limiter',
        'Choose full-track 320kbps MP3 (3 🐚) or lossless 48kHz WAV (5 🐚) export',
      ],
    },
    {
      step: '03',
      tag: 'Cover · Title · Rhyme',
      color: '#f472b6',
      title: 'Cover Art Studio, Title Picker & Rhyme Map',
      desc: 'Generate 3 custom 3000px covers (15 🐚) matched to your track vibe, rank up to 10 demos for title track (5 🐚), and polish lyrics for free.',
      details: [
        'AI Cover Studio (15 🐚): Live 3000px lossless typography, analog film finishing & 9:16 Reels export',
        'Title Picker (5 🐚): Rank 2–10 tracks across 4 commercial strategies with recommended track order',
        'Rhyme Checker (Free): Bilingual 16-bar rhyme mapping & "?" blank word suggestions',
      ],
    },
  ],
  info: {
    heading: 'Studio Information',
    rows: [
      {
        label: '🎁 Launch Bonus',
        text: '4 Welcome Shells + 6 bonus Shells on your 1st track analysis = 10 Shells total (+1 daily thereafter)',
      },
      {
        label: '🔒 Audio Security',
        text: 'Uploaded demos are permanently deleted from servers immediately after processing (Zero-Retention) and never used for AI training.',
      },
      {
        label: '📁 Formats & Support',
        text: 'Supports MP3, WAV, M4A, FLAC up to 25MB · Full Studio Guide, FAQ & 1:1 Support available in top-right [My Page]',
      },
    ],
  },
};
