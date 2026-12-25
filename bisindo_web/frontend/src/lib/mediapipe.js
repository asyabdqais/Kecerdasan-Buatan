export const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

// Pemetaan segmen tulang MediaPipe ke kelompok jari XAI
export const FINGER_BONE_GROUPS = {
  ibu_jari: [[0, 1], [1, 2], [2, 3], [3, 4]],
  telunjuk: [[5, 6], [6, 7], [7, 8]],
  jari_tengah: [[9, 10], [10, 11], [11, 12]],
  jari_manis: [[13, 14], [14, 15], [15, 16]],
  kelingking: [[17, 18], [18, 19], [19, 20]],
};

export const XAI_STATUS_COLORS = {
  optimal: '#10B981', // Emerald
  warning: '#F59E0B', // Warm Amber
  error: '#EF4444',   // Coral Red
};

let videoLandmarker = null;
let imageLandmarker = null;
let loadingPromise = { VIDEO: null, IMAGE: null };
let lastVideoTimestamp = 0;

/**
 * Wrapper aman untuk MediaPipe detectForVideo:
 * - Menjamin frame video siap (readyState >= 2 & dimensi > 0)
 * - Menjamin timestamp selalu naik secara monoton lintas view (mencegah crash MediaPipe)
 * - Menangkap error transien agar loop requestAnimationFrame kamera tidak pernah mati
 */
export function detectHandsForVideo(landmarker, videoEl, rawTimestamp) {
  if (!landmarker || !videoEl || videoEl.readyState < 2 || videoEl.videoWidth <= 0 || videoEl.videoHeight <= 0) {
    return { landmarks: [], handedness: [] };
  }
  const nowMs = Math.round(typeof rawTimestamp === 'number' && Number.isFinite(rawTimestamp) ? rawTimestamp : performance.now());
  const ts = nowMs > lastVideoTimestamp ? nowMs : lastVideoTimestamp + 1;
  lastVideoTimestamp = ts;
  try {
    return landmarker.detectForVideo(videoEl, ts) || { landmarks: [], handedness: [] };
  } catch (err) {
    console.warn('MediaPipe frame skipped:', err);
    return { landmarks: [], handedness: [] };
  }
}

export function normalizeSingleHand(landmarks) {
  const w = landmarks[0];
  const rel = landmarks.map((lm) => [lm.x - w.x, lm.y - w.y, (lm.z || 0) - (w.z || 0)]);
  let scale = 0;
  for (const p of rel) {
    const d = Math.hypot(p[0], p[1]);
    if (d > scale) scale = d;
  }
  if (scale < 1e-6) scale = 1.0;
  const flat = [];
  for (const p of rel) flat.push(p[0] / scale, p[1] / scale, p[2] / scale);
  return { flat, scale, wrist: [w.x, w.y] };
}

export function extractFeatures128(multiHandLandmarks) {
  if (!multiHandLandmarks || multiHandLandmarks.length === 0) return null;
  const sorted = [...multiHandLandmarks].sort((a, b) => a[0].x - b[0].x).slice(0, 2);
  const h1 = normalizeSingleHand(sorted[0]);
  let h2Flat;
  let wristDiff;
  if (sorted.length >= 2) {
    const h2 = normalizeSingleHand(sorted[1]);
    h2Flat = h2.flat;
    let avgScale = (h1.scale + h2.scale) / 2.0;
    if (avgScale < 1e-6) avgScale = 1.0;
    wristDiff = [
      (h2.wrist[0] - h1.wrist[0]) / avgScale,
      (h2.wrist[1] - h1.wrist[1]) / avgScale,
    ];
  } else {
    h2Flat = new Array(63).fill(0);
    wristDiff = [0, 0];
  }
  return [...h1.flat, ...h2Flat, ...wristDiff];
}

