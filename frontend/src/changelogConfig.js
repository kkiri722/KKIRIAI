/**
 * =====================================================================
 * ✨ KKIRI AI 정식 출시 축하 & 앱 소개 설정 파일
 * =====================================================================
 * - 제목, 버전, 항목, 정보란 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 안내 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true,
  badge: 'GRAND OPEN · 정식 출시',
  title: '🎉 KKIRI AI 정식 출시를 축하합니다!',
  subtitle:
    '데모 음원 진단부터 DAW 믹싱 처방, AI 마스터링, 타이틀 선정, 앨범 커버·라임까지 한곳에서 무료로 완성하는 AI 사운드 스튜디오입니다.',
  items: [
    {
      step: '01',
      tag: '1곡 분석 & Deep Coach',
      color: '#1ed760',
      title: '내 곡 정밀 진단 & 초 단위 DAW 믹싱 처방',
      desc: '음원을 올리면 음압·피크·보컬 선명도·15초 훅 구간을 정밀 계측하고, Deep Coach가 실제 구간을 청음해 DAW 맞춤 노브 세팅까지 짚어줍니다.',
      details: [
        '1곡 기본 분석(일 10회) · 스튜디오 음향 계측 · AI 사운드 닥터 1줄 처방 무료 제공',
        'Deep Coach(일 1회 무료 · 추가 미션 조개): Logic·Ableton·FL·Cubase·무료 플러그인 맞춤 처방',
        '분석 결과는 공유용 PNG 리포트 카드로 즉시 저장 가능',
      ],
    },
    {
      step: '02',
      tag: 'AI 마스터링 · 30초 무료 비교',
      color: '#38bdf8',
      title: '30초 무료 A/B 비교, 원클릭 AI 마스터링',
      desc: '밸런스·펀치·선명 3가지 톤과 장르별 맞춤 프로파일로 30초 미리듣기를 무제한 비교하고, 마음에 들 때 풀버전 MP3·WAV로 저장하세요.',
      details: [
        '30초 하이라이트 Before/After 실시간 A/B 비교 무제한 무료',
        '유통사 기준 클리핑 방지(-1.0 dBTP) 리미터 적용 · MP3 320k / 24-bit WAV 지원',
        '일일 무료 패스(1일 1회 + 1곡 분석 시 +1회) 및 미션 조개로 무료 저장',
      ],
    },
    {
      step: '03',
      tag: '타이틀 선정 · 앨범 커버 · 라임',
      color: '#f472b6',
      title: '후보곡 타이틀 비교 · 3000px 커버 · 한영 라임까지',
      desc: '앨범 후보 2~10곡 비교로 타이틀곡을 고르고, 곡 무드에 맞춘 3000px 자켓 3종과 실시간 라임 체커까지 원스톱으로 작업할 수 있습니다.',
      details: [
        '타이틀곡 선정: 4대 상업 전략별 1위 곡과 추천 트랙 순서 제시',
        'AI 앨범 커버: 실시간 3000px 타이포·필름 마감·9:16 릴스형 편집 (미션 조개 이용)',
        '한·영 라임 체커: 최대 16마디 운율 하이라이트 및 빈칸 단어 추천 무제한 무료',
      ],
    },
  ],
  info: {
    heading: '스튜디오 안내 & 통합웹 연동',
    rows: [
      {
        label: '🐚 100% 무료 운영',
        text: '매일 자정(KST) 초기화되는 일일 무료 패스와 출석·미션 조개(최대 20개)로 모든 기능을 무료 이용할 수 있으며, 공식 통합웹(kkiriplug.com)과 계정이 실시간 연동됩니다.',
      },
      {
        label: '🔒 미발매 음원 보안',
        text: '업로드한 오디오는 분석·마스터링 직후 서버에서 즉시 영구 삭제(Zero-Retention)되며 외부 공개·학습에 쓰이지 않습니다.',
      },
      {
        label: '📁 지원 포맷 & 문의',
        text: '최대 6분 · 25MB 이하 MP3·WAV·M4A·FLAC 지원 · 가이드·FAQ·1:1 문의는 우측 상단 [마이페이지]에서 확인',
      },
    ],
  },
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'GRAND OPEN · LAUNCHED',
  title: '🎉 Welcome to KKIRI AI Studio!',
  subtitle:
    'Your all-in-one free AI sound studio — from track diagnostics & DAW mixing coach to AI mastering, title picking, cover art & rhymes.',
  items: [
    {
      step: '01',
      tag: 'Track Analysis & Deep Coach',
      color: '#1ed760',
      title: 'Studio Diagnostics & 1:1 DAW Mixing Coach',
      desc: 'Measure LUFS, True Peak, vocal clarity, and 15s viral hooks, and get timestamped DAW knob prescriptions tailored to your mix.',
      details: [
        'Single Track Scoring (10 free/day), Studio Pro Metering & 1-line AI Sound Doctor takeaways',
        'Deep Coach (1 free/day, extra via Mission Shells): Logic, Ableton, FL, Cubase & free plugin fixes',
        'Export shareable PNG Report Cards directly from your analysis view',
      ],
    },
    {
      step: '02',
      tag: 'AI Mastering · Free 30s Preview',
      color: '#38bdf8',
      title: 'One-Click AI Mastering with 30s A/B Preview',
      desc: 'Compare 30-second Before/After previews across Balanced, Punch, and Bright characters for free, then export full MP3 or WAV.',
      details: [
        'Unlimited free 30-second highlight Before/After A/B auditioning',
        'Streaming-safe -1.0 dBTP limiting with 320kbps MP3 or 24-bit WAV output',
        'Daily Free Pass (1/day + bonus via missions) and Mission Shells',
      ],
    },
    {
      step: '03',
      tag: 'Title · Cover · Rhyme',
      color: '#f472b6',
      title: 'Title Picker, 3000px Cover Studio & Rhyme Map',
      desc: 'Rank 2–10 album demos, craft custom 3000px album covers matched to your track vibe, and polish lyrics for free.',
      details: [
        'Title Picker: Rank 2–10 demos across 4 commercial strategies',
        'AI Cover Studio: Live 3000px lossless typography, film finishing & 9:16 Reels export',
        'Rhyme Checker (Unlimited Free): Bilingual 16-bar rhyme mapping & "?" word ideas',
      ],
    },
  ],
  info: {
    heading: 'Studio Info & Unified Web Sync',
    rows: [
      {
        label: '🐚 100% Free Studio',
        text: 'Daily Free Passes reset at 00:00 KST, and Mission Shells (up to 20 cap) sync live with our official unified web hub (kkiriplug.com).',
      },
      {
        label: '🔒 Audio Security',
        text: 'Uploaded demos are permanently deleted from servers immediately after processing (Zero-Retention) and never used for AI training.',
      },
      {
        label: '📁 Formats & Support',
        text: 'Supports MP3, WAV, M4A, FLAC up to 6 min / 25MB · Full Studio Guide, FAQ & 1:1 Support in top-right [My Page]',
      },
    ],
  },
};
