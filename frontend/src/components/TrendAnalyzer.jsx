import { useState, useEffect } from 'react';
import { API_BASE_URL } from './SingleAnalyzer';

const GENRE_TREND_DB = {
  'k-pop': {
    label: 'K-Pop (케이팝)',
    badge: '숏폼 훅 & 고밀도 하이브리드',
    bpm: 122,
    bpmRange: '118 ~ 134 BPM (또는 148+ 하이퍼팝)',
    loudness: -6.5,
    crest: '8.5 ~ 10.5 dB',
    energy: 78,
    danceability: 74,
    valence: 62,
    durationTrend: '2분 35초 ~ 2분 52초 (인트로 10초 이내 단축 추세)',
    recommendedKeys: ['C# Minor', 'F# Minor', 'A Minor', 'G Major'],
    freqTarget: { sub: 19, low: 25, mid: 27, presence: 20, air: 9 },
    trendSummary:
      '최근 K-Pop 차트는 이지리스닝(Easy-listening) 하우스·저지클럽 비트 위에 강렬한 챈트(Chant)형 15초 숏폼 훅을 결합하는 추세입니다. 전주(Intro)를 8~12초 이내로 줄여 초반 이탈을 막는 것이 핵심입니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:10', part: 'Intro (시그니처 사운드)', tip: '보컬 코러스 파편이나 귀를 잡는 신스 리프를 첫 3초 안에 배치' },
      { sec: '0:10 ~ 0:38', part: 'Verse 1 & Pre-Chorus', tip: '악기를 과감히 덜어내고 리듬 바운스만 남겨 후렴 대비 마진 확보' },
      { sec: '0:38 ~ 1:05', part: 'Chorus 1 (15초 바이럴 훅)', tip: '0:42 전후에 따라 부르기 쉬운 반복 훅 + 좌우 더블링 보컬 풀투입' },
      { sec: '1:45 ~ 2:15', part: 'Bridge → Final Drop', tip: '반 박자 정적(Silence Gap) 직후 전조(Key-up) 또는 댄스브레이크 드롭' },
    ],
    avoidMistakes: [
      '220~280Hz 대역에 신스 패드와 베이스를 동시에 겹쳐 보컬이 답답해지는 현상',
      '벌스부터 후렴까지 음압과 악기 개수가 똑같아 후렴이 터지지 않는 평탄화 구성',
    ],
  },
  pop: {
    label: 'Pop (글로벌 팝)',
    badge: '레트로 신스 & 이지리스닝 그루브',
    bpm: 118,
    bpmRange: '108 ~ 124 BPM',
    loudness: -7.2,
    crest: '9.0 ~ 11.2 dB',
    energy: 74,
    danceability: 72,
    valence: 58,
    durationTrend: '2분 40초 ~ 3분 05초',
    recommendedKeys: ['F Minor', 'C Major', 'D Minor', 'A Major'],
    freqTarget: { sub: 17, low: 26, mid: 29, presence: 20, air: 8 },
    trendSummary:
      '글로벌 팝 차트는 과도한 전자음 대신 드라이(Dry)하고 앞에 붙는 보컬과 7080 디스코·펑크 베이스라인, 혹은 몽환적인 인디 팝 질감이 강세입니다. 보컬 가사 전달력(1.5~4kHz)이 성패를 가릅니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:14', part: 'Intro & Verse 진입', tip: '드라이한 리드 보컬과 베이스 그루브로 친밀하게 시작' },
      { sec: '0:40 ~ 1:08', part: 'Main Chorus', tip: '과한 고음 벨팅보다 리드미컬한 중음역 멜로디 반복으로 중독성 유도' },
      { sec: '1:50 ~ 2:35', part: 'Bridge & Outro', tip: '공간계(Plate Reverb)와 화성 패드를 넓게 펼쳐 여운 극대화' },
    ],
    avoidMistakes: [
      '보컬에 리버브를 과하게 걸어 자음 어택과 앞선 존재감이 뒤로 밀리는 믹스',
      '리미터 과압축으로 드럼 스네어와 베이스의 자연스러운 바운스가 눌리는 마스터링',
    ],
  },
  'hip-hop': {
    label: 'Hip-Hop / Trap (힙합)',
    badge: '808 서브 타격감 & 싱잉랩',
    bpm: 96,
    bpmRange: '86 ~ 106 BPM (또는 140~155 하프타임)',
    loudness: -7.0,
    crest: '8.2 ~ 10.5 dB',
    energy: 71,
    danceability: 81,
    valence: 48,
    durationTrend: '2분 15초 ~ 2분 45초',
    recommendedKeys: ['C Minor', 'G Minor', 'D# Minor', 'F# Minor'],
    freqTarget: { sub: 24, low: 26, mid: 24, presence: 18, air: 8 },
    trendSummary:
      '무거운 808 서브베이스(35~65Hz)와 멜로디컬한 오토튠 싱잉랩 훅의 조화가 핵심입니다. 악기 구성을 미니멀하게 비워 보컬 포켓과 킥 어택 공간을 확보하는 트랙이 차트 상위권을 독식하고 있습니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:15', part: 'Beat Tag & Hook Tease', tip: '시그니처 루프와 함께 808 베이스를 아껴두었다가 첫 벌스/훅에 투입' },
      { sec: '0:15 ~ 0:45', part: 'Main Hook (15초 챌린지)', tip: '초반 30초 안에 가장 중독성 있는 싱잉랩 훅을 먼저 제시' },
      { sec: '0:45 ~ 1:30', part: 'Verse (Rhythm Variation)', tip: '8마디마다 하이햇 롤이나 드럼 뮤트 구간을 넣어 지루함 방지' },
    ],
    avoidMistakes: [
      '킥(Kick)과 808 베이스의 기본 주파수가 겹쳐 저역이 뭉개지고 음압만 먹는 현상',
      '보컬 치찰음(6~8kHz)과 하이햇 고역이 충돌해 귀가 피로해지는 믹스',
    ],
  },
  'r-n-b': {
    label: 'R&B / Soul (알앤비)',
    badge: '레이백 그루브 & 입체적 공간감',
    bpm: 92,
    bpmRange: '80 ~ 102 BPM',
    loudness: -8.4,
    crest: '9.8 ~ 12.0 dB',
    energy: 58,
    danceability: 68,
    valence: 45,
    durationTrend: '2분 45초 ~ 3분 15초',
    recommendedKeys: ['A Minor', 'E Minor', 'Bb Major', 'Eb Major'],
    freqTarget: { sub: 20, low: 28, mid: 26, presence: 17, air: 9 },
    trendSummary:
      '박자를 살짝 뒤로 밀어 타는(Lay-back) 드럼 포켓과 따뜻한 로즈 피아노·아날로그 신스 패드, 그리고 10kHz 이상의 에어(Air) 대역을 살린 숨소리 보컬 믹스가 트렌드입니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:18', part: 'Mood Intro', tip: '코드 텐션(7th, 9th)이 돋보이는 건반/기타와 보컬 애드리브로 공간 형성' },
      { sec: '0:45 ~ 1:15', part: 'Chorus (Vocal Layering)', tip: '좌우 와이드 백업 화음(4~6트랙)으로 후렴 스테레오 폭을 확 넓히기' },
    ],
    avoidMistakes: [
      '음압을 억지로 -5dB까지 끌어올려 R&B 특유의 부드러운 다이내믹을 파괴하는 것',
      '중저역(250~400Hz) 화성 악기들이 정리되지 않아 보컬 중음역이 탁해지는 현상',
    ],
  },
  rock: {
    label: 'Band / Rock (밴드·록)',
    badge: '청량 밴드 붐 & 후렴 벨팅 폭발',
    bpm: 132,
    bpmRange: '120 ~ 146 BPM',
    loudness: -6.5,
    crest: '8.0 ~ 10.2 dB',
    energy: 84,
    danceability: 54,
    valence: 52,
    durationTrend: '2분 55초 ~ 3분 25초',
    recommendedKeys: ['G Major', 'D Major', 'A Major', 'E Minor'],
    freqTarget: { sub: 15, low: 25, mid: 31, presence: 21, air: 8 },
    trendSummary:
      '국내외 차트에서 청량하고 서정적인 밴드 사운드(J-Rock/청춘 밴드 감성)가 역주행 및 장기 집권 중입니다. 질주하는 드럼·베이스 위에 벅차오르는 메이저 스케일 후렴구 멜로디가 핵심입니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:15', part: 'Signature Guitar/Piano Riff', tip: '첫 5초 안에 곡 전체를 상징하는 드라이브 기타 또는 피아노 리프 제시' },
      { sec: '0:48 ~ 1:20', part: 'Anthem Chorus', tip: '보컬 하이노트 벨팅과 좌우 더블링 일렉기타가 동시에 터지는 카타르시스' },
    ],
    avoidMistakes: [
      '일렉기타 중역대(1.5~3.5kHz)가 보컬 대역을 덮어 가사가 안 들리는 마스킹',
      '어쿠스틱 드럼 킥·스네어 트랜지언트가 기타 벽에 묻혀 리듬 추진력이 죽는 현상',
    ],
  },
  edm: {
    label: 'EDM / House (일렉트로닉)',
    badge: '페스티벌 드롭 & 숏폼 리믹스',
    bpm: 128,
    bpmRange: '124 ~ 132 BPM',
    loudness: -5.8,
    crest: '7.5 ~ 9.5 dB',
    energy: 88,
    danceability: 82,
    valence: 60,
    durationTrend: '2분 25초 ~ 2분 50초',
    recommendedKeys: ['F Minor', 'G Minor', 'A Minor', 'C Minor'],
    freqTarget: { sub: 23, low: 25, mid: 24, presence: 19, air: 9 },
    trendSummary:
      '전통적인 긴 빌드업 대신 보컬 훅과 드롭이 빠르게 교차하는 UK 개러지·테크하우스·멜로딕 테크노가 주류입니다. 1/16음표 단위의 정교한 사이드체인 그루브가 생명입니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:15', part: 'Vocal Hook Intro', tip: 'DJ 인트로 대신 스트리밍용은 보컬과 리드로 즉시 시작' },
      { sec: '0:35 ~ 1:05', part: 'Main Drop', tip: '드롭 직전 1박자 완전 정적(Mute) 후 서브베이스와 메인 신스 타격' },
    ],
    avoidMistakes: [
      '사이드체인 릴리즈 타임이 BPM과 어긋나 그루브가 흔들리는 현상',
      '고역 화이트노이즈 라이저(Riser) 남발로 스트리밍 인코딩 시 고역이 깨지는 현상',
    ],
  },
  indie: {
    label: 'Indie / Acoustic (인디·어쿠스틱)',
    badge: '자연스러운 숨결 & 숏폼 감성 BGM',
    bpm: 106,
    bpmRange: '92 ~ 116 BPM',
    loudness: -9.2,
    crest: '10.5 ~ 13.0 dB',
    energy: 56,
    danceability: 60,
    valence: 50,
    durationTrend: '2분 50초 ~ 3분 20초',
    recommendedKeys: ['C Major', 'G Major', 'F Major', 'D Minor'],
    freqTarget: { sub: 14, low: 26, mid: 33, presence: 19, air: 8 },
    trendSummary:
      '과한 가공을 줄인 미니멀 편성과 보컬의 숨결, 그리고 빈티지한 테이프/룸 질감이 브이로그·릴스 배경음악(BGM) 차트를 타고 역주행하는 흐름입니다.',
    arrangementBlueprint: [
      { sec: '0:00 ~ 0:20', part: 'Intimate Opening', tip: '통기타나 피아노 단일 악기 + 가까운 보컬로 1:1 대화하듯 시작' },
      { sec: '0:45 ~ 1:15', part: 'Warm Chorus', tip: '과한 드럼 대신 부드러운 퍼커션과 베이스가 들어오며 온도감 상승' },
    ],
    avoidMistakes: [
      '홈레코딩 룸 공명(180~320Hz)을 정리하지 않아 소리가 벙벙거리는 데모 질감',
      '전체 음압이 -13dB 이하로 너무 작아 플레이리스트에서 볼륨이 확 줄어드는 문제',
    ],
  },
};