/**
 * Mengambil skor keyakinan deteksi tangan MediaPipe (0..1) dari res.handedness.
 * Mengembalikan nilai minimum antar tangan yang terdeteksi untuk pre-check kualitas input.
 */
export function getHandDetectionConfidence(res) {
  const handedness = res?.handedness;
  if (!Array.isArray(handedness) || handedness.length === 0) return null;
  const scores = handedness
    .map((list) => (Array.isArray(list) && list[0] ? Number(list[0].score) : null))
    .filter((v) => typeof v === 'number' && !Number.isNaN(v));
  if (scores.length === 0) return null;
  return Math.min(...scores);
}

/**
 * Pre-check kualitas framing & pencahayaan kamera di sisi client sebelum mengirim ke FastAPI:
 * 1. Edge Clipping: ada landmark < 0.03 atau > 0.97
 * 2. Distance / Scale: tinggi bounding-box tangan < 0.14
 * 3. Low Light / Confidence: skor MediaPipe < 0.65
 */
export function checkCameraFraming(hands, handConfidence = null) {
  if (!Array.isArray(hands) || hands.length === 0) return null;

  let clipped = false;
  let minBboxH = Infinity;

  for (const landmarks of hands) {
    let minY = Infinity;
    let maxY = -Infinity;
    for (const lm of landmarks) {
      if (lm.x < 0.03 || lm.x > 0.97 || lm.y < 0.03 || lm.y > 0.97) {
        clipped = true;
      }
      if (lm.y < minY) minY = lm.y;
      if (lm.y > maxY) maxY = lm.y;
    }
    const h = maxY - minY;
    if (h < minBboxH) minBboxH = h;
  }

  if (clipped) {
    return {
      code: 'edge_clipping',
      message: 'Tangan terlalu dekat tepi kamera',
      tone: 'warn',
    };
  }
  if (minBboxH < 0.14) {
    return {
      code: 'too_far',
      message: 'Dekatkan tangan sedikit ke kamera',
      tone: 'warn',
    };
  }
  if (handConfidence !== null && handConfidence < 0.65) {
    return {
      code: 'low_light',
      message: `Cahaya redup (${Math.round(handConfidence * 100)}%) — arahkan ke sumber cahaya`,
      tone: 'warn',
    };
  }
  return null;
}

/**
 * Interpolasi halus antar dua vektor medoid 128-D untuk BISINDO Sign Sequence Player.
 * Menggunakan smoothstep easing dan penanganan halus saat transisi 1-tangan ↔ 2-tangan.
 */
export function interpolateFeatures128(vecA, vecB, rawT) {
  if (!vecA || vecA.length !== 128) return vecB || null;
  if (!vecB || vecB.length !== 128) return vecA;
  const t = Math.max(0, Math.min(1, rawT));
  const e = t * t * (3 - 2 * t); // smoothstep

  let eA2 = 0;
  let eB2 = 0;
  for (let i = 63; i < 126; i++) {
    eA2 += Math.abs(vecA[i]);
    eB2 += Math.abs(vecB[i]);
  }
  const aTwo = eA2 > 1e-4;
  const bTwo = eB2 > 1e-4;

  const out = new Array(128);
  for (let i = 0; i < 63; i++) {
    out[i] = vecA[i] + (vecB[i] - vecA[i]) * e;
  }
  if (aTwo && bTwo) {
    for (let i = 63; i < 128; i++) {
      out[i] = vecA[i] + (vecB[i] - vecA[i]) * e;
    }
  } else if (!aTwo && bTwo) {
    const scaleIn = Math.max(0.001, e);
    for (let i = 63; i < 126; i++) out[i] = vecB[i] * scaleIn;
    out[126] = vecB[126];
    out[127] = vecB[127];
  } else if (aTwo && !bTwo) {
    const scaleOut = Math.max(0, 1 - e);
    if (scaleOut < 0.04) {
      for (let i = 63; i < 128; i++) out[i] = 0;
    } else {
      for (let i = 63; i < 126; i++) out[i] = vecA[i] * scaleOut;
      out[126] = vecA[126];
      out[127] = vecA[127];
    }
  } else {
    for (let i = 63; i < 128; i++) out[i] = 0;
  }
  return out;
}

