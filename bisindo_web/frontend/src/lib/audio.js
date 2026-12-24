let sharedAudioCtx = null;

function getAudioContext() {
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtx) return null;
  if (!sharedAudioCtx || sharedAudioCtx.state === 'closed') {
    sharedAudioCtx = new AudioCtx();
  }
  if (sharedAudioCtx.state === 'suspended') {
    sharedAudioCtx.resume().catch(() => {});
  }
  return sharedAudioCtx;
}

export function playChime(freq = 720, duration = 0.085) {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(0.05, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  } catch (_) {}
}

/**
 * Efek suara "pop" lembut berbasis Web Audio API untuk mini-game Pecahkan Balon BISINDO.
 * variant: 'normal' | 'correct' | 'bonus' | 'wrong' | 'ood'
 */
export function playPopSound(variant = 'normal', combo = 0) {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;
    const now = ctx.currentTime;

    if (variant === 'bonus') {
      [740, 1108].forEach((f, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        const t0 = now + idx * 0.045;
        osc.frequency.setValueAtTime(f, t0);
        osc.frequency.exponentialRampToValueAtTime(f * 1.25, t0 + 0.11);
        gain.gain.setValueAtTime(0.055, t0);
        gain.gain.exponentialRampToValueAtTime(0.001, t0 + 0.12);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(t0);
        osc.stop(t0 + 0.125);
      });
      return;
    }

    if (variant === 'wrong' || variant === 'ood') {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(variant === 'ood' ? 165 : 210, now);
      osc.frequency.exponentialRampToValueAtTime(85, now + 0.1);
      gain.gain.setValueAtTime(0.045, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.11);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.115);
      return;
    }

    // Crisp tactile bubble pop (pitch rises gently with combo)
    const baseFreq = variant === 'correct' ? Math.min(820, 480 + combo * 28) : 440;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(baseFreq, now);
    osc.frequency.exponentialRampToValueAtTime(baseFreq * 0.36, now + 0.062);
    gain.gain.setValueAtTime(0.068, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.068);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.072);
  } catch (_) {}
}

export function speakIndonesian(text, onNotify = null) {
  const clean = (text || '').trim();
  if (!clean) {
    if (onNotify) onNotify('Belum ada kata untuk diucapkan.');
    return;
  }
  if (!('speechSynthesis' in window)) {
    if (onNotify) onNotify('Browser ini belum mendukung sintesis suara.');
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(clean.toLowerCase());
  utter.lang = 'id-ID';
  utter.rate = 0.94;
  const voices = window.speechSynthesis.getVoices();
  const idVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith('id'));
  if (idVoice) utter.voice = idVoice;
  window.speechSynthesis.speak(utter);
  if (onNotify) onNotify(`Membacakan: "${clean}"`);
}