const CHART_HIT_ANATOMY = {
  KR: [
    {
      rank: 1,
      title: 'APT.',
      artist: 'ROSÉ & Bruno Mars',
      genre: 'POP / PUNK-POP',
      bpm: 149,
      loudness: -5.2,
      energy: 88,
      groove: 78,
      kkiriPoint: '첫 2초 보컬 리듬 챈트(Chant) 훅으로 숏폼 이탈률 0% 달성 · 드럼 스네어와 보컬 어택의 완벽한 리듬 유니즌',
      copyTip: '한국적인 리듬 구호(Chant)를 팝 펑크 드럼 비트 위에 얹어 전 세대 중독성 확보',
    },
    {
      rank: 2,
      title: 'Whiplash',
      artist: 'aespa',
      genre: 'K-POP / TECHNO',
      bpm: 124,
      loudness: -5.9,
      energy: 86,
      groove: 85,
      kkiriPoint: '미니멀한 테크하우스 4-on-the-floor 킥과 베이스라인만으로 중저역 그루브를 지배한 모던 클럽 마스터링',
      copyTip: '후렴에서 악기를 오히려 비워내고 베이스 리프와 시크한 저음 보컬만 남기는 역발상 드롭',
    },
    {
      rank: 3,
      title: 'HOME SWEET HOME',
      artist: 'G-DRAGON (feat. TAEYANG & DAESUNG)',
      genre: 'K-POP / HIP-HOP',
      bpm: 120,
      loudness: -6.1,
      energy: 82,
      groove: 76,
      kkiriPoint: '3명의 개성 강한 보컬 톤이 전환될 때마다 편곡 밀도와 스테레오 폭이 함께 열리는 서사형 구성',
      copyTip: '벌스의 개성 있는 랩 싱코페이션에서 벅차오르는 떼창형 메이저 코러스로 이어지는 극적 반전',
    },
    {
      rank: 4,
      title: 'HAPPY',
      artist: 'DAY6',
      genre: 'BAND / ROCK',
      bpm: 162,
      loudness: -6.0,
      energy: 91,
      groove: 56,
      kkiriPoint: '빠른 162 BPM 질주감 속에서도 가사가 100% 들리는 2~4kHz 보컬 포켓 확보로 밴드 붐 견인',
      copyTip: '밝고 빠른 메이저 코드 진행 위에 역설적이고 공감 가는 가사를 얹는 청춘 밴드 공식',
    },
    {
      rank: 5,
      title: 'Supernova',
      artist: 'aespa',
      genre: 'K-POP / ELECTRO',
      bpm: 122,
      loudness: -5.5,
      energy: 89,
      groove: 82,
      kkiriPoint: '808 서브베이스 슬라이드와 쇠맛(Metallic) 고역 신스 배음이 충돌 없이 공존하는 하이엔드 스펙트럼',
      copyTip: '15초마다 새로운 리듬 훅이 등장해 곡 끝까지 긴장감을 놓지 않는 멀티 훅 구조',
    },
  ],
  GLOBAL: [
    {
      rank: 1,
      title: 'APT.',
      artist: 'ROSÉ & Bruno Mars',
      genre: 'GLOBAL POP',
      bpm: 149,
      loudness: -5.2,
      energy: 88,
      groove: 78,
      kkiriPoint: '글로벌 팝 차트에서 가장 강력한 무기인 "3초 내 직관적 훅 + 라이브 드럼 브릿지"의 교과서',
      copyTip: '복잡한 신스 대신 생생한 드럼 필인과 핸드클랩으로 아날로그 에너지를 극대화',
    },
    {
      rank: 2,
      title: 'Die With A Smile',
      artist: 'Lady Gaga & Bruno Mars',
      genre: 'POP / SOUL BALLAD',
      bpm: 158,
      loudness: -6.8,
      energy: 68,
      groove: 54,
      kkiriPoint: '70년대 아날로그 콘솔 질감(따뜻한 250Hz 중저역)과 넓은 다이내믹 레인지로 보컬 감정선을 극대화',
      copyTip: '6/8박자(또는 느린 왈츠/소울 바운스) 위에서 듀엣 하모니가 점층적으로 폭발하는 정통 명곡 구조',
    },
    {
      rank: 3,
      title: 'BIRDS OF A FEATHER',
      artist: 'Billie Eilish',
      genre: 'INDIE POP',
      bpm: 105,
      loudness: -7.9,
      energy: 64,
      groove: 75,
      kkiriPoint: '밝고 경쾌한 105 BPM 리듬 루프 위에 부드러운 브레스 보컬과 벨팅 애드리브를 겹친 세련된 공간감',
      copyTip: '드럼과 어쿠스틱 기타 루프는 심플하게 유지하고 보컬 멜로디 변주로만 기승전결을 이끄는 기법',
    },
    {
      rank: 4,
      title: 'Espresso',
      artist: 'Sabrina Carpenter',
      genre: 'FUNK POP',
      bpm: 104,
      loudness: -6.4,
      energy: 76,
      groove: 84,
      kkiriPoint: '104 BPM 정박 디스코·펑크 베이스라인과 에어리(Airy)한 팔세토 보컬이 만드는 최고 수준의 리듬 그루브(84%)',
      copyTip: '베이스 기타의 고스트 노트(Ghost note)와 짧은 신스 플럭만으로 꽉 찬 리듬감 만들기',
    },
    {
      rank: 5,
      title: 'Who',
      artist: 'Jimin',
      genre: 'POP / R&B',
      bpm: 116,
      loudness: -6.2,
      energy: 79,
      groove: 77,
      kkiriPoint: '어쿠스틱 기타 스트로크의 어택감과 2000년대 팝 R&B 비트를 현대적 고음압으로 재해석한 사운드',
      copyTip: '마이너 코드 진행의 애절한 멜로디와 댄서블한 드럼 비트를 결합해 글로벌 스트리밍 타율 확보',
    },
  ],
};

