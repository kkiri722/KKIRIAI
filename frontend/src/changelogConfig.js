/**
 * =====================================================================
 * ✨ KKIRI AI 업데이트 안내 팝업 전용 설정 파일 (여기의 글씨만 바꾸면 팝업이 새로 뜹니다!)
 * =====================================================================
 * - 제목, 버전, 항목 문구를 수정하고 저장하면 내용이 바뀐 것을 자동 감지해
 *   기존 "오늘 그만보기" 기록과 무관하게 사용자에게 새 업데이트 팝업이 뜹니다.
 */
export const CHANGELOG_CONFIG = {
  enabled: true, // false 로 바꾸면 팝업을 아예 끕니다
  badge: 'UPDATE v1.2.0 · LAUNCH READY',
  title: 'KKIRI AI v1.2.0 정식 출시 업데이트',
  subtitle: '사전 테스터 피드백을 바탕으로 한영 라임 체커·앨범 커버·다중 곡 선택·전체 영문(EN) 지원을 대폭 강화했습니다.',
  items: [
    {
      step: '01',
      tag: '라임 체커 2계층 엔진',
      color: '#1ed760',
      title: '한영 정석 라임 + 힙합 벤딩·슬랜트 라임 정밀 탐지',
      desc: '한국어·영어 혼용 운율, 비음·파열음 슬랜트, 연속 각운 벤딩(점선 밑줄)까지 정확히 잡아내고 불필요한 수정 배지를 없앴습니다.',
    },
    {
      step: '02',
      tag: '앨범 커버 & 다중 선택',
      color: '#f472b6',
      title: '커버 장르 자유 변경 · 모바일 다중 음원 선택 개선',
      desc: '앨범 커버 스튜디오에서 힙합 곡도 발라드·R&B 무드 커버로 자유 변경할 수 있고, 모바일에서 후보 음원 여러 곡 선택이 편해졌습니다.',
    },
    {
      step: '03',
      tag: '조개 리워드 & 안내',
      color: '#38bdf8',
      title: '첫날 웰컴 2+1(총 3개) 적립 · KKIRI 사전 확인 팝업',
      desc: '1곡 분석·라임 체커·동향 분석은 평생 무료이며, 타이틀 선정(🐚 3개)·앨범 커버 3종(🐚 10개) 실행 전 KKIRI가 조개 사용을 먼저 확인해 드립니다.',
    },
    {
      step: '04',
      tag: '글로벌 EN 모드 완비',
      color: '#a855f7',
      title: '1곡 DAW 코칭 · 타이틀 선정 · 레퍼런스 100% 영문 지원',
      desc: '상단 KR | EN 토글을 누르면 15종 DAW 믹싱 코칭과 타이틀 선정 리포트, 공유 카드까지 즉시 영어로 전환됩니다.',
    },
  ],
};

export const CHANGELOG_CONFIG_EN = {
  enabled: true,
  badge: 'UPDATE v1.2.0 · LAUNCH READY',
  title: 'KKIRI AI v1.2.0 Launch Update',
  subtitle: 'Refined with beta tester feedback—upgraded bilingual rhyme detection, custom cover genres, smooth mobile multi-upload, and full English localization.',
  items: [
    {
      step: '01',
      tag: 'Two-Tier Rhyme Engine',
      color: '#1ed760',
      title: 'Tight End/Internal Rhymes + Hip-Hop Slant/Bending Detection',
      desc: 'Catches bilingual Korean/English schemes, nasal/plosive slant rhymes, and consecutive bending chains (dashed underlines) without false warning clutter.',
    },
    {
      step: '02',
      tag: 'Cover Studio & Multi-Track',
      color: '#f472b6',
      title: 'Free Cover Genre Override · Improved Mobile Audio Picker',
      desc: 'Switch cover mood to Ballad, R&B, or Hip-Hop freely regardless of audio detection, and easily queue 2–10 demos on mobile.',
    },
    {
      step: '03',
      tag: 'Shell Rewards & Guard',
      color: '#38bdf8',
      title: 'Day-1 Welcome +2 & Check-in +1 (3 Shells) · Confirmation Prompt',
      desc: 'Single Track Analyzer, Rhyme Checker & Trend Lab are free forever; KKIRI always confirms before spending 🐚 3 (Title Picker) or 🐚 10 (3-Concept Covers).',
    },
    {
      step: '04',
      tag: 'Full English Mode',
      color: '#a855f7',
      title: '100% English Coaching, Title Picker & Reference Reports',
      desc: 'Flip the KR | EN toggle anytime to translate all 15 DAW mix prescriptions, vocal directing, and title reasoning instantly.',
    },
  ],
};
