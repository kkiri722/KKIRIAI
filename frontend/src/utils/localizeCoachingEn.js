function extractMetrics(result) {
  const feat = result?.extracted_features || {};
  const sp = feat?.spectral_profile || {};
  const tl = Array.isArray(result?.timeline) ? result.timeline : [];
  const topRef = result?.similar_tracks?.[0] || null;

  const tempo = Math.max(60, Number(feat.tempo ?? 120));
  const loudness = Number(feat.loudness ?? -8.5);
  const keyName = feat.key_name || 'C Major';
  const energyPct = Math.round(Number(feat.energy ?? 0.65) * 100);
  const groovePct = Math.round(Number(feat.danceability ?? 0.65) * 100);

  const subPct = Number(sp.sub_pct ?? 18.0);
  const lowMudPct = Number(sp.low_mud_pct ?? 28.0);
  const midBodyPct = Number(sp.mid_body_pct ?? 28.0);
  const presPct = Number(sp.presence_pct ?? 20.0);
  const airPct = Number(sp.air_pct ?? 8.0);
  const lowSum = Number((subPct + lowMudPct).toFixed(1));

  const kickHz = Math.round(Number(sp.kick_fund_hz ?? 62));
  const mudHz = Math.round(Number(sp.mud_peak_hz ?? 235));
  const boxyHz = Math.round(Number(sp.boxy_peak_hz ?? 460));
  const harshHz = Math.round(Number(sp.harsh_peak_hz ?? 3350));
  const sibHz = Math.round(Number(sp.sibilance_peak_hz ?? 6800));
  const crestDb = Number(Number(sp.crest_factor_db ?? 9.5).toFixed(1));
  const stereoW = Math.round(Number(sp.stereo_width_pct ?? 32));

  const scReleaseMs = Math.round(60000 / tempo / 4);
  const predelayMs = Math.round(60000 / tempo / 8);
  const dotted8thMs = Math.round((60000 / tempo) * 0.75);

  const introE = tl.length >= 4 ? Math.round(Number(tl[0]?.energy ?? 50)) : 50;
  const verseE = tl.length >= 4 ? Math.round(Number(tl[1]?.energy ?? 60)) : 60;
  const chorusE = tl.length >= 4 ? Math.round(Number(tl[2]?.energy ?? 75)) : 75;
  const verseDb = tl.length >= 4 ? Number(tl[1]?.loudness ?? -10.0) : -10.0;
  const chorusDb = tl.length >= 4 ? Number(tl[2]?.loudness ?? -8.0) : -8.0;
  const dropJump = chorusE - verseE;
  const dbJump = Number((chorusDb - verseDb).toFixed(1));

  const refLoud = Number(topRef?.raw_loudness ?? -7.5);
  const refGroove = Math.round(Number(topRef?.raw_danceability ?? 72));
  const loudVsRef = Number((loudness - refLoud).toFixed(1));

  const sm = result?.studio_metering || feat?.studio_metering || {};
  const ls = sm?.loudness_standard || {};
  const tpInfo = sm?.true_peak || {};
  const spPhase = sm?.stereo_phase || {};
  const mx = sm?.mix_separation_proxy || {};
  const lufsVal = Number(Number(ls.integrated_lufs ?? loudness).toFixed(1));
  const tpDb = Number(Number(tpInfo.true_peak_dbtp ?? -1.0).toFixed(2));
  const phaseCorr = Number(Number(spPhase.phase_correlation ?? 0.75).toFixed(2));
  const low120Side = Number(Number(spPhase.low_120hz_side_pct ?? 10.0).toFixed(1));
  const low120Corr = Number(Number(spPhase.low_120hz_phase_corr ?? 0.85).toFixed(2));
  const vMudDb = Number(Number(mx.vocal_to_mud_db ?? 0.0).toFixed(1));
  const cFocDb = mx.center_vocal_focus_db;
  const punchDb = Number(Number(mx.transient_punch_db ?? 12.0).toFixed(1));
  const isInst = Boolean(result?.is_instrumental);

  return {
    tempo: Math.round(tempo),
    loudness: Number(loudness.toFixed(1)),
    keyName,
    energyPct,
    groovePct,
    subPct: Number(subPct.toFixed(1)),
    lowMudPct: Number(lowMudPct.toFixed(1)),
    midBodyPct: Number(midBodyPct.toFixed(1)),
    presPct: Number(presPct.toFixed(1)),
    airPct: Number(airPct.toFixed(1)),
    lowSum,
    kickHz,
    mudHz,
    boxyHz,
    harshHz,
    sibHz,
    crestDb,
    stereoW,
    scReleaseMs,
    predelayMs,
    dotted8thMs,
    introE,
    verseE,
    chorusE,
    verseDb: Number(verseDb.toFixed(1)),
    chorusDb: Number(chorusDb.toFixed(1)),
    dropJump,
    dbJump,
    dbJumpStr: `${dbJump >= 0 ? '+' : ''}${dbJump.toFixed(1)}dB`,
    refLoud: Number(refLoud.toFixed(1)),
    refGroove,
    loudVsRef,
    loudVsRefStr: `${loudVsRef >= 0 ? '+' : ''}${loudVsRef.toFixed(1)}dB`,
    absLoudGap: Math.abs(loudVsRef).toFixed(1),
    gainBoost1: Math.min(5.5, Math.abs(loudVsRef) * 0.8).toFixed(1),
    gainBoost2: Math.min(4.5, Math.abs(loudVsRef) * 0.85).toFixed(1),
    clickHz: Math.max(1800, harshHz - 600),
    mobilePresHz: Math.max(1800, harshHz - 500),
    narrowTargetW: Math.max(18, stereoW - 12),
    silenceMs: scReleaseMs * 2,
    lufsVal,
    tpDb,
    tpDbStr: `${tpDb >= 0 ? '+' : ''}${tpDb.toFixed(2)}dBTP`,
    tpShortStr: `${tpDb >= 0 ? '+' : ''}${tpDb.toFixed(1)}dBTP`,
    phaseCorr,
    low120Side,
    low120Corr,
    vMudDb,
    vMudStr: `${vMudDb >= 0 ? '+' : ''}${vMudDb.toFixed(1)}dB`,
    cFocDb,
    punchDb,
    isInst,
    pocketOpen: cFocDb == null || Number(cFocDb) <= 8.5,
  };
}

