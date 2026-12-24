/**
 * Utilitas jarak edit Levenshtein & saran kata pintar (fuzzy matching)
 * terhadap kamus VALID_WORDS (11 huruf statis BISINDO A–L tanpa J).
 */

export function levenshtein(a, b) {
  const s = (a || '').toUpperCase();
  const t = (b || '').toUpperCase();
  const m = s.length;
  const n = t.length;
  if (m === 0) return n;
  if (n === 0) return m;

  let prev = new Array(n + 1);
  let curr = new Array(n + 1);
  for (let j = 0; j <= n; j++) prev[j] = j;

  for (let i = 1; i <= m; i++) {
    curr[0] = i;
    for (let j = 1; j <= n; j++) {
      const cost = s[i - 1] === t[j - 1] ? 0 : 1;
      curr[j] = Math.min(
        prev[j] + 1,
        curr[j - 1] + 1,
        prev[j - 1] + cost
      );
    }
    const tmp = prev;
    prev = curr;
    curr = tmp;
  }
  return prev[n];
}

export function getSmartWordSuggestions(spelledText, wordBank = [], limit = 6) {
  if (!Array.isArray(wordBank) || wordBank.length === 0) return [];
  const parts = (spelledText || '').split(' ');
  const token = (parts[parts.length - 1] || '').trim().toUpperCase();

  if (!token) {
    return wordBank.slice(0, limit).map((word) => ({
      word,
      matchType: 'starter',
      distance: 0,
    }));
  }

  const scored = [];
  const maxFuzzy = token.length <= 2 ? 1 : token.length <= 4 ? 2 : 3;

  for (const w of wordBank) {
    const word = String(w).toUpperCase();
    if (word === token) {
      scored.push({ word, matchType: 'exact', distance: 0, rank: 0 });
      continue;
    }
    if (word.startsWith(token)) {
      scored.push({
        word,
        matchType: 'prefix',
        distance: word.length - token.length,
        rank: 1 + (word.length - token.length) * 0.05,
      });
      continue;
    }
    const dist = levenshtein(token, word);
    if (dist <= maxFuzzy) {
      scored.push({
        word,
        matchType: 'fuzzy',
        distance: dist,
        rank: 2 + dist + Math.abs(word.length - token.length) * 0.15,
      });
    }
  }

  scored.sort((a, b) => a.rank - b.rank || a.word.localeCompare(b.word));
  return scored.slice(0, limit);
}
