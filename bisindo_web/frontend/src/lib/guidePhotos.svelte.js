/**
 * Persistent Real Hand Photo Guide Store (IndexedDB + Static `/guides/{LETTER}.{jpg|png|webp}`).
 * - Resolves Vite `import.meta.env.BASE_URL` safely for `/static/` deployments.
 * - Zero broken-image flashes: only returns a URL after verifying it loads (or from IndexedDB override).
 * - Reactive Svelte 5 store so capturing/uploading a photo updates every view immediately.
 */

const DB_NAME = 'isyarat_guide_photos_v1';
const STORE_NAME = 'photos';
const FALLBACK_LS_PREFIX = 'isyarat_guide_photo_';
const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L'];
const EXTENSIONS = ['jpg', 'png', 'webp'];

function basePrefix() {
  const base = import.meta.env.BASE_URL || '/';
  return base.endsWith('/') ? base : `${base}/`;
}

function openDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: 'letter' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function idbGetAll() {
  try {
    const db = await openDb();
    return await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const req = tx.objectStore(STORE_NAME).getAll();
      req.onsuccess = () => {
        const out = {};
        for (const row of req.result || []) {
          if (row?.letter && row?.dataUrl) out[row.letter] = row.dataUrl;
        }
        resolve(out);
      };
      req.onerror = () => resolve({});
    });
  } catch (_) {
    const out = {};
    try {
      for (const l of LETTERS) {
        const v = localStorage.getItem(FALLBACK_LS_PREFIX + l);
        if (v) out[l] = v;
      }
    } catch (__) {}
    return out;
  }
}

async function idbPut(letter, dataUrl) {
  try {
    const db = await openDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).put({ letter, dataUrl, updatedAt: Date.now() });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch (_) {
    try {
      localStorage.setItem(FALLBACK_LS_PREFIX + letter, dataUrl);
    } catch (__) {}
  }
}

async function idbDelete(letter) {
  try {
    const db = await openDb();
    await new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).delete(letter);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
  } catch (_) {
    try {
      localStorage.removeItem(FALLBACK_LS_PREFIX + letter);
    } catch (__) {}
  }
}

function probeImage(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(true);
    img.onerror = () => resolve(false);
    img.src = url;
  });
}

function createGuidePhotoStore() {
  let overrides = $state({}); // { A: 'data:image/jpeg;base64,...' }
  let staticUrls = $state({}); // { A: '/static/guides/A.jpg' | null }
  let initialized = false;

  // Global modals
  let captureOpen = $state(false);
  let captureLetter = $state('A');
  let lightboxOpen = $state(false);
  let lightboxLetter = $state('A');

  async function probeStaticLetter(letter) {
    if (letter in staticUrls) return staticUrls[letter];
    const prefix = basePrefix();
    for (const ext of EXTENSIONS) {
      const candidate = `${prefix}guides/${letter}.${ext}`;
      const ok = await probeImage(candidate);
      if (ok) {
        staticUrls = { ...staticUrls, [letter]: candidate };
        return candidate;
      }
    }
    staticUrls = { ...staticUrls, [letter]: null };
    return null;
  }

  async function init() {
    if (initialized || typeof window === 'undefined') return;
    initialized = true;
    const saved = await idbGetAll();
    if (Object.keys(saved).length > 0) {
      overrides = saved;
    }
    // Probe static guides gently in background without blocking initial paint
    Promise.all(LETTERS.map((l) => probeStaticLetter(l))).catch(() => {});
  }

  function getSrc(letter) {
    if (!letter) return null;
    const key = letter.toUpperCase();
    return overrides[key] || staticUrls[key] || null;
  }

  function isCustom(letter) {
    return Boolean(letter && overrides[letter.toUpperCase()]);
  }

  async function savePhoto(letter, dataUrl) {
    const key = letter.toUpperCase();
    overrides = { ...overrides, [key]: dataUrl };
    await idbPut(key, dataUrl);
  }

  async function removePhoto(letter) {
    const key = letter.toUpperCase();
    const next = { ...overrides };
    delete next[key];
    overrides = next;
    await idbDelete(key);
  }

  function downloadDataUrl(filename, url) {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function downloadLetter(letter) {
    const key = letter.toUpperCase();
    const src = getSrc(key);
    if (!src) return false;
    downloadDataUrl(`${key}.jpg`, src);
    return true;
  }

  function downloadAll() {
    const entries = LETTERS.map((l) => [l, overrides[l]]).filter(([, v]) => Boolean(v));
    if (entries.length === 0) return 0;
    entries.forEach(([letter, url], idx) => {
      window.setTimeout(() => {
        downloadDataUrl(`${letter}.jpg`, url);
      }, idx * 240);
    });
    return entries.length;
  }

  function openCapture(letter = 'A') {
    captureLetter = (letter || 'A').toUpperCase();
    captureOpen = true;
  }

  function closeCapture() {
    captureOpen = false;
  }

  function openLightbox(letter = 'A') {
    lightboxLetter = (letter || 'A').toUpperCase();
    lightboxOpen = true;
  }

  function closeLightbox() {
    lightboxOpen = false;
  }

  return {
    get overrides() { return overrides; },
    get staticUrls() { return staticUrls; },
    get customCount() { return Object.keys(overrides).length; },
    get captureOpen() { return captureOpen; },
    set captureOpen(v) { captureOpen = v; },
    get captureLetter() { return captureLetter; },
    set captureLetter(v) { captureLetter = v; },
    get lightboxOpen() { return lightboxOpen; },
    set lightboxOpen(v) { lightboxOpen = v; },
    get lightboxLetter() { return lightboxLetter; },
    init,
    getSrc,
    isCustom,
    savePhoto,
    removePhoto,
    downloadLetter,
    downloadAll,
    openCapture,
    closeCapture,
    openLightbox,
    closeLightbox,
  };
}

export const guidePhotos = createGuidePhotoStore();