function inferModuleId(item) {
  if (item?.module_id) return item.module_id;
  const hay = `${item?.category || ''} ${item?.ar_summary || ''} ${item?.text || ''}`.toLowerCase();
  if (hay.includes('true peak') || hay.includes('클리핑')) return 'M16_TRUE_PEAK_CLIP';
  if (hay.includes('120hz') || hay.includes('모노 호환') || hay.includes('위상')) return 'M17_LOW_MONO_PHASE';
  if (hay.includes('인스트루멘탈') && hay.includes('포켓')) return 'M18_INSTRUMENTAL_POCKET';
  if (hay.includes('스테레오') || hay.includes('stereo')) return 'M05_NARROW_STEREO';
  if (hay.includes('음압') && (hay.includes('표준') || hay.includes('미달') || hay.includes('loud'))) return 'M08_UNDER_LOUDNESS';
  if (hay.includes('ceiling') || hay.includes('출력')) return 'M09_GAIN_CEILING';
  if (hay.includes('부밍') || hay.includes('저역') || hay.includes('mud')) return 'M01_MUD_LOW';
  if ((hay.includes('보컬') || hay.includes('리드')) && (hay.includes('매몰') || hay.includes('전면') || hay.includes('presence'))) return 'M02_VOCAL_BURIED';
  if (hay.includes('치찰') || hay.includes('sibil')) return 'M04_SIBILANCE';
  if (hay.includes('피로') || hay.includes('하쉬') || hay.includes('harsh')) return 'M03_HARSH_HIGH';
  if (hay.includes('트랜지언트') || hay.includes('드럼 어택') || hay.includes('킥')) return 'M06_WEAK_TRANSIENT';
  if (hay.includes('과압축') || hay.includes('crest')) return 'M07_OVER_COMPRESSED';
  if (hay.includes('후렴') || hay.includes('기승전결')) return 'M10_FLAT_CHORUS';
  if (hay.includes('그루브') || hay.includes('당김음') || hay.includes('포켓')) return 'M11_WEAK_GROOVE';
  if (hay.includes('초저역') || hay.includes('808') || hay.includes('서브')) return 'M12_SUB_EXCESS';
  if (hay.includes('공기감') || hay.includes('air')) return 'M13_AIR_DEFICIENCY';
  if (hay.includes('인트로') || hay.includes('intro')) return 'M14_INTRO_HOOK';
  if (item?.status === 'good' || hay.includes('스펙트럼') || hay.includes('완성도')) return 'M15_CHART_READY_STRENGTH';
  return 'M15_CHART_READY_STRENGTH';
}