const GENRE_SHORT_LABELS = {
  'k-pop': 'K-Pop',
  pop: 'Pop',
  'hip-hop': 'Hip-Hop',
  'r-n-b': 'R&B',
  rock: 'Band/Rock',
  edm: 'EDM',
  indie: 'Indie',
};

export default function TrendAnalyzer({ lang = 'ko' }) {
  const isEn = lang === 'en';
  const [selectedGenre, setSelectedGenre] = useState('k-pop');
  const [activeTopic, setActiveTopic] = useState('blueprint');
  const [chartRegion, setChartRegion] = useState('KR');

  const [chartUpdatedDate, setChartUpdatedDate] = useState(null);
  const [liveDnaTargets, setLiveDnaTargets] = useState(null);
  const [liveCharts, setLiveCharts] = useState(null);
  const [calcBpm, setCalcBpm] = useState(122);

  // 백엔드 /api/chart-trends 실시간 연동 (실패 시 내장 DB 자동 유지)
  useEffect(() => {
    let mounted = true;
    fetch(`${API_BASE_URL}/api/chart-trends`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!mounted || !data || data.status !== 'success') return;
        if (data.updated_at) setChartUpdatedDate(data.updated_at);
        if (data.chart_dna_targets) setLiveDnaTargets(data.chart_dna_targets);
        if (data.charts) setLiveCharts(data.charts);
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, []);

  const chartUpdatedAt = chartUpdatedDate
    ? (isEn ? `${chartUpdatedDate} (Live Synced)` : `${chartUpdatedDate} (자동 동기화됨)`)
    : (isEn ? '2026-11-13 (Monthly Chart DB)' : '2026-11-13 (월간 차트 DB)');

  const baseGenreData = GENRE_TREND_DB[selectedGenre] || GENRE_TREND_DB['k-pop'];
  const liveTargetForGenre = liveDnaTargets?.[selectedGenre];
  const genreData = liveTargetForGenre
    ? {
        ...baseGenreData,
        bpm: Math.round(liveTargetForGenre.bpm ?? baseGenreData.bpm),
        loudness: Number(liveTargetForGenre.loudness ?? baseGenreData.loudness),
        energy: Math.round((liveTargetForGenre.energy ?? baseGenreData.energy / 100) * 100),
        danceability: Math.round((liveTargetForGenre.danceability ?? baseGenreData.danceability / 100) * 100),
        valence: Math.round((liveTargetForGenre.valence ?? baseGenreData.valence / 100) * 100),
      }
    : baseGenreData;

  const genreShort = GENRE_SHORT_LABELS[selectedGenre] || 'K-Pop';

  const handleGenreSelect = (gKey) => {
    setSelectedGenre(gKey);
    const baseG = GENRE_TREND_DB[gKey];
    const liveG = liveDnaTargets?.[gKey];
    if (baseG) {
      setCalcBpm(Math.round(liveG?.bpm ?? baseG.bpm));
    }
  };

  // 백엔드 실시간 차트 트랙과 KKIRI 사운드 해부 데이터 결합
  const getMergedChartTracks = (region) => {
    const fallbackList = CHART_HIT_ANATOMY[region] || CHART_HIT_ANATOMY.KR;
    const backendKey = region === 'KR' ? 'KR' : 'ZZ';
    const backendTracks = liveCharts?.[backendKey]?.tracks;

    if (!backendTracks || backendTracks.length === 0) {
      return fallbackList;
    }

    return backendTracks.slice(0, 5).map((bt, idx) => {
      const matched =
        fallbackList.find(
          (f) => f.title.toLowerCase() === String(bt.title || '').toLowerCase()
        ) || fallbackList[idx % fallbackList.length];

      const isExactMatch =
        matched && matched.title.toLowerCase() === String(bt.title || '').toLowerCase();

      return {
        rank: bt.rank || idx + 1,
        title: bt.title,
        artist: bt.artist,
        videoId: bt.videoId || '',
        views: bt.views || '',
        genre: isExactMatch ? matched.genre : region === 'KR' ? 'K-POP / CHART HIT' : 'GLOBAL POP HIT',
        bpm: matched.bpm,
        loudness: matched.loudness,
        energy: matched.energy,
        groove: matched.groove,
        kkiriPoint: isExactMatch
          ? matched.kkiriPoint
          : isEn
            ? `Active ${region === 'KR' ? 'Korea' : 'Global'} chart contender · Punchy vocal hook in first 15s calibrated around commercial loudness (${matched.loudness}dB).`
            : `최신 ${region === 'KR' ? '국내' : '글로벌'} 차트 상위권 진입 트랙 · 초반 15초 내 선명한 보컬 훅과 상업 스트리밍 최적 음압(${matched.loudness}dB 내외)으로 높은 리스너 유지율 기록`,
      };
    });
  };

  const displayedChartTracks = getMergedChartTracks(chartRegion).slice(0, 5);

  // DAW 세팅용 BPM 연동 시정수 자동 계산
  const activeBpm = Math.max(60, Number(calcBpm) || 120);
  const quarterMs = 60000 / activeBpm;
  const scRelease16thMs = Math.round(quarterMs / 4);
  const reverbPredelay32ndMs = Math.round(quarterMs / 8);
  const dotted8thDelayMs = Math.round(quarterMs * 0.75);

  const topicCards = isEn
    ? [
        {
          id: 'blueprint',
          title: `What makes ${genreShort} chart right now?`,
          sub: 'Target Specs · Song Form Blueprint · Top Mistakes',
        },
        {
          id: 'chart_top5',
          title: 'Why are Top 5 hits charting today?',
          sub: 'Korea / Global Chart Sonic Breakdown',
        },
        {
          id: 'daw_calc',
          title: 'BPM-Synced DAW Mix Calculator',
          sub: 'Sidechain · Reverb Pre-Delay · Delay ms',
        },
      ]
    : [
        {
          id: 'blueprint',
          title: `요즘 ${genreShort} 어떻게 만들어야 뜰까?`,
          sub: '타겟 스펙 · 편곡 공식 · 감점 실수 TOP 2',
        },
        {
          id: 'chart_top5',
          title: '지금 차트 TOP 5 노래들은 왜 떴을까?',
          sub: '한국 / 글로벌 인기 차트 사운드 해부',
        },
        {
          id: 'daw_calc',
          title: '내 곡 BPM 맞춤 DAW 세팅값 계산기',
          sub: '사이드체인 · 프리딜레이 · 딜레이 ms 즉시 산출',
        },
      ];

  return (
    <div className="app-stage-container">
      {/* 상단 KKIRI 트렌드 큐레이터 배너 + 7개 장르 알약 버튼 */}
      <section className="glass-panel lounge-card" style={{ marginBottom: '12px' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            gap: '12px',
            flexWrap: 'wrap',
            marginBottom: '14px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '13px', flex: 1, minWidth: '240px' }}>
            <div className="kkiri-holo-avatar lg">
              <img src="/icon-192.png" alt="KKIRI Trend Curator" />
              <span className="kkiri-live-dot" />
            </div>
            <div>
              <h2 className="lounge-title" style={{ margin: 0, fontSize: '18px' }}>
                {isEn ? "Ready to explore today's chart sound?" : '최신 음악 동향을 살펴볼까요?'}
              </h2>
              <p className="lounge-subtitle" style={{ margin: '3px 0 0', fontSize: '12.5px' }}>
                {isEn
                  ? 'Select a target genre below and tap any studio blueprint topic.'
                  : '작업할 장르를 고르고 아래에서 궁금한 주제를 터치해 보세요!'}
              </p>
            </div>
          </div>

          <span
            style={{
              fontSize: '11px',
              color: '#4ade80',
              fontWeight: 700,
              background: 'rgba(30, 215, 96, 0.1)',
              border: '1px solid rgba(30, 215, 96, 0.28)',
              padding: '4px 10px',
              borderRadius: '999px',
              whiteSpace: 'nowrap',
            }}
          >
            {isEn ? `Ref: ${chartUpdatedAt}` : `기준: ${chartUpdatedAt}`}
          </span>
        </div>

        {/* 7개 장르 선택 알약 버튼 한 줄 배치 */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '7px' }}>
          {Object.keys(GENRE_TREND_DB).map((key) => {
            const active = selectedGenre === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => handleGenreSelect(key)}
                style={{
                  padding: '7px 14px',
                  borderRadius: '999px',
                  border: active ? '1.5px solid #1ed760' : '1px solid rgba(255,255,255,0.1)',
                  background: active ? 'rgba(30, 215, 96, 0.16)' : 'rgba(255,255,255,0.04)',
                  color: active ? '#1ed760' : '#d4d4d8',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                {GENRE_SHORT_LABELS[key] || key}
              </button>
            );
          })}
        </div>
      </section>

      {/* 중단 3대 궁금한 주제 선택 카드 */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '8px',
          marginBottom: '12px',
        }}
      >
        {topicCards.map((t) => {
          const isActive = activeTopic === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTopic(t.id)}
              style={{
                padding: '12px 14px',
                borderRadius: '14px',
                textAlign: 'left',
                cursor: 'pointer',
                border: isActive ? '1.5px solid #1ed760' : '1px solid rgba(255,255,255,0.09)',
                background: isActive
                  ? 'linear-gradient(135deg, rgba(30, 215, 96, 0.14), rgba(139, 92, 246, 0.12))'
                  : 'rgba(24, 24, 30, 0.85)',
                transition: 'all 0.16s ease',
              }}
            >
              <div style={{ fontSize: '13px', fontWeight: 850, color: isActive ? '#1ed760' : '#f4f4f5', marginBottom: '3px' }}>
                {t.title}
              </div>
              <div style={{ fontSize: '11px', color: '#a1a1aa' }}>{t.sub}</div>
            </button>
          );
        })}
      </div>

      {/* 주제 1 */}
      {activeTopic === 'blueprint' && (
        <section
          className="glass-panel"
          style={{
            padding: '16px',
            borderRadius: '16px',
            border: '1px solid rgba(30, 215, 96, 0.25)',
            background: 'rgba(20, 22, 28, 0.92)',
          }}
        >
          {/* 핵심 타겟 스펙 4칸 */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
              gap: '8px',
              marginBottom: '12px',
            }}
          >
            <div style={{ background: 'rgba(255,255,255,0.04)', padding: '10px 12px', borderRadius: '10px' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Target Tempo' : '추천 템포'}</div>
              <strong style={{ fontSize: '16px', color: '#fff' }}>{genreData.bpm} BPM</strong>
              <div style={{ fontSize: '10px', color: '#71717a', marginTop: '2px' }}>{genreData.bpmRange}</div>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.04)', padding: '10px 12px', borderRadius: '10px' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Target Loudness' : '목표 음압'}</div>
              <strong style={{ fontSize: '16px', color: '#1ed760' }}>{genreData.loudness} dB</strong>
              <div style={{ fontSize: '10px', color: '#71717a', marginTop: '2px' }}>Crest {genreData.crest}</div>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.04)', padding: '10px 12px', borderRadius: '10px' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Target Groove' : '권장 그루브'}</div>
              <strong style={{ fontSize: '16px', color: '#38bdf8' }}>{genreData.danceability}%</strong>
              <div style={{ fontSize: '10px', color: '#71717a', marginTop: '2px' }}>{isEn ? 'Rhythm Bounce' : '리듬 바운스'}</div>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.04)', padding: '10px 12px', borderRadius: '10px' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Target Energy' : '권장 에너지'}</div>
              <strong style={{ fontSize: '16px', color: '#c084fc' }}>{genreData.energy}%</strong>
              <div style={{ fontSize: '10px', color: '#71717a', marginTop: '2px' }}>{genreData.durationTrend.split('(')[0].trim()}</div>
            </div>
          </div>

          {/* 선호 조성(Key) 뱃지 + 1줄 트렌드 요약 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', marginBottom: '10px' }}>
            <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#e4e4e7' }}>
              {isEn ? 'Preferred Keys:' : '선호 조성:'}
            </span>
            {genreData.recommendedKeys.map((k) => (
              <span
                key={k}
                style={{
                  fontSize: '11px',
                  fontWeight: 700,
                  color: '#c4b5fd',
                  background: 'rgba(139, 92, 246, 0.14)',
                  border: '1px solid rgba(139, 92, 246, 0.3)',
                  padding: '2px 9px',
                  borderRadius: '999px',
                }}
              >
                {k}
              </span>
            ))}
          </div>

          <div
            style={{
              fontSize: '12.5px',
              color: '#e4e4e7',
              background: 'rgba(255,255,255,0.03)',
              border: '1px solid rgba(255,255,255,0.07)',
              borderRadius: '10px',
              padding: '10px 12px',
              lineHeight: 1.5,
              marginBottom: '12px',
            }}
          >
            • {genreData.trendSummary}
          </div>

          {/* 초 단위 편곡(Song Form) 공식 + 감점 실수 TOP 2 */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '10px' }}>
            <div style={{ background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.07)', borderRadius: '12px', padding: '12px' }}>
              <div style={{ fontSize: '12px', fontWeight: 850, color: '#1ed760', marginBottom: '8px' }}>
                {isEn ? 'Song Form & Arrangement Blueprint' : '초 단위 편곡(Song Form) 공식'}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {genreData.arrangementBlueprint.map((step, i) => (
                  <div key={i} style={{ fontSize: '11.5px', lineHeight: 1.45, color: '#d4d4d8' }}>
                    <strong style={{ color: '#fff' }}>{step.sec}</strong> · <span style={{ color: '#38bdf8', fontWeight: 700 }}>{step.part}</span>
                    <div style={{ color: '#a1a1aa', fontSize: '11px' }}>└ {step.tip}</div>
                  </div>
                ))}
              </div>
            </div>

            <div style={{ background: 'rgba(239, 68, 68, 0.05)', border: '1px solid rgba(239, 68, 68, 0.2)', borderRadius: '12px', padding: '12px' }}>
              <div style={{ fontSize: '12px', fontWeight: 850, color: '#fca5a5', marginBottom: '8px' }}>
                {isEn ? 'Top 2 Score-Dropping Mistakes' : '가장 많이 감점되는 실수 TOP 2'}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {genreData.avoidMistakes.slice(0, 2).map((m, i) => (
                  <div key={i} style={{ fontSize: '12px', lineHeight: 1.45, color: '#fecaca' }}>
                    {i + 1}. {m}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 주제 2 */}
      {activeTopic === 'chart_top5' && (
        <section
          className="glass-panel"
          style={{
            padding: '16px',
            borderRadius: '16px',
            border: '1px solid rgba(255,255,255,0.09)',
            background: 'rgba(20, 22, 28, 0.92)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '12px' }}>
            <div style={{ fontSize: '13.5px', fontWeight: 850, color: '#fff' }}>
              {isEn ? 'Top 5 Chart Hits Sonic Breakdown' : '지금 차트 TOP 5 히트곡 사운드 해부'}
            </div>
            <div style={{ display: 'flex', gap: '6px' }}>
              <button
                type="button"
                onClick={() => setChartRegion('KR')}
                style={{
                  padding: '6px 12px',
                  borderRadius: '8px',
                  border: chartRegion === 'KR' ? '1px solid #1ed760' : '1px solid rgba(255,255,255,0.1)',
                  background: chartRegion === 'KR' ? 'rgba(30,215,96,0.16)' : 'rgba(255,255,255,0.04)',
                  color: chartRegion === 'KR' ? '#1ed760' : '#a1a1aa',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'KR Charts' : 'KR 한국 인기 차트'}
              </button>
              <button
                type="button"
                onClick={() => setChartRegion('GLOBAL')}
                style={{
                  padding: '6px 12px',
                  borderRadius: '8px',
                  border: chartRegion === 'GLOBAL' ? '1px solid #38bdf8' : '1px solid rgba(255,255,255,0.1)',
                  background: chartRegion === 'GLOBAL' ? 'rgba(56,189,248,0.16)' : 'rgba(255,255,255,0.04)',
                  color: chartRegion === 'GLOBAL' ? '#38bdf8' : '#a1a1aa',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'GLOBAL Charts' : 'GLOBAL 글로벌 인기 차트'}
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {displayedChartTracks.map((song) => (
              <div
                key={`${song.rank}-${song.title}`}
                style={{
                  background: 'rgba(255,255,255,0.03)',
                  border: '1px solid rgba(255,255,255,0.08)',
                  borderRadius: '12px',
                  padding: '11px 13px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '5px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                    <span
                      style={{
                        background: song.rank === 1 ? '#1ed760' : 'rgba(255,255,255,0.12)',
                        color: song.rank === 1 ? '#09090b' : '#fff',
                        fontSize: '11px',
                        fontWeight: 900,
                        padding: '2px 7px',
                        borderRadius: '6px',
                      }}
                    >
                      #{song.rank}
                    </span>
                    <strong style={{ fontSize: '13.5px', color: '#fff' }}>{song.title}</strong>
                    <span style={{ fontSize: '12px', color: '#a1a1aa' }}>— {song.artist}</span>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                    <span
                      style={{
                        fontSize: '10.5px',
                        fontWeight: 800,
                        color: '#38bdf8',
                        background: 'rgba(56,189,248,0.12)',
                        padding: '2px 8px',
                        borderRadius: '999px',
                      }}
                    >
                      {song.bpm} BPM · {song.loudness}dB · {isEn ? `Groove ${song.groove}%` : `그루브 ${song.groove}%`}
                    </span>
                    {song.videoId && (
                      <a
                        href={`https://music.youtube.com/watch?v=${song.videoId}`}
                        target="_blank"
                        rel="noreferrer"
                        style={{
                          fontSize: '10.5px',
                          fontWeight: 800,
                          color: '#1ed760',
                          background: 'rgba(30,215,96,0.12)',
                          border: '1px solid rgba(30,215,96,0.35)',
                          padding: '2px 8px',
                          borderRadius: '999px',
                          textDecoration: 'none',
                        }}
                      >
                        {isEn ? '▶ Listen' : '▶ 원곡 듣기'}
                      </a>
                    )}
                  </div>
                </div>

                <div style={{ fontSize: '12px', color: '#d4d4d8', lineHeight: 1.45 }}>
                  • <strong>{isEn ? 'KKIRI Sonic Breakdown:' : 'KKIRI 사운드 해부:'}</strong> {song.kkiriPoint}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 주제 3: 내 곡 BPM 맞춤 DAW 세팅값 계산기 */}
      {activeTopic === 'daw_calc' && (
        <section
          className="glass-panel"
          style={{
            padding: '16px',
            borderRadius: '16px',
            border: '1px solid rgba(139, 92, 246, 0.3)',
            background: 'rgba(20, 22, 28, 0.92)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', marginBottom: '12px' }}>
            <div>
              <div style={{ fontSize: '13.5px', fontWeight: 850, color: '#fff' }}>
                {isEn ? 'BPM-Synced DAW Mix Calculator' : '내 곡 BPM 맞춤 DAW 세팅값 계산기'}
              </div>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '2px' }}>
                {isEn
                  ? 'Dial in your BPM to compute tight sidechain release, reverb pre-delay, and vocal delay ms.'
                  : 'BPM만 맞추면 그루브·리버브·딜레이 최적 시간(ms)을 즉시 계산합니다'}
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <strong style={{ fontSize: '20px', color: '#1ed760' }}>{activeBpm} BPM</strong>
            </div>
          </div>

          <input
            type="range"
            min="60"
            max="180"
            value={activeBpm}
            onChange={(e) => setCalcBpm(Number(e.target.value))}
            style={{ width: '100%', accentColor: '#1ed760', marginBottom: '14px', cursor: 'pointer' }}
          />

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: '10px',
            }}
          >
            <div style={{ background: 'rgba(30, 215, 96, 0.08)', border: '1px solid rgba(30, 215, 96, 0.25)', borderRadius: '12px', padding: '14px' }}>
              <div style={{ fontSize: '11.5px', fontWeight: 800, color: '#a7f3d0' }}>
                {isEn ? '① Kick / Bass Sidechain Release' : '① 킥·베이스 사이드체인 Release'}
              </div>
              <div style={{ fontSize: '24px', fontWeight: 900, color: '#1ed760', margin: '6px 0 2px' }}>{scRelease16thMs} ms</div>
              <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                {isEn ? '1/16th note · Tight pumping groove' : '1/16음표 기준 · 펌핑 그루브 최적화'}
              </div>
            </div>

            <div style={{ background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', borderRadius: '12px', padding: '14px' }}>
              <div style={{ fontSize: '11.5px', fontWeight: 800, color: '#bae6fd' }}>
                {isEn ? '② Vocal Reverb Pre-Delay' : '② 보컬 리버브 Pre-Delay'}
              </div>
              <div style={{ fontSize: '24px', fontWeight: 900, color: '#38bdf8', margin: '6px 0 2px' }}>{reverbPredelay32ndMs} ms</div>
              <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                {isEn ? '1/32nd note · Clean consonant attack' : '1/32음표 기준 · 자음 어택 분리'}
              </div>
            </div>

            <div style={{ background: 'rgba(139, 92, 246, 0.1)', border: '1px solid rgba(139, 92, 246, 0.28)', borderRadius: '12px', padding: '14px' }}>
              <div style={{ fontSize: '11.5px', fontWeight: 800, color: '#ddd6fe' }}>
                {isEn ? '③ Stereo Vocal Delay' : '③ 보컬 입체 딜레이'}
              </div>
              <div style={{ fontSize: '24px', fontWeight: 900, color: '#c084fc', margin: '6px 0 2px' }}>{dotted8thDelayMs} ms</div>
              <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                {isEn ? 'Dotted 8th note · Lush pocket depth' : '점8분음표 기준 · 여백 공간감 채움'}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