export async function ensureMediaPipe(mode = 'VIDEO', onStatus = null) {
  if (mode === 'VIDEO' && videoLandmarker) return videoLandmarker;
  if (mode === 'IMAGE' && imageLandmarker) return imageLandmarker;
  if (loadingPromise[mode]) return loadingPromise[mode];

  if (onStatus) onStatus('Memuat MediaPipe HandLandmarker (WebGL)...');

  loadingPromise[mode] = (async () => {
    try {
      const vision = await import(
        /* @vite-ignore */
        'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs'
      );
      const filesetResolver = await vision.FilesetResolver.forVisionTasks(
        'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm'
      );
      const buildOptions = (delegate) => ({
        baseOptions: {
          modelAssetPath:
            'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
          delegate,
        },
        runningMode: mode,
        numHands: 2,
        minHandDetectionConfidence: 0.5,
        minHandPresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });

      let landmarker;
      try {
        landmarker = await vision.HandLandmarker.createFromOptions(filesetResolver, buildOptions('GPU'));
      } catch (gpuErr) {
        console.warn('MediaPipe GPU delegate fallback to CPU:', gpuErr);
        landmarker = await vision.HandLandmarker.createFromOptions(filesetResolver, buildOptions('CPU'));
      }
      if (mode === 'VIDEO') videoLandmarker = landmarker;
      else imageLandmarker = landmarker;
      return landmarker;
    } finally {
      loadingPromise[mode] = null;
    }
  })();

  return loadingPromise[mode];
}

function buildXaiColorMaps(xaiFingers) {
  const edgeColors = new Map();
  const jointColors = new Map();
  if (!Array.isArray(xaiFingers) || xaiFingers.length === 0) {
    return { edgeColors, jointColors };
  }
  for (const f of xaiFingers) {
    const color = XAI_STATUS_COLORS[f.status] || '#F4F4F5';
    const bones = FINGER_BONE_GROUPS[f.group] || [];
    for (const [a, b] of bones) {
      edgeColors.set(`${a}-${b}`, color);
    }
    const lmIds = Array.isArray(f.landmarks) ? f.landmarks : [];
    for (const id of lmIds) {
      jointColors.set(id, color);
    }
  }
  return { edgeColors, jointColors };
}

/**
 * Menggambar kerangka tangan MediaPipe di atas canvas kamera.
 * Jika `options.showXai` aktif dan `options.xaiFingers` tersedia, tiap rantai jari
 * diwarnai secara dinamis (Emerald = optimal, Amber = warning, Coral = error).
 */
export function drawMediaPipeSkeleton(ctx, width, height, hands, mirror = false, options = {}) {
  const { showXai = false, xaiFingers = null } = options || {};
  const useXai = Boolean(showXai && Array.isArray(xaiFingers) && xaiFingers.length > 0);
  const { edgeColors, jointColors } = useXai ? buildXaiColorMaps(xaiFingers) : { edgeColors: new Map(), jointColors: new Map() };

  const palette = [
    { bone: '#F4F4F5', joint: '#FFFFFF', ring: '#09090B' },
    { bone: '#10B981', joint: '#F4F4F5', ring: '#09090B' },
  ];

  hands.forEach((landmarks, hIdx) => {
    const pal = palette[hIdx % 2];
    const pts = landmarks.map((lm) => ({
      x: (mirror ? 1 - lm.x : lm.x) * width,
      y: lm.y * height,
    }));

    ctx.save();
    ctx.lineCap = 'round';
    const baseLine = Math.max(2.4, width / 290);

    for (const [a, b] of HAND_CONNECTIONS) {
      const xaiCol = useXai ? edgeColors.get(`${a}-${b}`) : null;
      ctx.strokeStyle = xaiCol || (useXai ? 'rgba(244, 244, 245, 0.48)' : pal.bone);
      ctx.lineWidth = xaiCol ? baseLine * 1.18 : baseLine;
      ctx.beginPath();
      ctx.moveTo(pts[a].x, pts[a].y);
      ctx.lineTo(pts[b].x, pts[b].y);
      ctx.stroke();
    }

    pts.forEach((p, idx) => {
      const r = idx === 0 ? 5.2 : [4, 8, 12, 16, 20].includes(idx) ? 4.4 : 2.8;
      const xaiJoint = useXai ? jointColors.get(idx) : null;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = idx === 0 ? '#F59E0B' : (xaiJoint || pal.joint);
      ctx.fill();
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = pal.ring;
      ctx.stroke();
    });
    ctx.restore();
  });
}

