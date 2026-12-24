export const CLASS_COLORS = {
  A: '#F59E0B', B: '#38BDF8', C: '#10B981', D: '#A855F7',
  E: '#F43F5E', F: '#22D3EE', G: '#84CC16', H: '#EF4444',
  I: '#818CF8', K: '#FB923C', L: '#2DD4BF',
};

export async function fetchBootstrap() {
  const res = await fetch('/api/bootstrap');
  if (!res.ok) throw new Error('Gagal memuat data awal dari server AI.');
  return res.json();
}

export async function apiPredict(features, detectedHands, activeModel = 'ENSEMBLE', targetLabel = null) {
  const res = await fetch('/api/predict', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      features,
      active_model: activeModel,
      detected_hands: detectedHands,
      target_label: targetLabel,
    }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function apiTestSample(activeModel = 'ENSEMBLE', label = null, targetLabel = null) {
  const params = new URLSearchParams({ active_model: activeModel });
  if (label) params.set('label', label);
  if (targetLabel) params.set('target_label', targetLabel);
  const res = await fetch(`/api/test-sample?${params.toString()}`);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function apiPredictBatch(items, activeModel = 'ENSEMBLE') {
  const res = await fetch('/api/predict-batch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ items, active_model: activeModel }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export function downloadCsv(filename, csvText) {
  const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function downloadJson(filename, obj) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
