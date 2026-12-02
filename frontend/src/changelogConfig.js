/**
 * =====================================================================
 * ✨ KKIRI AI 업데이트 안내 팝업 전용 설정 파일 (여기의 글씨만 바꾸면 팝업이 새로 뜹니다!)
 * =====================================================================
 * - 제목, 버전, 항목 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 업데이트 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true, // false 로 바꾸면 팝업을 아예 끕니다
  badge: 'STUDIO UPDATE · v1.4',
  title: 'AI 마스터링 & Deep Coach 업데이트',
  subtitle: '',
  items: [
    {
      step: '01',
      tag: 'NEW · AI 마스터링',
      color: '#1ed760',
      title: '원클릭 AI 마스터링 (KKIRI MASTER)',
      desc: '음원을 올리면 30초 무료 Before·After로 변화를 먼저 듣고, 마음에 들 때만 풀버전 마스터를 저장할 수 있습니다.',
      details: [
        '밸런스·펀치·선명 3가지 질감과 부드럽게·표준·강하게 3단계 음압을 장르 편향 없이 조합',
        '모든 출력에 -1.0 dBTP 클리핑 안전 리미터 적용으로 유통사 음원 기준 충족',
        '30초 A/B 비교는 무제한 무료 · 마음에 들 때만 풀버전 MP3 320k / WAV 48kHz 저장 (조개 5개)',
      ],
    },
    {
      step: '02',
      tag: 'DEEP COACH · 🐚 3개',
      color: '#a78bfa',
      title: '더 정확하고 깊어진 1:1 정밀 코칭, Deep Coach',
      desc: '어디가 아쉬운지 초(0:00) 단위로 짚어주고, 내 DAW에서 바로 따라 할 수 있는 노브 세팅까지 처방합니다.',
      details: [
        '음압(LUFS)·트루 피크·위상·보컬 포켓 실측 정확도 강화 및 보컬/반주 트랙 자동 구분',
        '문제 구간을 클릭해 바로 들어보는 초(0:00) 단위 타임스탬프 노트와 보컬·편곡·훅 3축 청음',
        '범용 DSP부터 Logic·Ableton·FL·Cubase·무료 플러그인까지 우선순위별 실전 세팅 제공',
      ],
    },
  ],
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'STUDIO UPDATE · v1.4',
  title: 'AI Mastering & Deep Coach Update',
  subtitle: '',
  items: [
    {
      step: '01',
      tag: 'NEW · AI Mastering',
      color: '#1ed760',
      title: 'One-Click AI Mastering (KKIRI MASTER)',
      desc: 'Audition a free 30-second Before/After preview first, and save the full-length master only when you love the sound.',
      details: [
        'Combine 3 tonal characters (Balanced, Punch, Bright) × 3 loudness targets with zero genre bias',
        'True-Peak safe -1.0 dBTP limiter on every output, ready for streaming distribution',
        'Unlimited free 30s A/B previews — export full MP3 320k or 48kHz WAV only when ready (5 Shells)',
      ],
    },
    {
      step: '02',
      tag: 'DEEP COACH · 🐚 3',
      color: '#a78bfa',
      title: 'Sharper, Deeper 1:1 Mixing Diagnosis',
      desc: 'Pinpoints exact problem moments down to the second (0:00) and gives you concrete DAW knob settings to fix them.',
      details: [
        'Studio-standard LUFS, True Peak, phase, and vocal pocket metering with automatic vocal/instrumental detection',
        'Clickable 0:00 timestamp notes plus 3-axis Vocal, Arrangement, and Hook deep audit',
        'Priority knob-by-knob prescriptions across Universal DSP, Logic, Ableton, FL Studio, Cubase & free plugins',
      ],
    },
  ],
};