/**
 * Menggambar panduan Ghost Pose (centroid huruf target A–L) semi-transparan di atas canvas kamera.
 * Jika tangan pengguna terdeteksi, Ghost Pose otomatis disejajarkan ke posisi pergelangan & skala
 * tangan pengguna; jika belum ada tangan, diletakkan di tengah layar sebagai panduan posisi awal.
 */
export function drawGhostPoseOverlay(ctx, width, height, ghostLandmarks, liveHands = [], mirror = false, letterLabel = '') {
  if (!ghostLandmarks || !Array.isArray(ghostLandmarks.hand1) || ghostLandmarks.hand1.length !== 21) return;

  const sortedLive = Array.isArray(liveHands) && liveHands.length > 0
    ? [...liveHands].sort((a, b) => a[0].x - b[0].x).slice(0, 2)
    : [];

  let anchor1X = 0.5;
  let anchor1Y = 0.66;
  let scale1 = 0.24;
  let avgScale = 0.24;

  const isTwoHandGhost = ghostLandmarks.hands >= 2 && Array.isArray(ghostLandmarks.hand2);
  const dx = Number(ghostLandmarks.wrist_diff?.dx || 0);
  const dy = Number(ghostLandmarks.wrist_diff?.dy || 0);

  if (sortedLive.length > 0) {
    const h1Norm = normalizeSingleHand(sortedLive[0]);
    anchor1X = h1Norm.wrist[0];
    anchor1Y = h1Norm.wrist[1];
    scale1 = Math.max(0.08, Math.min(0.45, h1Norm.scale));
    if (sortedLive.length >= 2) {
      const h2Norm = normalizeSingleHand(sortedLive[1]);
      avgScale = Math.max(0.08, Math.min(0.45, (h1Norm.scale + h2Norm.scale) / 2));
    } else {
      avgScale = scale1;
    }
  } else if (isTwoHandGhost) {
    scale1 = 0.22;
    avgScale = 0.22;
    anchor1X = 0.5 - (dx * avgScale) / 2;
    anchor1Y = 0.66 - (dy * avgScale) / 2;
  }

  const mapNormToScreen = (lmList, wx, wy, sc) =>
    lmList.map((lm) => {
      const rawX = wx + lm.x * sc;
      const rawY = wy + lm.y * sc;
      return {
        x: (mirror ? 1 - rawX : rawX) * width,
        y: rawY * height,
      };
    });

  const drawSingleGhost = (pts, strokeCol, glowCol) => {
    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    // Soft cyan-white translucent aura
    ctx.strokeStyle = glowCol;
    ctx.lineWidth = Math.max(6, width / 115);
    for (const [a, b] of HAND_CONNECTIONS) {
      ctx.beginPath();
      ctx.moveTo(pts[a].x, pts[a].y);
      ctx.lineTo(pts[b].x, pts[b].y);
      ctx.stroke();
    }

    // Crisp dashed core bones
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = strokeCol;
    ctx.lineWidth = Math.max(2, width / 310);
    for (const [a, b] of HAND_CONNECTIONS) {
      ctx.beginPath();
      ctx.moveTo(pts[a].x, pts[a].y);
      ctx.lineTo(pts[b].x, pts[b].y);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // Hollow luminous joint guides
    pts.forEach((p, idx) => {
      const isTip = [4, 8, 12, 16, 20].includes(idx);
      const r = idx === 0 ? 5.5 : isTip ? 4.6 : 2.6;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = isTip ? 'rgba(56, 189, 248, 0.35)' : 'rgba(244, 244, 245, 0.14)';
      ctx.fill();
      ctx.strokeStyle = strokeCol;
      ctx.lineWidth = 1.4;
      ctx.stroke();
    });
    ctx.restore();
  };

  const s1 = mapNormToScreen(ghostLandmarks.hand1, anchor1X, anchor1Y, scale1);
  drawSingleGhost(s1, 'rgba(56, 189, 248, 0.82)', 'rgba(56, 189, 248, 0.16)');

  if (isTwoHandGhost) {
    const anchor2X = anchor1X + dx * avgScale;
    const anchor2Y = anchor1Y + dy * avgScale;
    const s2 = mapNormToScreen(ghostLandmarks.hand2, anchor2X, anchor2Y, avgScale);
    drawSingleGhost(s2, 'rgba(244, 244, 245, 0.72)', 'rgba(244, 244, 245, 0.12)');

    // Dashed relation bridge between wrists
    ctx.save();
    ctx.setLineDash([4, 5]);
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.45)';
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(s1[0].x, s1[0].y);
    ctx.lineTo(s2[0].x, s2[0].y);
    ctx.stroke();
    ctx.restore();
  }

  // Subtle corner pill caption on canvas
  if (letterLabel) {
    ctx.save();
    const label = `GHOST POSE · ${letterLabel} (${ghostLandmarks.hands}T)`;
    ctx.font = `600 ${Math.max(10.5, Math.round(width / 62))}px "Geist Mono", monospace`;
    const tw = ctx.measureText(label).width;
    const bx = 14;
    const by = 14;
    ctx.fillStyle = 'rgba(9, 9, 11, 0.74)';
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.45)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(bx, by, tw + 20, 26, 999);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#38BDF8';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, bx + 10, by + 13.5);
    ctx.restore();
  }
}

