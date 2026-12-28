/**
 * Seamless Web Audio Soundtrack Controller untuk Trend Cam "Kau Goreskan Luka Hati".
 * - Memuat default `/static/audio/luka-hati.mp3` (auto-resolved via Vite BASE_URL).
 * - Memangkas jeda sunyi encoder MP3 + 12ms seam crossfade agar loop mulus tanpa klik.
 * - Menyediakan AnalyserNode real-time bass energy (0..1) untuk efek Disko Jedag-Jedug.
 * - Menyediakan MediaStreamAudioDestinationNode agar musik otomatis masuk ke rekaman klip.
 */

function defaultTrackUrl() {
  const base = import.meta.env.BASE_URL || '/';
  return `${base.endsWith('/') ? base : `${base}/`}audio/luka-hati.mp3`;
}

function prepareSeamlessLoop(context, input) {
  const rate = input.sampleRate;
  const length = input.length;
  const step = Math.max(1, Math.round(rate * 0.01));
  const limit = Math.min(Math.floor(length / 5), Math.round(rate * 0.25));
  const channels = Array.from({ length: input.numberOfChannels }, (_, i) => input.getChannelData(i));

  const isSilent = (a, b) => {
    let power = 0;
    for (const data of channels) {
      for (let i = a; i < b; i++) power += data[i] * data[i];
    }
    return power / Math.max(1, (b - a) * channels.length) < 0.004 * 0.004;
  };

  let start = 0;
  let end = length;
  while (start + step <= limit && isSilent(start, start + step)) start += step;
  while (length - end + step <= limit && isSilent(end - step, end)) end -= step;

  const overlap = Math.min(Math.round(rate * 0.012), Math.floor((end - start) / 4));
  if (overlap < 2 || end - start - overlap < rate * 0.5) return input;

  const output = context.createBuffer(input.numberOfChannels, end - start - overlap, rate);
  for (let ch = 0; ch < channels.length; ch++) {
    const src = channels[ch];
    const dst = output.getChannelData(ch);
    dst.set(src.subarray(start, end - overlap));
    for (let i = 0; i < overlap; i++) {
      const mix = i / (overlap - 1);
      dst[i] = src[end - overlap + i] * (1 - mix) + src[start + i] * mix;
    }
  }
  return output;
}

export class LukaHatiSoundEngine {
  constructor(onChange = () => {}) {
    this.onChange = onChange;
    this.url = defaultTrackUrl();
    this.trackLabel = 'Kau Goreskan Luka Hati (Default)';
    this.volume = 0.55;
    this.state = 'idle'; // 'idle' | 'loading' | 'playing' | 'paused' | 'error'
    this.errorMsg = '';

    this.context = null;
    this.source = null;
    this.buffer = null;
    this.gain = null;
    this.analyser = null;
    this.destNode = null;
    this.freqData = null;

    this.pending = null;
    this.disposed = false;
    this.energy = 0;
    this.customObjectUrl = '';
  }

  emit(nextState, err = '') {
    this.state = nextState;
    this.errorMsg = err;
    this.onChange({
      state: this.state,
      error: this.errorMsg,
      trackLabel: this.trackLabel,
      volume: this.volume,
    });
  }

  setVolume(v) {
    if (!Number.isFinite(v)) return;
    this.volume = Math.max(0, Math.min(1, v));
    if (this.gain && this.context) {
      this.gain.gain.setTargetAtTime(this.volume, this.context.currentTime, 0.02);
    }
    this.onChange({
      state: this.state,
      error: this.errorMsg,
      trackLabel: this.trackLabel,
      volume: this.volume,
    });
  }