function buildModuleMap(m) {
  return {
    M01_MUD_LOW: {
      category: `🎛️ Low-Mid Mud Cleanup & Melody Clarity (${m.mudHz}Hz · Low ${m.lowSum}%)`,
      expected_gain: '+5.8%p',
      delta_badge: `Low Share ${m.lowSum}% (Target 16~42%) · Resonance ${m.mudHz}Hz`,
      ar_summary: `Buildup around ${m.mudHz}Hz in the opening 15s short-form hook is masking vocal melody clarity. Clearing this low-mid fog immediately sharpens hook memorability and commercial punch.`,
      daw_presets: {
        logic: `Channel EQ: Dynamic cut at ${m.mudHz}Hz (-3.0dB, Q=2.8) | Sidechain Compressor release ${m.scReleaseMs}ms`,
        cubase: `Frequency 2: Dynamic band ${m.mudHz}Hz (-3.2dB, Q=2.8) | Master Side 110Hz HPF`,
        ableton: `EQ Eight (M/S Mode): Side 110Hz HPF, Mid ${m.mudHz}Hz -2.8dB | Glue Comp sidechain ${m.scReleaseMs}ms`,
        fl: `Fruity Parametric EQ 2: ${m.mudHz}Hz cut -3.0dB | Fruity Limiter sidechain ${m.scReleaseMs}ms`,
        free: `TDR Nova (Free): Dynamic -3.0dB at ${m.mudHz}Hz (Q=2.8) + Mid 30Hz / Side 110Hz HPF`,
      },
      steps: [
        `Dynamic EQ Cut: Attenuate ${m.mudHz}Hz (Q=2.8) on bass & synth buses by -2.8dB to -3.5dB dynamically.`,
        `Kick / Bass Separation: Sidechain bass to kick (${m.kickHz}Hz) with a ${m.scReleaseMs}ms release (1/16 note at ${m.tempo} BPM).`,
        `Sub-Phase Cleanup: Apply a 24dB/oct HPF at 30Hz on Mid and 110Hz on Side across the master bus.`,
      ],
    },
    M02_VOCAL_BURIED: {
      category: `🎤 Lead Vocal Front Placement & Lyric Clarity (Presence ${m.presPct}%)`,
      expected_gain: '+5.5%p',
      delta_badge: `Vocal Presence ${m.presPct}% (Target 18~40%)`,
      ar_summary: `Listeners latch onto the vocal topline first. Backing instruments around ${m.boxyHz}Hz are currently pushing the vocal half a step back—pulling the lead forward lifts chart potential.`,
      daw_presets: {
        logic: `Channel EQ: Duck ${m.boxyHz}Hz (-2.2dB) on music bus | Vocal +1.5dB @ ${m.harshHz}Hz + ChromaVerb Pre-delay ${m.predelayMs}ms`,
        cubase: `Frequency 2: Dynamic sidechain duck ${m.boxyHz}Hz (-2.2dB) from Lead Vocal | REVerence Pre-delay ${m.predelayMs}ms`,
        ableton: `EQ Eight: Carve ${m.boxyHz}Hz (-2.0dB) on inst bus | Echo/Reverb Pre-delay ${m.predelayMs}ms`,
        fl: `Maximus + Fruity Parametric EQ 2: Sidechain duck ${m.boxyHz}Hz (-2.2dB) + Vocal 11kHz shelf +1.8dB`,
        free: `TDR Nova (Free): Sidechain music bus ${m.boxyHz}Hz (-2.2dB) from vocal + Valhalla Supermassive ${m.predelayMs}ms`,
      },
      steps: [
        `Instrumental Pocket Ducking: Dynamically duck inst bus at ${m.boxyHz}Hz (Q=1.8, -2.2dB) and ${m.harshHz}Hz (Q=2.2, -1.8dB) keyed by vocal.`,
        `Vocal Air Lift: Boost lead vocal +1.5dB around ${m.harshHz}Hz (Q=1.2) and +1.8dB on an 11kHz high shelf.`,
        `Consonant Articulation: Set vocal reverb pre-delay to ${m.predelayMs}ms so initial lyrics cut through cleanly.`,
      ],
    },
    M03_HARSH_HIGH: {
      category: `⚡ Upper-Mid Harshness (${m.harshHz}Hz) Control & Streaming Comfort`,
      expected_gain: '+4.2%p',
      delta_badge: `Upper-Mid Share ${m.presPct}% (Target 18~40%) · Peak ${m.harshHz}Hz`,
      ar_summary: `Sharp resonances near ${m.harshHz}Hz can cause ear fatigue at high volume and hurt replay retention. Smoothing the upper mids makes long listening sessions much cleaner.`,
      daw_presets: {
        logic: `Multipressor / Channel EQ: Dynamic taming at ${m.harshHz}Hz (Q=4.0, -2.2dB) | Adaptive Limiter 4x Oversampling`,
        cubase: `Frequency 2: Dynamic notch ${m.harshHz}Hz (-2.2dB, Q=4.0) + Magneto warmth around ${m.mudHz + 40}Hz`,
        ableton: `EQ Eight + Saturator: Tame ${m.harshHz}Hz (-2.2dB) | Subtle Analog Clip warmth at ${m.mudHz + 40}Hz`,
        fl: `Fruity Parametric EQ 2 + Maximus: Tame ${m.harshHz}Hz resonance (-2.2dB) | Fruity Limiter oversampled TP ceiling`,
        free: `TDR Nova (Free): Tight dynamic band ${m.harshHz}Hz (Q=4.0, -2.2dB) + TDR VOS SlickEQ analog stage`,
      },
      steps: [
        `Resonance Control: Trigger dynamic EQ attenuation of -2.2dB at ${m.harshHz}Hz (Q=4.0) only when harsh peaks hit.`,
        `Harmonic Balance: Add subtle tape saturation around ${m.mudHz + 40}Hz to keep midrange warmth intact.`,
        `True-Peak Guard: Enable 4x oversampling on the final limiter to avoid upper-mid transient distortion.`,
      ],
    },
    M04_SIBILANCE: {
      category: `🐍 Vocal & Cymbal Sibilance (${m.sibHz}Hz) Precision De-Essing`,
      expected_gain: '+4.1%p',
      delta_badge: `Sibilance Peak ${m.sibHz}Hz · Air ${m.airPct}% (Target 6~22%)`,
      ar_summary: `Piercing "S/T/Ch" transients around ${m.sibHz}Hz jump out harshly on smartphone speakers. Tightening sibilance instantly elevates vocal polish to commercial release quality.`,
      daw_presets: {
        logic: `DeEsser 2: Split-band centered at ${m.sibHz}Hz (-3.8dB max GR) | ChromaVerb LPF 6.5kHz on return`,
        cubase: `DeEsser: Narrow band ${m.sibHz}Hz (-3.5dB GR) + Frequency 2 sidechain hi-hat ducking`,
        ableton: `Multiband Dynamics: High band ${m.sibHz}Hz split de-ess (-3.5dB) | Reverb input LPF 6.5kHz`,
        fl: `Maximus De-esser Narrow Band (${m.sibHz}Hz): -3.8dB GR | Fruity Reeverb 2 High Cut 6.5kHz`,
        free: `TDR Nova (Free): Fast attack/release dynamic cut at ${m.sibHz}Hz (-3.8dB) + Reverb LPF 6.5kHz`,
      },
      steps: [
        `Split-Band De-Essing: Set de-esser threshold around ${m.sibHz}Hz (5.5~9kHz range) for up to -3.8dB gain reduction.`,
        `Cymbal Sidechain: Duck hi-hat/overhead bus around ${m.sibHz}Hz by -2.0dB whenever vocal consonants hit.`,
        `Reverb Pre-Filter: Insert a 6.5kHz low-pass filter before vocal reverb sends to keep sibilance dry.`,
      ],
    },
    M05_NARROW_STEREO: {
      category: `🌌 Wide Stereo Scale Expansion (Current Width ${m.stereoW}%)`,
      expected_gain: '+4.5%p',
      delta_badge: `Stereo Width ${m.stereoW}% (Target 24~58%)`,
      ar_summary: `The soundstage sits too close to the center, missing the wide three-dimensional polish of commercial hits. Opening the chorus left-right spread immediately expands the track's perceived size and immersion.`,
      daw_presets: {
        logic: `Direction Mixer (Spread +15%) | Channel EQ Side High Shelf +2.0dB @ 8.5kHz | Dotted 8th Echo ${m.dotted8thMs}ms (14%)`,
        cubase: `Frequency 2 (Side Mode +2.0dB @ 8.5kHz) | StereoEnhancer + REVerence Pre-delay ${m.predelayMs}ms`,
        ableton: `Utility (Width 118%, Bass Mono 120Hz) | EQ Eight Side +2.0dB @ 8.5kHz | Echo ${m.dotted8thMs}ms`,
        fl: `Fruity Stereo Shaper: M/S split Side +2.5dB boost | Fruity Reeverb 2: Stereo Sep +25%, Pre-delay ${m.predelayMs}ms`,
        free: `Wider (Free, +22% width on doubles) + TDR Nova Side +2.0dB @ 8.5kHz + Supermassive ${m.predelayMs}ms`,
      },
      steps: [
        `Mid/Side EQ: Apply a +2.0dB high shelf above 8.5kHz on the master Side channel for open stereo air.`,
        `Tempo-Synced Ambience: Blend ${m.predelayMs}ms pre-delay reverb and ${m.dotted8thMs}ms dotted-8th delay at 14% on chorus doubles.`,
        `Chorus Panning: Pan backing vocals and ambient pads >=65% L/R so the center lead vocal stays crisp and isolated.`,
      ],
    },
    M06_WEAK_TRANSIENT: {
      category: `🥁 Drum Attack Punch & Short-Form Groove Lift (Kick ${m.kickHz}Hz)`,
      expected_gain: '+5.2%p',
      delta_badge: `Kick Focus ${m.kickHz}Hz · Your Groove ${m.groovePct}% (Ref ${m.refGroove}%)`,
      ar_summary: `In 15s Reels & TikTok clips, initial drum snap makes listeners nod instantly. Drum transients sit softer than the reference (${m.refGroove}% groove)—sharpening attack will raise viral impact.`,
      daw_presets: {
        logic: `Enveloper: Drum Bus Attack +3.5dB, Release -1.5dB | Compressor fast sidechain (${m.scReleaseMs}ms) on bass`,
        cubase: `EnvelopeShaper: Drum Attack +3.5dB | VintageCompressor bass sidechain ${m.scReleaseMs}ms`,
        ableton: `Drum Buss: Transient +0.35, Boom ${m.kickHz}Hz +2.0dB | Glue Comp sidechain ${m.scReleaseMs}ms`,
        fl: `Transient Processor: Attack +35%, Release -15% | Fruity Parametric EQ 2: ${m.kickHz}Hz +2dB & ${m.clickHz}Hz +1.5dB`,
        free: `Klanghelm MJUC jr. + TDR VOS SlickEQ: ${m.kickHz}Hz punch +2dB & ${m.clickHz}Hz click +1.5dB`,
      },
      steps: [
        `Transient Shaper: Boost drum bus Attack by +3.5dB and tighten Sustain by -1.5dB for crisp snap.`,
        `Kick Harmonics: Add +2.0dB at ${m.kickHz}Hz punch and +1.5dB click presence at ${m.clickHz}Hz for phone speakers.`,
        `Precision Sidechain: Duck bass cleanly against kick transients using a tight ${m.scReleaseMs}ms release.`,
      ],
    },
    M07_OVER_COMPRESSED: {
      category: `⚠️ Ease Limiter Over-Compression (Crest ${m.crestDb}dB) & Restore Dynamics`,
      expected_gain: '+3.9%p',
      delta_badge: `Crest Factor ${m.crestDb}dB (Target 7.5~11.5dB)`,
      ar_summary: `Pushing loudness too hard has squashed the waveform, squeezing life and groove out of the mix. Streaming platforms normalize playback anyway—backing off limiting brings back punch and bounce.`,
      daw_presets: {
        logic: `Adaptive Limiter: Reduce input gain -1.5dB (cap GR at -3.0dB) | Soft Clipper pre-stage -1.5dB peaks`,
        cubase: `Maximizer: Lower Optimize/Input -1.5dB (max GR -3.0dB) | Restore drum dynamic micro-transients`,
        ableton: `Saturator (Soft Clip -1.5dB peaks) -> Limiter Gain back off -1.5dB (max -3.0dB GR)`,
        fl: `Fruity Soft Clipper (-1.5dB pre-shave) -> Maximus/Limiter max -3.0dB GR`,
        free: `LoudMax (Free): Raise Threshold +1.5dB so GR stays above -3.0dB + gentle bus dynamic recovery`,
      },
      steps: [
        `Ease Limiter Drive: Trim master input gain by 1.5dB so limiter Gain Reduction never exceeds -3.0dB.`,
        `Multiband Upward Recovery: Add subtle +1.5dB dynamic expansion around ${m.kickHz}Hz kick and snare mids.`,
        `Split Peak Control: Shave 1.5dB of stray peaks with a soft clipper before the final limiter.`,
      ],
    },
    M08_UNDER_LOUDNESS: {
      category: `🎚️ Commercial Chart Loudness Alignment (Yours ${m.loudness}dB vs Ref ${m.refLoud}dB)`,
      expected_gain: '+5.3%p',
      delta_badge: `Loudness ${m.loudness}dB (${m.loudVsRefStr} vs Ref) · Crest ${m.crestDb}dB`,
      ar_summary: `Playing next to a commercial hit (${m.refLoud}dB), your track (${m.loudness}dB) drops in perceived weight like an unmastered demo. Bringing up master density to chart standards restores competitive impact.`,
      daw_presets: {
        logic: `Studio VCA Comp (2:1, 30ms Atk, ${m.scReleaseMs}ms Rel, 2dB GR) -> Adaptive Limiter +${m.gainBoost1}dB @ -1.0dBTP`,
        cubase: `Tube Comp (2:1, 2dB Glue GR) -> Maximizer Modern Mode +${m.gainBoost1}dB -> Out -1.0dBTP`,
        ableton: `Glue Comp (2:1, Soft Clip ON, 2dB GR) -> Limiter Gain +${m.gainBoost1}dB, Ceiling -1.0dB`,
        fl: `Fruity Soft Clipper (-2dB peaks) -> Maximus Master Band +${m.gainBoost1}dB gain @ -1.0dBTP ceiling`,
        free: `Klanghelm MJUC jr. (2dB glue GR) -> LoudMax (Free) push +${m.gainBoost1}dB toward ${m.refLoud}dB @ -1.0dB`,
      },
      steps: [
        `Clipper + Limiter 2-Stage Chain: Shave 2.0dB transient peaks with a soft clipper, then push limiter +${m.gainBoost1}dB.`,
        `Master Bus Glue: Compress master bus gently (Ratio 2:1, Attack 30ms, Release ${m.scReleaseMs}ms) for ~2.0dB glue.`,
        `Target Alignment: Lock True Peak ceiling at -1.0dBTP while matching density near ${m.refLoud}dB.`,
      ],
    },
    M09_GAIN_CEILING: {
      category: `🔊 Restore Master Output Ceiling (${m.loudness}dB · Density Already Healthy)`,
      expected_gain: '+3.6%p',
      delta_badge: `Loudness ${m.loudVsRefStr} · Crest ${m.crestDb}dB (Chart Density Match)`,
      ar_summary: `Your mix balance and compression density already match commercial standards—only the final export ceiling sits low. Raising clean output gain brings you to chart volume with zero tonal loss.`,
      daw_presets: {
        logic: `Adaptive Limiter: Boost Output Gain +${m.gainBoost2}dB with -1.0dBTP ceiling + Channel EQ ${m.mudHz}Hz -1.5dB`,
        cubase: `Maximizer: Raise clean output +${m.gainBoost2}dB toward ${m.refLoud}dB @ -1.0dBTP`,
        ableton: `Limiter: Increase Gain +${m.gainBoost2}dB, Ceiling -1.0dBTP, Lookahead 3ms`,
        fl: `Maximus: Raise clean Post Gain +${m.gainBoost2}dB while keeping True Peak Ceiling at -1.0dBTP`,
        free: `LoudMax (Free): Lower Threshold by ${m.gainBoost2}dB with ISP ON and Output -1.0dB`,
      },
      steps: [
        `Clean Gain Recovery: Push final limiter Output/Gain by +${m.gainBoost2}dB without adding extra compression.`,
        `Low-End Headroom Guard: Gently dip ${m.mudHz}Hz (-1.5dB) so added gain doesn't distort.`,
        `A/B Level Match: Compare against ${m.refLoud}dB chart loudness while holding True Peak at -1.0dBTP.`,
      ],
    },
    M10_FLAT_CHORUS: {
      category: `📈 Chorus Drop Impact & Dynamic Contrast (${m.dbJumpStr})`,
      expected_gain: '+5.6%p',
      delta_badge: `Verse (${m.verseDb}dB) → Chorus (${m.chorusDb}dB) Delta ${m.dbJumpStr}`,
      ar_summary: `The energy jump from verse to chorus is too subtle for listeners to feel the main drop. A half-beat silence gap plus wide chorus vocal doubles will ignite the 15s short-form hook.`,
      daw_presets: {
        logic: `Automation: Verse width ${m.narrowTargetW}% -> Pre-chorus mute ${m.silenceMs}ms -> Chorus doubles +2dB & Side +1.5dB`,
        cubase: `Automation Track: Narrow verse stereo -> ${m.silenceMs}ms drop gap -> Chorus Side +1.5dB`,
        ableton: `Utility Automation: Verse Width ${m.narrowTargetW}% -> ${m.silenceMs}ms drum mute -> Chorus 115% width`,
        fl: `Fruity Stereo Shaper Automation: Verse tight center -> Chorus drop +2dB doubles & wide Side`,
        free: `Wider + Volume Automation: Tighten verse width to ${m.narrowTargetW}% -> Mute ${m.silenceMs}ms before chorus drop`,
      },
      steps: [
        `Verse Contraction: Thin hi-hats/sub pads in the verse and narrow stereo width to ${m.narrowTargetW}% for contrast.`,
        `Pre-Drop Silence Gap: Mute drums & reverb tails for ${m.silenceMs}ms (half beat) right before the chorus hits.`,
        `Full Chorus Impact: Hit beat 1 with a ${m.kickHz}Hz sub-drop + +2.0dB L/R vocal doubles + +1.5dB Side lift.`,
      ],
    },
    M11_WEAK_GROOVE: {
      category: `🕺 ${m.tempo} BPM Rhythm Pocket & Syncopated Bounce Lift (Groove ${m.groovePct}%)`,
      expected_gain: '+4.3%p',
      delta_badge: `${m.tempo} BPM · Groove ${m.groovePct}% (Ref ${m.refGroove}%)`,
      ar_summary: `Compared to chart tracks (${m.refGroove}% groove), your rhythm sits too straight on the grid. Adding subtle swing and ghost notes gives the beat an addictive head-nod pocket.`,
      daw_presets: {
        logic: `Quantize Swing +8% on 16th hats + Ghost snare (${m.scReleaseMs}ms pre-hit) + Bass delay +6ms lay-back`,
        cubase: `Groove Quantize 8% Swing + Velocity variation (70~118) on hats + Bass TrackDelay +6ms`,
        ableton: `16th Groove Pool Swing 8% + Ghost snare (${m.scReleaseMs}ms early) + Bass Track Delay +6ms`,
        fl: `Channel Rack Swing +8% + Velocity humanize on hi-hats + Bass shift +6ms behind kick`,
        free: `Add 6~10% swing on 16th percussion, ghost rimshot ${m.scReleaseMs}ms before snare, and +6ms bass pocket`,
      },
      steps: [
        `Velocity & Swing: Vary 16th hi-hat/shaker velocities (70~118) with 6~10% swing for human bounce.`,
        `Ghost Notes: Tuck a soft ghost snare/rimshot one 16th note (${m.scReleaseMs}ms) before main snare hits.`,
        `Bass Lay-Back Pocket: Nudge bass notes 5~8ms behind the kick transient for tighter groove lock.`,
      ],
    },
    M12_SUB_EXCESS: {
      category: `🔊 Sub-Bass Headroom Control (${m.kickHz}Hz & Below · ${m.subPct}%)`,
      expected_gain: '+4.0%p',
      delta_badge: `Sub-Bass (20~90Hz) Share ${m.subPct}% (Target 14~25%)`,
      ar_summary: `Excess sub-bass is eating up limiter headroom, starving vocals and mids of loudness. Trimming invisible sub weight lets the entire track hit harder and cleaner.`,
      daw_presets: {
        logic: `Channel EQ 32Hz 24dB/oct HPF + Overdrive subtle 110~180Hz harmonics + Direction Mixer 120Hz Mono`,
        cubase: `Frequency 2 32Hz HPF (24dB/oct) + Magneto bass saturation + Imager <120Hz Mono`,
        ableton: `EQ Eight 32Hz 4x HPF + Saturator 110~180Hz harmonics + Utility Bass Mono 120Hz`,
        fl: `Fruity Parametric EQ 2 32Hz Steep 8 HPF + Maximus Low Band 100% Mono (<120Hz)`,
        free: `TDR Nova 32Hz HPF + Subtle 110~180Hz harmonic saturation + Mono everything below 120Hz`,
      },
      steps: [
        `Tighten Sub Tail: High-pass at 32Hz (24dB/oct) and shorten ${m.kickHz}Hz sub sustain under ${m.silenceMs}ms.`,
        `Upper-Bass Harmonics: Trim 50Hz by -2.0dB while boosting 110~180Hz 2nd/3rd harmonics for phone translation.`,
        `Low-End Mono Lock: Force everything below 120Hz to 100% Mono for club & phase stability.`,
      ],
    },
    M13_AIR_DEFICIENCY: {
      category: `✨ Top-End Air (10kHz+ · ${m.airPct}%) & Studio Sheen Boost`,
      expected_gain: '+3.8%p',
      delta_badge: `Top-End Air Share ${m.airPct}% (Target 6.0~14%)`,
      ar_summary: `Lack of top-end breath and cymbal sparkle (${m.airPct}% Air) makes the mix sound slightly veiled. Opening 10kHz+ air instantly adds major-studio clarity and sheen.`,
      daw_presets: {
        logic: `Vintage Tube EQ (Pultec): +2.0dB @ 11kHz on Vocal & Master Side + ChromaVerb Plate 8% (${m.predelayMs}ms)`,
        cubase: `Frequency 2: Side & Vocal +2.0dB High Shelf @ 11kHz + REVerence Bright Plate 8%`,
        ableton: `EQ Eight: Side & Vocal +2.0dB @ 11kHz + ${m.mudHz}Hz -1.8dB unmask + Plate Reverb 8%`,
        fl: `Fruity Parametric EQ 2: Vocal & Master Side +2.0dB @ 11kHz + Bright Plate 8% (${m.predelayMs}ms)`,
        free: `TDR VOS SlickEQ (Free): +2.0dB Air Shelf @ 11kHz + Valhalla Supermassive ${m.predelayMs}ms @ 8%`,
      },
      steps: [
        `Air High Shelf: Add a smooth +2.0dB shelf around 11kHz on lead vocals and the master Side channel.`,
        `Unmask Upper Harmonics: Cut ${m.mudHz}Hz low-mid resonance by -1.8dB so high harmonics breathe naturally.`,
        `Shimmer Layer: Blend 8% bright plate reverb (${m.predelayMs}ms pre-delay) behind chorus vocals.`,
      ],
    },
    M14_INTRO_HOOK: {
      category: `⏱️ First-5-Second Skip Prevention & Signature Hook (${m.introE}% Intro)`,
      expected_gain: '+4.4%p',
      delta_badge: `Intro Energy ${m.introE}% → Chorus ${m.chorusE}%`,
      ar_summary: `40% of streaming listeners decide whether to skip within the first 7 seconds. Your intro (${m.introE}%) opens gently—teasing a signature sound or filtered vocal hook in the first 3 seconds protects retention.`,
      daw_presets: {
        logic: `Arrangement: Place filtered chorus vocal hook at 0:00~0:04 + Reverse Reverb tail (${m.dotted8thMs}ms) into Verse`,
        cubase: `Track Edit: Tease 1-bar chorus vocal intro + Keep pre-vocal intro under 14s (<=4 bars)`,
        ableton: `Intro Teaser: Filter 1-bar chorus vocal at 0:00 + ${m.dotted8thMs}ms reverse swell before Beat 1`,
        fl: `Playlist Edit: Place filtered vocal hook at 0:00~0:04 + ${m.dotted8thMs}ms reverse reverb transition`,
        free: `Arrange a filtered 1-bar chorus teaser at 0:00~0:04 and enter main vocals within 4 bars (<14s)`,
      },
      steps: [
        `Teaser Hook: Filter 1 bar of your chorus topline and place it right at 0:00~0:04 to hook listeners immediately.`,
        `Transition Swell: Lead into Verse 1 with a ${m.dotted8thMs}ms reverse reverb tail or subtle riser.`,
        `Tighten Intro Length: Keep the instrumental intro under 14 seconds (within 4 bars) before main vocals enter.`,
      ],
    },
    M15_CHART_READY_STRENGTH: {
      category: m.isInst
        ? `✅ Instrumental Master Spectrum & ${m.keyName} Balance Solid`
        : `✅ Commercial Chart Spectrum & ${m.keyName} Master Readiness Solid`,
      expected_gain: 'Peak Ready (+2.0%p polish)',
      delta_badge: m.isInst
        ? `Low ${m.lowSum}% · Lead Presence ${m.presPct}% · Crest ${m.crestDb}dB`
        : `Low ${m.lowSum}% · Vocal Presence ${m.presPct}% · Crest ${m.crestDb}dB`,
      ar_summary: m.isInst
        ? `On an instrumental basis, your arrangement density, frequency balance, and ${m.tempo} BPM groove sit solidly inside commercial targets.`
        : `Sonic density, frequency balance, and your ${m.tempo} BPM groove sit solidly inside commercial chart targets. Release-ready tier—focus promo on the 15s short-form hook.`,
      daw_presets: {
        logic: `Final Master Check: Direction Mixer 95Hz Bass Mono + Adaptive Limiter -1.0dBTP + Chorus Side +1.0dB`,
        cubase: `Final Master Check: Frequency 2 M/S (95Hz Mono) + Maximizer -1.0dBTP + Chorus +1.0dB width`,
        ableton: `Final Master Check: Utility Bass Mono 95Hz ON + Limiter Ceiling -1.0dBTP + 52ms predelay chorus lift`,
        fl: `Final Master Check: Maximus (<95Hz Mono, -1.0dBTP ceiling) + Chorus Side +1.0dB automation`,
        free: `Final Master Check: Mono <95Hz + LoudMax -1.0dBTP + Supermassive (${m.predelayMs}ms) chorus width lift`,
      },
      steps: [
        `Chorus Space Polish: Automate ${m.predelayMs}ms pre-delay reverb and +1.0dB Side lift as the killing hook drops.`,
        `Sub-Phase Final Check: Confirm mono compatibility below ${m.kickHz}Hz and keep True Peak safely at -1.0dBTP.`,
        `Mobile Translation: Preserve ${m.mobilePresHz}Hz harmonics so your ${m.groovePct}% groove cuts cleanly on phone speakers.`,
      ],
    },
    M16_TRUE_PEAK_CLIP: {
      category: `⚡ Prevent True Peak (${m.tpShortStr}) Inter-Sample Clipping`,
      expected_gain: '+3.7%p',
      delta_badge: `True Peak ${m.tpDbStr} (Target <= -1.0dBTP) · ${m.lufsVal} LUFS`,
      ar_summary: `Your peak reaches ${m.tpDbStr} above 0dBTP, risking harsh high-frequency distortion and AI/limiter grit after Spotify/YouTube AAC & Opus transcoding.`,
      daw_presets: {
        logic: `Adaptive Limiter: Set Out Ceiling to -1.0dBTP with True Peak Detection ON`,
        cubase: `Maximizer: Set Output -1.0dBTP + Soft Clip 1.2dB before final limiter`,
        ableton: `Limiter: Ceiling -1.0dBTP + Glue Compressor Soft Clip pre-stage`,
        fl: `Fruity Limiter: Ceiling -1.0dB + Maximus True Peak safety trim`,
        free: `LoudMax: Output -1.0dBTP with Inter-Sample Peak (ISP) enabled`,
      },
      steps: [
        `Set Limiter Ceiling: Lock Master Limiter Output Ceiling to -1.0dBTP with 4x oversampling.`,
        `Shave Transient Spikes: Use a soft clipper (-1.2dB) on snare/hi-hat peaks without losing ${m.lufsVal} LUFS loudness.`,
        `Codec Check: Audition AAC/MP3 bounce after lowering ceiling to verify clean top-end.`,
      ],
    },
    M17_LOW_MONO_PHASE: {
      category: `🧭 Tighten Sub-120Hz Mono Phase Compatibility (Side ${m.low120Side}%)`,
      expected_gain: '+4.2%p',
      delta_badge: `Sub-120Hz Side ${m.low120Side}% · Low Phase Corr ${m.low120Corr} (Target >=0.75)`,
      ar_summary: `Stereo energy below 120Hz is spreading wide, which can thin out your kick and bass or cause phase cancellation on mono phone and club speakers.`,
      daw_presets: {
        logic: `Direction Mixer: Split crossover 115Hz, Bass Spread 0% (Mono)`,
        cubase: `Frequency 2 (M/S Mode): Side band 120Hz HPF 24dB/oct`,
        ableton: `Utility: Enable Bass Mono at 120Hz`,
        fl: `Maximus: Low band (<120Hz) Stereo Separation 100% Merged`,
        free: `TDR Nova (M/S): High-pass Side channel at 120Hz 24dB/oct`,
      },
      steps: [
        `Lock Bass Mono: High-pass the Side channel below 110~120Hz on your master M/S EQ or imager.`,
        `Clean Low Reverb/Chorus: High-pass stereo FX returns at 150Hz on bass and kick (${m.kickHz}Hz).`,
        `Stabilize Correlation: Keep full-band M/S correlation (${m.phaseCorr}) comfortably between 0.45 and 0.85.`,
      ],
    },
    M18_INSTRUMENTAL_POCKET: {
      category: `🎹 Instrumental (No Vocals) · ${m.pocketOpen ? 'Open Vocal Pocket Ready' : 'Clear 1.2-4.2kHz Pocket Recommended'} (${m.lufsVal} LUFS)`,
      expected_gain: 'Instrumental Audit',
      delta_badge: `Pocket/Mud ${m.vMudStr} · True Peak ${m.tpShortStr} · ${m.lufsVal} LUFS`,
      ar_summary: m.isInst
        ? (m.pocketOpen
            ? `No lead vocals detected. Your center 1.2-4.2kHz pocket has clean breathing room for adding a vocal topline or releasing as a standalone beat.`
            : `No lead vocals detected, and lead synths/guitars occupy the center 1.2-4.2kHz pocket heavily—carve 2-3dB if you plan to record vocals on top.`)
        : `Instrumental pocket and master headroom audit (${m.lufsVal} LUFS, True Peak ${m.tpDbStr}).`,
      daw_presets: {
        logic: `Channel EQ: Dynamic pocket dip (-2.0dB @ 1.5~3.5kHz if adding vocals) + Limiter -1.0dBTP`,
        cubase: `Frequency 2: Carve center 1.5~3.5kHz (-2.0dB) for topline + Maximizer -1.0dBTP`,
        ableton: `EQ Eight: Gentle center pocket dip + Limiter -1.0dBTP + Bass Mono 120Hz`,
        fl: `Parametric EQ 2: Mid-band pocket space + Maximus -1.0dBTP`,
        free: `TDR Nova: Dynamic center dip 1.5~3.5kHz + LoudMax -1.0dBTP`,
      },
      steps: [
        m.pocketOpen
          ? `Adding Vocals: Your center vocal pocket is already open—keep ${m.boxyHz}Hz clean so vocals sit forward effortlessly.`
          : `Adding Vocals: Dynamically dip center synths/guitars by -1.8 to -2.5dB across 1.2-4.2kHz to make room for a topline.`,
        `Standalone Release: Align loudness (${m.lufsVal} LUFS) toward ${m.refLoud}dB reference and cap True Peak (${m.tpDbStr}) at -1.0dBTP.`,
        `Low-End & Hook Check: Keep sub-120Hz mono (${m.low120Side}% side) and emphasize the 15s highlight transition.`,
      ],
    },
  };
}