export function drawSkeletonFrom128(canvas, feat128, { subtitle = '', light = false } = {}) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width;
  const H = canvas.height;

  ctx.fillStyle = light ? '#FAFAFA' : '#0B0B0E';
  ctx.fillRect(0, 0, W, H);

  ctx.strokeStyle = light ? 'rgba(9, 9, 11, 0.045)' : 'rgba(255, 255, 255, 0.04)';
  ctx.lineWidth = 1;
  const step = Math.max(24, Math.round(W / 16));
  for (let x = step; x < W; x += step) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
  }
  for (let y = step; y < H; y += step) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
  }

  if (W >= 400) {
    ctx.strokeStyle = light ? 'rgba(9, 9, 11, 0.14)' : 'rgba(255, 255, 255, 0.14)';
    const m = 16;
    const len = 9;
    const corners = [
      [m, m, 1, 1], [W - m, m, -1, 1],
      [m, H - m, 1, -1], [W - m, H - m, -1, -1],
    ];
    for (const [cx, cy, dx, dy] of corners) {
      ctx.beginPath();
      ctx.moveTo(cx, cy + dy * len);
      ctx.lineTo(cx, cy);
      ctx.lineTo(cx + dx * len, cy);
      ctx.stroke();
    }
  }

  if (!feat128 || feat128.length !== 128) return;

  const parseHand = (offset) => {
    const pts = [];
    let energy = 0;
    for (let i = 0; i < 21; i++) {
      const x = feat128[offset + i * 3];
      const y = feat128[offset + i * 3 + 1];
      energy += Math.abs(x) + Math.abs(y);
      pts.push({ x, y });
    }
    return { pts, active: energy > 1e-4 };
  };

  const h1 = parseHand(0);
  const h2 = parseHand(63);
  const dx = feat128[126];
  const dy = feat128[127];

  const allWorld = [];
  const hand1World = h1.pts.map((p) => ({ x: p.x, y: p.y }));
  allWorld.push(...hand1World);

  let hand2World = null;
  if (h2.active) {
    hand2World = h2.pts.map((p) => ({ x: p.x + dx, y: p.y + dy }));
    allWorld.push(...hand2World);
  }

  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const p of allWorld) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  const spanX = Math.max(maxX - minX, 0.5);
  const spanY = Math.max(maxY - minY, 0.5);
  const pad = Math.min(W, H) * 0.17;
  const scale = Math.min((W - pad * 2) / spanX, (H - pad * 2) / spanY);
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;

  const toScreen = (p) => ({
    x: W / 2 + (p.x - cx) * scale,
    y: H / 2 + (p.y - cy) * scale,
  });

  const drawWorldHand = (worldPts, boneColor) => {
    const sPts = worldPts.map(toScreen);
    ctx.save();
    ctx.strokeStyle = boneColor;
    ctx.lineWidth = Math.max(1.8, W / 210);
    ctx.lineCap = 'round';
    for (const [a, b] of HAND_CONNECTIONS) {
      ctx.beginPath();
      ctx.moveTo(sPts[a].x, sPts[a].y);
      ctx.lineTo(sPts[b].x, sPts[b].y);
      ctx.stroke();
    }
    sPts.forEach((p, i) => {
      const r = i === 0 ? Math.max(3.2, W / 135) : [4, 8, 12, 16, 20].includes(i) ? Math.max(2.6, W / 160) : Math.max(1.8, W / 240);
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = i === 0 ? '#F59E0B' : (light ? '#09090B' : '#F4F4F5');
      ctx.fill();
    });
    ctx.restore();
    return sPts;
  };

  const s1 = drawWorldHand(hand1World, light ? '#09090B' : '#E4E4E7');
  if (hand2World) {
    const s2 = drawWorldHand(hand2World, '#10B981');
    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = 'rgba(245, 158, 11, 0.72)';
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(s1[0].x, s1[0].y);
    ctx.lineTo(s2[0].x, s2[0].y);
    ctx.stroke();
    ctx.restore();
  }

  if (subtitle) {
    ctx.fillStyle = light ? 'rgba(9, 9, 11, 0.52)' : 'rgba(244, 244, 245, 0.55)';
    ctx.font = `500 ${Math.max(10.5, Math.round(W / 54))}px "Geist Mono", monospace`;
    ctx.fillText(subtitle, 18, H - 16);
  }
}

export async function detectImageFile(file, targetCanvas = null, options = {}) {
  const landmarker = await ensureMediaPipe('IMAGE');
  const imgUrl = URL.createObjectURL(file);
  const img = new Image();
  await new Promise((resolve, reject) => {
    img.onload = resolve;
    img.onerror = reject;
    img.src = imgUrl;
  });

  const res = landmarker.detect(img);
  const hands = res.landmarks || [];
  const handConfidence = getHandDetectionConfidence(res);

  if (targetCanvas) {
    targetCanvas.width = img.naturalWidth || 800;
    targetCanvas.height = img.naturalHeight || 600;
    const ctx = targetCanvas.getContext('2d');
    ctx.drawImage(img, 0, 0, targetCanvas.width, targetCanvas.height);
    if (hands.length > 0) drawMediaPipeSkeleton(ctx, targetCanvas.width, targetCanvas.height, hands, false, options);
  }
  URL.revokeObjectURL(imgUrl);

  if (hands.length === 0) return { hands: 0, features: null, handConfidence: null };
  return { hands: hands.length, features: extractFeatures128(hands), handConfidence, rawHands: hands };
}
