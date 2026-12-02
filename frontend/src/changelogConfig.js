/**
 * =====================================================================
 * ✨ KKIRI AI 업데이트 안내 팝업 전용 설정 파일 (여기의 글씨만 바꾸면 팝업이 새로 뜹니다!)
 * =====================================================================
 * - 제목, 버전, 항목 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 업데이트 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true, // false 로 바꾸면 팝업을 아예 끕니다
  badge: 'STUDIO UPDATE · v1.3',
  title: '더 정확해진 사운드 진단 & Deep Coach 업데이트',
  subtitle: '음원 분석 정확도를 한층 끌어올리고, 막막하던 수정 지점을 명확하게 짚어주는 Deep Coach와 16마디 라임 기능을 더했습니다.',
  items: [
    {
      step: '01',
      tag: '정밀 사운드 진단 강화',
      color: '#1ed760',
      title: '스튜디오 표준 실측 기반 · 더 정확해진 무료 AI 사운드 닥터',
      desc: '음압(LUFS)·트루 피크·스테레오 위상·보컬 포켓 등 핵심 사운드 지표를 스튜디오 표준 기준으로 정교하게 진단합니다. 보컬 트랙과 반주(Instrumental) 트랙도 자동 구분해 믿을 수 있는 개선 포인트를 짚어드립니다.',
    },
    {
      step: '02',
      tag: 'DEEP COACH · 🐚 3개',
      color: '#a78bfa',
      title: '초 단위 구간 진단부터 DAW 실전 세팅까지, Deep Coach 출시',
      desc: '단순한 현상 설명을 넘어 어디를 어떻게 고쳐야 하는지 초(0:00) 단위로 명확한 해결책을 처방합니다. Logic·Ableton·FL·Cubase·무료 플러그인까지 내 DAW에 맞는 구체적인 세팅값을 바로 확인해 보세요.',
    },
    {
      step: '03',
      tag: '16마디 라임 업그레이드',
      color: '#38bdf8',
      title: '1벌스(16마디) 풀지원 · 작업 중인 데모 가사 라임 완성도 향상',
      desc: '최대 16마디 가사의 라임 흐름을 한눈에 살피고, 막히는 마디에 어울리는 추천 단어 대입과 어미 다듬기를 그 자리에서 자연스럽게 이어갈 수 있습니다.',
    },
  ],
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'STUDIO UPDATE · v1.3',
  title: 'Sharper Sound Diagnosis & Deep Coach Update',
  subtitle: 'We upgraded overall track measurement accuracy and launched Deep Coach plus 16-bar demo rhyme support so every fix is crystal clear.',
  items: [
    {
      step: '01',
      tag: 'Precision Audio Diagnosis',
      color: '#1ed760',
      title: 'Studio-Standard Metering & More Reliable AI Sound Doctor',
      desc: 'Measures LUFS loudness, True Peak, stereo phase, and vocal pocket with studio-grade precision—automatically adapting between vocal tracks and instrumentals for trustworthy takeaways.',
    },
    {
      step: '02',
      tag: 'DEEP COACH · 🐚 3',
      color: '#a78bfa',
      title: 'Clear 0:00 Timestamp Fixes & DAW-Ready Knob Prescriptions',
      desc: 'Go beyond summaries with exact problem timestamps and actionable fixes. Switch instantly between Logic, Ableton, FL Studio, Cubase, and free plugins with no extra cost.',
    },
    {
      step: '03',
      tag: '16-Bar Demo Rhyme Assist',
      color: '#38bdf8',
      title: 'Full 16-Bar Verse Support & Smoother Lyric Polishing',
      desc: 'Map an entire 16-bar verse at once, drop in matching rhyme words on unfinished bars, and refine line endings inline without breaking your flow.',
    },
  ],
};
