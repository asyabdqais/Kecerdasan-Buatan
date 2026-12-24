import { flushSync } from 'svelte';

const MASTERY_KEY = 'isyarat_mastered_v2';
const THEME_KEY = 'isyarat_theme_v1';

function loadTheme() {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === 'light' || saved === 'dark') return saved;
  } catch (_) {}
  return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
}

function loadMastered() {
  try {
    const raw = localStorage.getItem(MASTERY_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch (_) {
    return [];
  }
}

function createStore() {
  let route = $state('home');
  let theme = $state(loadTheme());
  let activeModel = $state('ENSEMBLE');
  let bootstrap = $state(null);
  let loading = $state(true);
  let serverStatus = $state('Memuat...');
  let latencyMs = $state(null);

  // Cross-view handoff states
  let studioAutoAction = $state(null); // 'camera' | 'sim' | 'text2sign' | null
  let academyLaunch = $state(null);
  let datasetRecorderOpen = $state(false);
  let recorderInitialLetter = $state(null);
  let lastFeatures = $state(null);
  let lastHands = $state(0);
  let lastPrediction = $state(null);
  let pcaQuery = $state(null);
  let sessionLogs = $state([]);
  let activeLearningSamples = $state([]);
  let mastered = $state(loadMastered());
  let toasts = $state([]);

  let toastId = 0;

  function notify(message) {
    const id = ++toastId;
    toasts = [...toasts, { id, message }];
    setTimeout(() => {
      toasts = toasts.filter((t) => t.id !== id);
    }, 2800);
  }

  function setTheme(next) {
    theme = next;
    document.documentElement.setAttribute('data-theme', next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch (_) {}
  }

  function toggleTheme(event = null) {
    const next = theme === 'light' ? 'dark' : 'light';
    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

    // Fallback smooth color cross-fade when View Transitions API is unsupported or reduced-motion is on
    if (!document.startViewTransition || reduceMotion) {
      document.documentElement.classList.add('theme-switching');
      setTheme(next);
      window.setTimeout(() => {
        document.documentElement.classList.remove('theme-switching');
      }, 360);
      return;
    }

    // Compute ripple origin from clicked toggle button center (or pointer coordinates)
    let x = window.innerWidth - 120;
    let y = 32;
    const targetEl = event?.currentTarget;
    if (targetEl && typeof targetEl.getBoundingClientRect === 'function') {
      const rect = targetEl.getBoundingClientRect();
      x = rect.left + rect.width / 2;
      y = rect.top + rect.height / 2;
    } else if (typeof event?.clientX === 'number' && typeof event?.clientY === 'number') {
      x = event.clientX;
      y = event.clientY;
    }

    const maxRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const transition = document.startViewTransition(() => {
      flushSync(() => {
        setTheme(next);
      });
    });

    transition.ready
      .then(() => {
        document.documentElement.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${maxRadius}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: 540,
            easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
            pseudoElement: '::view-transition-new(root)',
          }
        );
      })
      .catch(() => {});
  }

  function navigate(nextRoute, options = {}) {
    if (nextRoute === 'studio' && options.action) {
      studioAutoAction = options.action;
    }
    if (nextRoute === 'academy' && (options.mode || options.letter || options.autoStartQuiz)) {
      academyLaunch = {
        mode: options.mode || 'practice',
        letter: options.letter || null,
        autoStartQuiz: Boolean(options.autoStartQuiz),
      };
    }
    route = nextRoute;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function markMastered(letter) {
    if (!mastered.includes(letter)) {
      mastered = [...mastered, letter];
      try {
        localStorage.setItem(MASTERY_KEY, JSON.stringify(mastered));
      } catch (_) {}
    }
  }

  function resetMastered() {
    mastered = [];
    try {
      localStorage.removeItem(MASTERY_KEY);
    } catch (_) {}
  }

  function openDatasetRecorder(letter = null) {
    recorderInitialLetter = letter;
    datasetRecorderOpen = true;
  }

  function closeDatasetRecorder() {
    datasetRecorderOpen = false;
  }

  function recordPrediction(data, features, hands, saveToLog = false) {
    lastPrediction = data;
    lastFeatures = features;
    lastHands = hands;
    latencyMs = data.latency_ms;
    serverStatus = `${data.latency_ms} ms`;

    if (data.pca_point) {
      pcaQuery = {
        x: data.pca_point.x,
        y: data.pca_point.y,
        label: data.prediction,
        confidence: data.confidence,
        isOod: Boolean(data.ood_detail?.is_ood || data.ood?.status === 'ANOMALY'),
        oodMessage: data.ood_detail?.message_id || data.ood?.message || '',
        neighbors: data.pca_point.neighbors || [],
      };
    }

    if (saveToLog) {
      sessionLogs = [
        ...sessionLogs,
        {
          time: new Date().toLocaleTimeString('id-ID'),
          timestamp: new Date().toISOString(),
          model: data.active_model,
          prediction: data.prediction,
          confidence: data.confidence,
          hands: `${data.detected_hands}/${data.expected_hands}`,
          consensus: data.consensus.text,
          ood: data.ood.status,
          is_ood: Boolean(data.ood_detail?.is_ood),
          ood_reason: data.ood_detail?.reason_code || 'ok',
          latency_ms: data.inference_ms ?? data.latency_ms,
        },
      ];
    }
  }

  function addCorrectedSample(entry) {
    activeLearningSamples = [...activeLearningSamples, entry];
  }

  function clearCorrectedSamples() {
    activeLearningSamples = [];
  }

  return {
    get route() { return route; },
    get theme() { return theme; },
    get activeModel() { return activeModel; },
    set activeModel(v) { activeModel = v; },
    get bootstrap() { return bootstrap; },
    set bootstrap(v) { bootstrap = v; },
    get loading() { return loading; },
    set loading(v) { loading = v; },
    get serverStatus() { return serverStatus; },
    set serverStatus(v) { serverStatus = v; },
    get latencyMs() { return latencyMs; },
    get studioAutoAction() { return studioAutoAction; },
    set studioAutoAction(v) { studioAutoAction = v; },
    get academyLaunch() { return academyLaunch; },
    set academyLaunch(v) { academyLaunch = v; },
    get datasetRecorderOpen() { return datasetRecorderOpen; },
    get recorderInitialLetter() { return recorderInitialLetter; },
    get lastFeatures() { return lastFeatures; },
    get lastHands() { return lastHands; },
    get lastPrediction() { return lastPrediction; },
    get pcaQuery() { return pcaQuery; },
    get sessionLogs() { return sessionLogs; },
    get activeLearningSamples() { return activeLearningSamples; },
    get mastered() { return mastered; },
    get toasts() { return toasts; },
    notify,
    setTheme,
    toggleTheme,
    navigate,
    markMastered,
    resetMastered,
    openDatasetRecorder,
    closeDatasetRecorder,
    recordPrediction,
    addCorrectedSample,
    clearCorrectedSamples,
  };
}

export const app = createStore();