  ensureContext() {
    if (!this.context) {
      const AC = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!AC) throw new Error('Web Audio API tidak tersedia.');
      this.context = new AC();
      this.analyser = this.context.createAnalyser();
      this.analyser.fftSize = 1024;
      this.analyser.smoothingTimeConstant = 0.68;
      this.freqData = new Uint8Array(this.analyser.frequencyBinCount);

      this.gain = this.context.createGain();
      this.gain.gain.value = this.volume;

      this.destNode = this.context.createMediaStreamDestination();

      this.analyser.connect(this.gain);
      this.gain.connect(this.context.destination);
      this.gain.connect(this.destNode);
    }
    return this.context;
  }

  mountBufferSource(audioBuffer) {
    if (this.source) {
      try {
        this.source.stop();
        this.source.disconnect();
      } catch (_) {}
      this.source = null;
    }
    const ctx = this.ensureContext();
    const src = ctx.createBufferSource();
    src.buffer = audioBuffer;
    src.loop = true;
    src.connect(this.analyser);
    src.start(0);
    this.source = src;
  }

  /**
   * Panggil langsung di dalam click handler agar autoplay Web Audio diizinkan browser.
   */
  async start() {
    if (this.disposed) return false;
    if (this.pending) return this.pending;

    try {
      const ctx = this.ensureContext();
      // Unlock audio sinkron di dalam user gesture stack
      const resumePromise = ctx.state === 'suspended' ? ctx.resume() : Promise.resolve();

      if (this.source) {
        await resumePromise;
        this.emit(ctx.state === 'running' ? 'playing' : 'paused');
        return ctx.state === 'running';
      }

      this.emit('loading');
      this.pending = (async () => {
        try {
          await resumePromise;
          if (this.disposed) return false;

          if (!this.buffer) {
            const res = await fetch(this.url);
            if (!res.ok) throw new Error(`Gagal memuat lagu (HTTP ${res.status})`);
            const bytes = await res.arrayBuffer();
            if (this.disposed) return false;
            const decoded = await ctx.decodeAudioData(bytes);
            this.buffer = prepareSeamlessLoop(ctx, decoded);
          }

          if (this.disposed) return false;
          this.mountBufferSource(this.buffer);
          this.emit(ctx.state === 'running' ? 'playing' : 'paused');
          return ctx.state === 'running';
        } catch (err) {
          console.error('LukaHatiSoundEngine error:', err);
          if (!this.disposed) {
            this.emit('error', err?.message || 'Gagal memutar lagu.');
          }
          return false;
        } finally {
          this.pending = null;
        }
      })();

      return await this.pending;
    } catch (err) {
      this.emit('error', err?.message || 'Web Audio tidak didukung.');
      return false;
    }
  }

  async pause() {
    if (!this.context) return;
    try {
      if (this.context.state === 'running') {
        await this.context.suspend();
      }
      this.emit('paused');
    } catch (_) {}
  }

  async toggle() {
    if (this.state === 'playing') {
      await this.pause();
    } else {
      await this.start();
    }
  }

  async loadCustomFile(file) {
    if (!file) return false;
    const ctx = this.ensureContext();
    if (ctx.state === 'suspended') {
      await ctx.resume().catch(() => {});
    }
    this.emit('loading');
    try {
      const bytes = await file.arrayBuffer();
      const decoded = await ctx.decodeAudioData(bytes);
      this.buffer = prepareSeamlessLoop(ctx, decoded);
      this.trackLabel = file.name;
      this.mountBufferSource(this.buffer);
      this.emit('playing');
      return true;
    } catch (err) {
      console.error(err);
      this.emit('error', 'Format audio tidak didukung browser.');
      return false;
    }
  }

  async resetToDefault() {
    this.url = defaultTrackUrl();
    this.trackLabel = 'Kau Goreskan Luka Hati (Default)';
    this.buffer = null;
    if (this.source) {
      try {
        this.source.stop();
        this.source.disconnect();
      } catch (_) {}
      this.source = null;
    }
    return this.start();
  }

  /**
   * Mengembalikan energi bass / beat real-time (0..1) saat lagu diputar,
   * atau null saat sedang jeda/bisu agar efek Disko beralih ke ritme BPM otomatis.
   */
  sampleBassEnergy() {
    if (this.state !== 'playing' || !this.analyser || !this.freqData || this.volume <= 0.01) {
      this.energy *= 0.85;
      return null;
    }
    this.analyser.getByteFrequencyData(this.freqData);
    // Fokus pada low-end bass & kick drum (bins 1..14, sekitar 45Hz - 600Hz)
    let sum = 0;
    const startBin = 1;
    const endBin = 15;
    for (let i = startBin; i < endBin; i++) {
      sum += this.freqData[i];
    }
    const raw = sum / ((endBin - startBin) * 255);
    // Tekankan pukulan bass (curve kontras) lalu smoothing halus
    const boosted = Math.max(0, Math.min(1, (raw - 0.18) * 1.65));
    this.energy = boosted > this.energy
      ? this.energy + (boosted - this.energy) * 0.52
      : this.energy * 0.86;
    return this.energy;
  }

  getRecordingStream() {
    return this.destNode?.stream || null;
  }

  dispose() {
    this.disposed = true;
    if (this.source) {
      try {
        this.source.stop();
        this.source.disconnect();
      } catch (_) {}
      this.source = null;
    }
    if (this.context) {
      this.context.close().catch(() => {});
      this.context = null;
    }
    if (this.customObjectUrl) {
      URL.revokeObjectURL(this.customObjectUrl);
      this.customObjectUrl = '';
    }
    this.buffer = null;
    this.destNode = null;
    this.analyser = null;
    this.gain = null;
  }
}