export function localizeFeedbackItemEn(item, result, dawId = 'logic') {
  if (!item) return null;
  const m = extractMetrics(result);
  const modMap = buildModuleMap(m);
  const modId = inferModuleId(item);
  const spec = modMap[modId] || modMap.M15_CHART_READY_STRENGTH;
  const dawKey = spec.daw_presets?.[dawId] ? dawId : 'logic';
  return {
    ...item,
    module_id: modId,
    category: spec.category,
    expected_gain: spec.expected_gain,
    delta_badge: spec.delta_badge,
    ar_summary: spec.ar_summary,
    daw_line: spec.daw_presets[dawKey],
    steps: spec.steps,
  };
}

export function localizeVocalMatchEn(vocal, result) {
  const feat = result?.extracted_features || {};
  const dancePct = Math.round(Number(feat.danceability ?? 0.65) * 100);
  const energyPct = Math.round(Number(feat.energy ?? 0.65) * 100);
  const rawTone = String(vocal?.tone || '').toLowerCase();

  if (rawTone.includes('싱잉랩') || rawTone.includes('singing-rap') || rawTone.includes('펀치')) {
    return {
      tone: 'Groovy Singing-Rap & Low-Mid Punch Vocal',
      artists: 'Lil Wayne, Drake, Jay Park, DEAN, The Weeknd style',
      reason: 'Dense low-mid rhythmic pockets and crisp beat attacks pair best with laid-back rap cadences or auto-tuned melodic rap hooks.',
    };
  }
  if (rawTone.includes('에어리') || rawTone.includes('팔세토') || rawTone.includes('airy')) {
    return {
      tone: 'Trendy Airy Falsetto & Rhythmic Pop Vocal',
      artists: 'NewJeans (Hanni), Jung Kook, Sabrina Carpenter style',
      reason: `High groove (${dancePct}%) and bright upper harmonics shine brightest with light, agile vocals built for short-form replay.`,
    };
  }
  if (rawTone.includes('브레스') || rawTone.includes('인디') || rawTone.includes('breath')) {
    return {
      tone: 'Intimate Low-Mid Breath & Indie Storyteller Vocal',
      artists: 'IU, Yerin Baek, 10CM, Bruno Major style',
      reason: 'Minimal instrumentation lets subtle vocal breath, natural texture, and spatial reverb carry emotional immersion.',
    };
  }
  if (rawTone.includes('하이노트') || rawTone.includes('벨팅') || rawTone.includes('파워풀')) {
    return {
      tone: 'Powerful Belting High-Note & Bright Rock/Pop Vocal',
      artists: 'DAY6, TAEYEON, Dua Lipa style',
      reason: `Strong chest-voice projection is ideal for breaking cleanly through your ${energyPct}% chorus energy wall.`,
    };
  }
  return {
    tone: 'Modern Commercial Pop Vocal',
    artists: 'Current Billboard & Global Chart Leaders',
    reason: `Matched to your track's ${Math.round(Number(feat.tempo ?? 120))} BPM pocket and ${energyPct}% energy balance for maximum hook impact.`,
  };
}

export function localizeRefSpecsEn(refOrSpecs) {
  if (!refOrSpecs) return '-6.5dB Loudness · 74%+ Groove';
  if (typeof refOrSpecs === 'object') {
    const t = refOrSpecs;
    if (t.bpm != null && t.raw_loudness != null && t.raw_energy != null && t.raw_danceability != null) {
      return `${Math.round(Number(t.bpm))} BPM · Loudness ${Number(t.raw_loudness).toFixed(1)}dB · Energy ${Math.round(Number(t.raw_energy))}% · Groove ${Math.round(Number(t.raw_danceability))}%`;
    }
    return localizeRefSpecsEn(t.ref_specs || '');
  }
  return String(refOrSpecs)
    .replace(/음압\s*/g, 'Loudness ')
    .replace(/에너지\s*/g, 'Energy ')
    .replace(/그루브\s*/g, 'Groove ');
}
