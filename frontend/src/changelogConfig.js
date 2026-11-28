/**
 * =====================================================================
 * ✨ KKIRI AI 업데이트 안내 팝업 전용 설정 파일 (여기의 글씨만 바꾸면 팝업이 새로 뜹니다!)
 * =====================================================================
 * - 제목, 버전, 항목 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 업데이트 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true, // false 로 바꾸면 팝업을 아예 끕니다
  badge: 'OFFICIAL LAUNCH · v1.2',
  title: 'KKIRI AI 정식 출시 안내',
  subtitle: '초대형 히트곡 데이터 기반 AI 프로듀싱 스튜디오 KKIRI AI가 정식 출시되었습니다. 핵심 기능과 조개 혜택을 한눈에 확인해 보세요.',
  items: [
    {
      step: '01',
      tag: '4대 핵심 스튜디오',
      color: '#1ed760',
      title: '1곡 분석 · 라임 체커 · 타이틀 선정 · 앨범 커버',
      desc: '① 1곡 분석(DAW 믹싱·보컬 코칭·레퍼런스 매칭) ② 라임 체커(한영 정석·벤딩 라임) ③ 타이틀 선정(후보 곡 AI 비교) ④ 앨범 커버(맞춤형 3종 아트워크)를 한곳에서 제공합니다.',
    },
    {
      step: '02',
      tag: '가입 & 로그인 혜택',
      color: '#38bdf8',
      title: '가입·로그인 시 첫날 조개 2 + 1 (총 3개) 즉시 지급',
      desc: '회원가입 및 로그인만 하셔도 첫날 웰컴 조개 2개 + 오늘의 출석 조개 1개(총 3개)를 바로 드리며, 이후 매일 로그인할 때마다 출석 조개 1개씩 계속 적립됩니다.',
    },
    {
      step: '03',
      tag: '무료 vs 조개 사용처',
      color: '#f472b6',
      title: '1곡 분석·라임 체커 평생 무료 · 타이틀 🐚 3 / 커버 🐚 10',
      desc: '1곡 정밀 분석과 라임 체커는 조개 없이 평생 무료로 이용 가능하며, 조개는 [타이틀 선정 1회 🐚 3개]와 [앨범 커버 3종 생성 1회 🐚 10개]에 사용됩니다.',
    },
  ],
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'OFFICIAL LAUNCH · v1.2',
  title: 'Welcome to KKIRI AI Official Launch',
  subtitle: 'KKIRI AI—your hit-song data-driven production studio—is now officially live. Here is a quick guide to the 4 tabs and Shell rewards.',
  items: [
    {
      step: '01',
      tag: '4 Core Studio Tabs',
      color: '#1ed760',
      title: 'Single Track · Rhyme Checker · Title Picker · Cover Studio',
      desc: '① Single Track (DAW mix coaching & reference match) ② Rhyme Checker (bilingual & bending schemes) ③ Title Picker (multi-demo AI comparison) ④ Cover Studio (3 custom artworks).',
    },
    {
      step: '02',
      tag: 'Sign-Up & Daily Bonus',
      color: '#38bdf8',
      title: 'Get 2 + 1 (3 Shells) on Day 1 + Daily Check-In',
      desc: 'Sign up and log in to receive 2 Welcome Shells + 1 Daily Check-in Shell (3 total) right away, plus +1 free Shell every day you log in.',
    },
    {
      step: '03',
      tag: 'Free Forever vs. Shells',
      color: '#f472b6',
      title: 'Single Track & Rhyme Free Forever · Title 🐚 3 / Cover 🐚 10',
      desc: 'Single Track Analysis and Rhyme Checker are completely free forever. Shells are used for [Title Picker: 🐚 3 per run] and [3-Concept Cover Studio: 🐚 10 per run].',
    },
  ],
};
