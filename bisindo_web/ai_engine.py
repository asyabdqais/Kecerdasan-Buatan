"""Advanced BISINDO AI Engine: Leak-Free LOSO / OOF CV, 4-Model Meta-Ensemble, Visual XAI, OOD Diagnostics, Ghost Pose Centroids & PCA 2D."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn.svm")
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import LeaveOneGroupOut, StratifiedKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from features import (
    CLASSES,
    FEATURE_COLUMNS,
    FINGER_GROUPS_STRUCTURED,
    ONE_HAND_CLASSES,
    detect_subject_groups,
)

CSV_PATH = Path(__file__).with_name("landmarks.csv")

# Pemetaan indeks landmark (0..20) ke wilayah anatomis jari
FINGER_GROUPS: Dict[str, List[int]] = {
    item["label"]: item["landmarks"] for item in FINGER_GROUPS_STRUCTURED
}

LETTER_GUIDES: Dict[str, Dict[str, Any]] = {
    "A": {"hands": 2, "tip": "Pertemukan ujung telunjuk kanan dan kiri membentuk puncak segitiga huruf A."},
    "B": {"hands": 2, "tip": "Tegakkan telapak/jari satu tangan sebagai batang vertikal, tangan lain membentuk lengkungan B."},
    "C": {"hands": 1, "tip": "Lengkungkan ibu jari dan keempat jari lainnya membentuk huruf C dengan satu tangan."},
    "D": {"hands": 2, "tip": "Satu tangan tegak lurus sebagai garis vertikal, tangan lain melengkung menempel membentuk perut D."},
    "E": {"hands": 1, "tip": "Tekuk jari-jari sejajar secara horizontal dengan satu tangan menyerupai tiga garis huruf E."},
    "F": {"hands": 2, "tip": "Dua jari dari satu tangan menempel horizontal pada jari tegak tangan lainnya membentuk huruf F."},
    "G": {"hands": 2, "tip": "Gunakan dua tangan membentuk posisi kepalan dan kait ciri khas huruf G BISINDO."},
    "H": {"hands": 2, "tip": "Posisikan kedua tangan sejajar dengan jari penghubung horizontal di tengah menyerupai H."},
    "I": {"hands": 1, "tip": "Acungkan jari kelingking tegak lurus ke atas dengan jari lain terlipat (satu tangan)."},
    "K": {"hands": 2, "tip": "Satu tangan tegak vertikal, dua jari tangan lain menempel menyudut membentuk cabang huruf K."},
    "L": {"hands": 1, "tip": "Rentangkan ibu jari dan telunjuk membentuk sudut siku-siku 90 derajat (satu tangan)."},
}

INDONESIAN_WORD_BANK = [
    "ABADI", "ADA", "ADIK", "AKAL", "ALIBI", "BAIK", "BACA", "BADA", "BADAI",
    "BALI", "BALIK", "BEDA", "BELA", "BELI", "CABE", "CABAI", "DADA", "DEDAK",
    "GALI", "GIGI", "HADIAH", "HAKI", "HAL", "HALAL", "IBADAH", "IDE", "KABEL",
    "KADAL", "KAKAK", "KAKI", "KALI", "KECIL", "KEDAI", "KELAB", "KELAH",
    "LABA", "LAGI", "LALAI", "LEBAH", "LEBIH", "LIDAH", "LILIK",
]
ALLOWED_SET = set(CLASSES)
VALID_WORDS = sorted({w for w in INDONESIAN_WORD_BANK if w and set(w).issubset(ALLOWED_SET)})


def expected_hands(label: str) -> int:
    return 1 if label in ONE_HAND_CLASSES else 2


def detect_num_hands_from_features(feat: np.ndarray) -> int:
    """Mendeteksi apakah fitur berasal dari 1 tangan atau 2 tangan."""
    hand2_energy = float(np.abs(feat[63:126]).sum())
    return 2 if hand2_energy > 1e-5 else 1


def _build_estimator(name: str) -> Pipeline:
    if name == "KNN":
        est = KNeighborsClassifier(n_neighbors=1, metric="manhattan", weights="uniform")
    elif name == "SVM":
        est = SVC(kernel="linear", C=1.0, probability=True, random_state=42)
    elif name == "RF":
        est = RandomForestClassifier(n_estimators=300, random_state=42)
    else:
        raise ValueError(f"Model tidak dikenal: {name}")
    return Pipeline([("scaler", StandardScaler()), ("clf", est)])


def _knn_class_distances(model: Pipeline, x_1d: np.ndarray) -> Tuple[Dict[str, float], np.ndarray]:
    x_scaled = model.named_steps["scaler"].transform(x_1d.reshape(1, -1))
    clf: KNeighborsClassifier = model.named_steps["clf"]
    d_all = np.abs(clf._fit_X - x_scaled).sum(axis=1)
    y_fit = np.asarray(clf.classes_)[clf._y]
    max_d = float(np.max(d_all)) if len(d_all) else 100.0
    per_class = {
        c: (float(d_all[y_fit == c].min()) if (y_fit == c).any() else max_d * 2.0)
        for c in CLASSES
    }
    return per_class, d_all


def _knn_soft_proba(per_class_dist: Dict[str, float], temperature: float = 28.0) -> Dict[str, float]:
    """Konversi jarak Manhattan KNN menjadi distribusi probabilitas halus (softmax negatif)."""
    vals = np.array([per_class_dist[c] for c in CLASSES], dtype=np.float64)
    shifted = -(vals - vals.min()) / max(temperature, 1e-6)
    exp_v = np.exp(np.clip(shifted, -50, 0))
    probs = exp_v / float(exp_v.sum())
    return {c: float(p) for c, p in zip(CLASSES, probs)}


def _ensemble_proba(
    knn_p: Dict[str, float],
    svm_p: Dict[str, float],
    rf_p: Dict[str, float],
    weights: Tuple[float, float, float] = (0.25, 0.35, 0.40),
) -> Dict[str, float]:
    w_k, w_s, w_r = weights
    out = {}
    for c in CLASSES:
        out[c] = float(w_k * knn_p.get(c, 0.0) + w_s * svm_p.get(c, 0.0) + w_r * rf_p.get(c, 0.0))
    total = sum(out.values()) or 1.0
    return {c: v / total for c, v in out.items()}


def _compute_loo_distance_thresholds(X_scaled: np.ndarray) -> Dict[str, float]:
    """Menghitung persentil jarak Manhattan Leave-One-Out pada matriks fitur terskala."""
    n = len(X_scaled)
    if n < 2:
        return {"median": 0.0, "p90": 0.0, "p95": 0.0, "p98": 0.0, "max": 0.0}
    # Hitung L1 distance matrix secara vektorisasi (cepat untuk N ~ 554)
    diff = np.abs(X_scaled[:, None, :] - X_scaled[None, :, :]).sum(axis=2)
    np.fill_diagonal(diff, np.inf)
    loo_dists = diff.min(axis=1)
    return {
        "median": float(np.percentile(loo_dists, 50)),
        "p90": float(np.percentile(loo_dists, 90)),
        "p95": float(np.percentile(loo_dists, 95)),
        "p98": float(np.percentile(loo_dists, 98)),
        "max": float(np.max(loo_dists)),
    }


def _region_feature_indices() -> Dict[str, List[int]]:
    regions: Dict[str, List[int]] = {}
    for item in FINGER_GROUPS_STRUCTURED:
        idxs: List[int] = []
        for lm in item["landmarks"]:
            idxs.extend([lm * 3, lm * 3 + 1, lm * 3 + 2])
            idxs.extend([63 + lm * 3, 63 + lm * 3 + 1, 63 + lm * 3 + 2])
        regions[item["label"]] = idxs
    regions["Relasi 2 Tangan"] = [126, 127]
    return regions


REGION_INDICES = _region_feature_indices()


def _vector_to_ghost_landmarks(vec_128: np.ndarray, hands_count: int) -> Dict[str, Any]:
    """Mengubah vektor centroid 128-D menjadi landmark tangan ternormalisasi untuk Ghost Pose."""
    h1 = [
        {
            "x": round(float(vec_128[i * 3]), 5),
            "y": round(float(vec_128[i * 3 + 1]), 5),
            "z": round(float(vec_128[i * 3 + 2]), 5),
        }
        for i in range(21)
    ]
    h2 = None
    if hands_count >= 2:
        h2 = [
            {
                "x": round(float(vec_128[63 + i * 3]), 5),
                "y": round(float(vec_128[63 + i * 3 + 1]), 5),
                "z": round(float(vec_128[63 + i * 3 + 2]), 5),
            }
            for i in range(21)
        ]
    return {
        "hands": int(hands_count),
        "hand1": h1,
        "hand2": h2,
        "wrist_diff": {
            "dx": round(float(vec_128[126]), 5) if hands_count >= 2 else 0.0,
            "dy": round(float(vec_128[127]), 5) if hands_count >= 2 else 0.0,
        },
    }


class BisindoAIEngine:
    """Engine lengkap: Leak-Free LOSO/OOF CV, 4 model, OOD Diagnostics, Visual XAI, Ghost Pose & PCA 2D."""

    def __init__(
        self,
        csv_path: Path = CSV_PATH,
        df_override: Optional[pd.DataFrame] = None,
        use_cache: bool = True,
    ) -> None:
        self.csv_path = csv_path
        self.df = df_override.copy() if df_override is not None else pd.read_csv(csv_path)
        self.X = self.df[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
        self.y = self.df["label"].to_numpy(dtype=str)

        # 1. Deteksi kolom subjek/signer untuk Leave-One-Subject-Out (LOSO) CV tanpa memalsukan grup
        self.subject_groups, self.subject_column = detect_subject_groups(self.df)
        self.loso_active = self.subject_groups is not None

        # 2. Evaluasi Cross-Validation bebas data leakage (cached berdasarkan mtime & ukuran CSV)
        self.evaluation_report = (
            self._load_or_run_evaluation()
            if (use_cache and df_override is None)
            else self._run_full_evaluation()
        )

        # 3. Latih 3 model final pada 100% dataset setelah evaluasi CV selesai untuk inferensi live maksimal
        self.models: Dict[str, Pipeline] = {
            "KNN": _build_estimator("KNN").fit(self.X, self.y),
            "SVM": _build_estimator("SVM").fit(self.X, self.y),
            "RF": _build_estimator("RF").fit(self.X, self.y),
        }

        # 4. OOD / Anomaly Guard produksi (fit pada 100% data latih)
        self.scaler_all = StandardScaler().fit(self.X)
        self.X_scaled_all = self.scaler_all.transform(self.X)
        self.ood_forest = IsolationForest(
            n_estimators=200, contamination=0.05, random_state=42
        ).fit(self.X_scaled_all)
        self.ood_thresholds = _compute_loo_distance_thresholds(self.X_scaled_all)

        # 5. PCA 2D Feature Space Explorer produksi
        self.pca = PCA(n_components=2, random_state=42)
        self.X_pca = self.pca.fit_transform(self.X_scaled_all)
        self.pca_payload = self._build_pca_payload()

        # 6. Global XAI Feature Importance dari Random Forest
        rf_imp = self.models["RF"].named_steps["clf"].feature_importances_
        self.global_xai = self._aggregate_region_importance(rf_imp)

        # 7. Centroid (untuk Ghost Pose & XAI) serta Medoid per kelas (untuk katalog spesimen)
        self.class_centroids: Dict[str, np.ndarray] = {}
        self.class_medoids: Dict[str, np.ndarray] = {}
        self.ghost_landmarks_map: Dict[str, Dict[str, Any]] = {}
        for c in CLASSES:
            mask = self.y == c
            Xc = self.X[mask]
            if len(Xc) == 0:
                mean_vec = np.zeros(128, dtype=np.float64)
                medoid_vec = mean_vec.copy()
            else:
                mean_vec = Xc.mean(axis=0)
                dists = np.linalg.norm(Xc - mean_vec, axis=1)
                medoid_vec = Xc[int(np.argmin(dists))]
            self.class_centroids[c] = mean_vec
            self.class_medoids[c] = medoid_vec
            self.ghost_landmarks_map[c] = _vector_to_ghost_landmarks(mean_vec, expected_hands(c))

    def _aggregate_region_importance(self, weights_128: np.ndarray) -> List[Dict[str, Any]]:
        raw = {}
        for name, idxs in REGION_INDICES.items():
            raw[name] = float(np.sum(weights_128[idxs]))
        total = sum(raw.values()) or 1.0
        items = [
            {"region": k, "importance": round(v / total * 100.0, 2)}
            for k, v in raw.items()
        ]
        items.sort(key=lambda r: r["importance"], reverse=True)
        return items

    def _load_or_run_evaluation(self) -> Dict[str, Any]:
        cache_path = self.csv_path.with_name(".eval_cache.json")
        # Gunakan SHA-256 isi CSV agar cache dari buildCommand Render tetap valid saat runtime
        csv_hash = hashlib.sha256(self.csv_path.read_bytes()).hexdigest()[:16]
        sig = f"{csv_hash}:v4_polish_{int(self.loso_active)}"
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("signature") == sig and "report" in cached:
                    return cached["report"]
            except Exception:
                pass
        report = self._run_full_evaluation()
        try:
            cache_path.write_text(
                json.dumps({"signature": sig, "report": report}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
        return report

    def _run_full_evaluation(self) -> Dict[str, Any]:
        """Menjalankan Leave-One-Subject-Out (LOSO) CV jika kolom subjek tersedia,
        atau fallback leak-free StratifiedKFold(5) out-of-fold jika kolom subjek tidak ada.

        Setiap fold melatih StandardScaler, KNN, SVM, RF, Meta-Ensemble, PCA(2), dan
        IsolationForest + threshold OOD SECARA KETAT hanya pada X_train (zero leakage).
        """
        n_total = len(self.X)
        model_keys = ["KNN", "SVM", "RF", "ENSEMBLE"]

        if self.loso_active and self.subject_groups is not None:
            splitter = LeaveOneGroupOut()
            raw_splits = list(splitter.split(self.X, self.y, groups=self.subject_groups))
            fold_labels = [str(self.subject_groups[te_idx[0]]) for _, te_idx in raw_splits]
            n_subjects: Optional[int] = len(fold_labels)
        else:
            n_splits = min(5, int(self.df["label"].value_counts().min()))
            n_splits = max(2, n_splits)
            splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
            raw_splits = list(splitter.split(self.X, self.y))
            fold_labels = [f"Fold {i + 1}" for i in range(len(raw_splits))]
            n_subjects = None

        oof_preds: Dict[str, np.ndarray] = {
            k: np.empty(n_total, dtype=object) for k in model_keys
        }
        fold_accs: Dict[str, List[float]] = {k: [] for k in model_keys}
        fold_f1s: Dict[str, List[float]] = {k: [] for k in model_keys}
        total_time_ms: Dict[str, float] = {k: 0.0 for k in model_keys}
        per_subject_rows: List[Dict[str, Any]] = []
        ood_in_dist_total = 0

        for fold_idx, ((tr_i, te_i), subj_label) in enumerate(zip(raw_splits, fold_labels)):
            Xtr, ytr = self.X[tr_i], self.y[tr_i]
            Xte, yte = self.X[te_i], self.y[te_i]

            # Fit seluruh estimator & preprocessor HANYA pada fold latih (Zero Data Leakage)
            m_knn = _build_estimator("KNN").fit(Xtr, ytr)
            m_svm = _build_estimator("SVM").fit(Xtr, ytr)
            m_rf = _build_estimator("RF").fit(Xtr, ytr)

            fold_scaler = StandardScaler().fit(Xtr)
            Xtr_sc = fold_scaler.transform(Xtr)
            Xte_sc = fold_scaler.transform(Xte)

            fold_pca = PCA(n_components=2, random_state=42).fit(Xtr_sc)
            _ = fold_pca.transform(Xte_sc)
            fold_pca_var = round(float(fold_pca.explained_variance_ratio_.sum()) * 100.0, 2)

            fold_iso = IsolationForest(
                n_estimators=200, contamination=0.05, random_state=42
            ).fit(Xtr_sc)
            fold_ood_th = _compute_loo_distance_thresholds(Xtr_sc)

            # Evaluasi OOD leak-free pada fold uji
            iso_te = fold_iso.decision_function(Xte_sc)
            d_te_mat = np.abs(Xte_sc[:, None, :] - Xtr_sc[None, :, :]).sum(axis=2)
            nearest_te = d_te_mat.min(axis=1)
            in_dist_mask = (nearest_te <= fold_ood_th["p98"] * 1.15) & (iso_te >= -0.10)
            fold_ood_in_dist = int(np.sum(in_dist_mask))
            ood_in_dist_total += fold_ood_in_dist

            # Inferensi out-of-fold + pengukuran latensi per model
            t0 = time.perf_counter()
            y_knn = m_knn.predict(Xte)
            total_time_ms["KNN"] += (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            y_svm = m_svm.predict(Xte)
            svm_probs = m_svm.predict_proba(Xte)
            total_time_ms["SVM"] += (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            y_rf = m_rf.predict(Xte)
            rf_probs = m_rf.predict_proba(Xte)
            total_time_ms["RF"] += (time.perf_counter() - t0) * 1000.0

            t0 = time.perf_counter()
            svm_cls = list(m_svm.named_steps["clf"].classes_)
            rf_cls = list(m_rf.named_steps["clf"].classes_)
            svm_idx = {c: idx for idx, c in enumerate(svm_cls)}
            rf_idx = {c: idx for idx, c in enumerate(rf_cls)}
            ens_preds = []
            for row_i in range(len(Xte)):
                d_map, _ = _knn_class_distances(m_knn, Xte[row_i])
                kp = _knn_soft_proba(d_map)
                sp = {
                    c: (float(svm_probs[row_i, svm_idx[c]]) if c in svm_idx else 0.0)
                    for c in CLASSES
                }
                rp = {
                    c: (float(rf_probs[row_i, rf_idx[c]]) if c in rf_idx else 0.0)
                    for c in CLASSES
                }
                ep = _ensemble_proba(kp, sp, rp)
                ens_preds.append(max(ep, key=ep.get))
            y_ens = np.asarray(ens_preds, dtype=object)
            total_time_ms["ENSEMBLE"] += (time.perf_counter() - t0) * 1000.0

            fold_pred_map = {"KNN": y_knn, "SVM": y_svm, "RF": y_rf, "ENSEMBLE": y_ens}
            model_fold_acc: Dict[str, float] = {}
            for k, yp in fold_pred_map.items():
                oof_preds[k][te_i] = yp
                acc_val = float(accuracy_score(yte, yp))
                f1_val = float(f1_score(yte, yp, average="macro", zero_division=0))
                fold_accs[k].append(acc_val)
                fold_f1s[k].append(f1_val)
                model_fold_acc[k] = round(acc_val * 100.0, 2)

            per_subject_rows.append(
                {
                    "subject_id": subj_label,
                    "is_subject": bool(self.loso_active),
                    "fold_index": fold_idx + 1,
                    "n_samples": int(len(yte)),
                    "correct": int(np.sum(y_ens == yte)),
                    "accuracy": round(float(accuracy_score(yte, y_ens)) * 100.0, 2),
                    "f1_macro": round(float(f1_score(yte, y_ens, average="macro", zero_division=0)) * 100.0, 2),
                    "ood_in_dist_rate": round(fold_ood_in_dist / max(1, len(yte)) * 100.0, 1),
                    "pca_explained_var": fold_pca_var,
                    "model_accuracies": model_fold_acc,
                }
            )

        # Agregasi metrik Out-Of-Fold (OOF) untuk keempat model
        labels_pretty = {
            "KNN": "K-Nearest Neighbors (K=1, Manhattan)",
            "SVM": "Support Vector Machine (Linear, C=1)",
            "RF": "Random Forest (300 Trees, Gini)",
            "ENSEMBLE": "Soft-Voting Meta-Ensemble (KNN + SVM + RF)",
        }

        metrics_out: Dict[str, Any] = {}
        conf_matrices: Dict[str, List[List[int]]] = {}
        per_class_f1: Dict[str, Dict[str, float]] = {}
        per_class_metrics: Dict[str, Dict[str, Dict[str, Any]]] = {}
        stability_buckets: Dict[str, Dict[str, Any]] = {}

        for name in model_keys:
            y_pred = oof_preds[name].astype(str)
            oof_acc = float(accuracy_score(self.y, y_pred)) * 100.0
            oof_correct = int(np.sum(y_pred == self.y))
            macro_f1 = float(f1_score(self.y, y_pred, average="macro", zero_division=0)) * 100.0
            weighted_f1 = float(f1_score(self.y, y_pred, average="weighted", zero_division=0)) * 100.0
            macro_prec = float(precision_score(self.y, y_pred, average="macro", zero_division=0)) * 100.0
            macro_rec = float(recall_score(self.y, y_pred, average="macro", zero_division=0)) * 100.0
            avg_lat = total_time_ms[name] / max(1, n_total)

            metrics_out[name] = {
                "name": name,
                "label": labels_pretty[name],
                "cv_accuracy": round(float(np.mean(fold_accs[name])) * 100.0, 2),
                "cv_std": round(float(np.std(fold_accs[name])) * 100.0, 2),
                "f1_fold_mean": round(float(np.mean(fold_f1s[name])) * 100.0, 2),
                "f1_fold_std": round(float(np.std(fold_f1s[name])) * 100.0, 2),
                "oof_accuracy": round(oof_acc, 2),
                "test_accuracy": round(oof_acc, 2),  # alias kompatibilitas
                "macro_f1": round(macro_f1, 2),
                "weighted_f1": round(weighted_f1, 2),
                "macro_precision": round(macro_prec, 2),
                "macro_recall": round(macro_rec, 2),
                "correct": oof_correct,
                "total_test": int(n_total),
                "oof_correct": oof_correct,
                "oof_total": int(n_total),
                "avg_latency_ms": round(avg_lat, 3),
            }

            cm = confusion_matrix(self.y, y_pred, labels=CLASSES)
            conf_matrices[name] = cm.tolist()

            f1_cls = f1_score(self.y, y_pred, labels=CLASSES, average=None, zero_division=0)
            prec_cls = precision_score(self.y, y_pred, labels=CLASSES, average=None, zero_division=0)
            rec_cls = recall_score(self.y, y_pred, labels=CLASSES, average=None, zero_division=0)
            counts_true = self.df["label"].value_counts()

            per_class_f1[name] = {c: round(float(v) * 100.0, 1) for c, v in zip(CLASSES, f1_cls)}
            cls_detail: Dict[str, Dict[str, Any]] = {}
            opt_n = stab_n = low_n = 0
            for c, f_v, p_v, r_v in zip(CLASSES, f1_cls, prec_cls, rec_cls):
                f_pct = round(float(f_v) * 100.0, 1)
                if f_pct >= 90.0:
                    bucket = "optimal"
                    opt_n += 1
                elif f_pct >= 75.0:
                    bucket = "stabil"
                    stab_n += 1
                else:
                    bucket = "perlu_latih"
                    low_n += 1
                cls_detail[c] = {
                    "f1": f_pct,
                    "precision": round(float(p_v) * 100.0, 1),
                    "recall": round(float(r_v) * 100.0, 1),
                    "support": int(counts_true.get(c, 0)),
                    "bucket": bucket,
                }
            per_class_metrics[name] = cls_detail
            n_cls = max(1, len(CLASSES))
            opt_pct = round(opt_n / n_cls * 100.0)
            stab_pct = round(stab_n / n_cls * 100.0)
            low_pct = max(0, 100 - opt_pct - stab_pct)
            stability_buckets[name] = {
                "optimal": {"count": opt_n, "pct": opt_pct},
                "stabil": {"count": stab_n, "pct": stab_pct},
                "perlu_latih": {"count": low_n, "pct": low_pct},
                "total_classes": len(CLASSES),
            }

        # Ringkasan lintas subjek / fold (Mean ± Std)
        ens_fold_accs_pct = [r["accuracy"] for r in per_subject_rows]
        ens_fold_f1s_pct = [r["f1_macro"] for r in per_subject_rows]
        best_row = max(per_subject_rows, key=lambda r: r["accuracy"])
        worst_row = min(per_subject_rows, key=lambda r: r["accuracy"])
        subject_summary = {
            "mean_accuracy": round(float(np.mean(ens_fold_accs_pct)), 2),
            "std_accuracy": round(float(np.std(ens_fold_accs_pct)), 2),
            "mean_f1_macro": round(float(np.mean(ens_fold_f1s_pct)), 2),
            "std_f1_macro": round(float(np.std(ens_fold_f1s_pct)), 2),
            "min_accuracy": best_row["accuracy"] if len(per_subject_rows) == 1 else worst_row["accuracy"],
            "max_accuracy": best_row["accuracy"],
            "best_subject": best_row["subject_id"],
            "worst_subject": worst_row["subject_id"],
        }

        ens_m = metrics_out["ENSEMBLE"]
        if self.loso_active:
            cv_protocol = {
                "protocol": "LOSO",
                "display_name": f"LOSO CV ({n_subjects} Subjek · Signer-Independent)",
                "short_badge": "LOSO CV",
                "loso_active": True,
                "loso_ready": True,
                "missing_subject_column": False,
                "subject_column": self.subject_column,
                "n_subjects": n_subjects,
                "n_folds": len(raw_splits),
                "n_samples": int(n_total),
                "oof_correct": int(ens_m["oof_correct"]),
                "oof_total": int(n_total),
                "ood_in_dist_rate": round(ood_in_dist_total / max(1, n_total) * 100.0, 2),
                "zero_leakage": True,
                "note": (
                    f"Leave-One-Subject-Out (LOSO) aktif menggunakan kolom '{self.subject_column}' "
                    f"pada {n_subjects} subjek unik dengan isolasi penuh scaler, PCA, OOD, dan 4 model per fold."
                ),
            }
        else:
            cv_protocol = {
                "protocol": "StratifiedKFold-5",
                "display_name": f"Stratified {len(raw_splits)}-Fold OOF CV (LOSO-Ready)",
                "short_badge": f"{len(raw_splits)}-Fold OOF CV",
                "loso_active": False,
                "loso_ready": True,
                "missing_subject_column": True,
                "subject_column": None,
                "n_subjects": None,
                "n_folds": len(raw_splits),
                "n_samples": int(n_total),
                "oof_correct": int(ens_m["oof_correct"]),
                "oof_total": int(n_total),
                "ood_in_dist_rate": round(ood_in_dist_total / max(1, n_total) * 100.0, 2),
                "zero_leakage": True,
                "note": (
                    "Kolom subject_id/signer belum tersedia pada landmarks.csv, sehingga sistem menjalankan "
                    f"Stratified {len(raw_splits)}-Fold Out-of-Fold CV bebas kebocoran data. "
                    "Tambahkan kolom 'subject_id' pada landmarks.csv untuk mengaktifkan LOSO CV signer-independent secara otomatis."
                ),
            }

        # Distribusi dataset per kelas
        counts = self.df["label"].value_counts()
        class_distribution = [
            {
                "label": c,
                "count": int(counts.get(c, 0)),
                "hands": expected_hands(c),
                "type": "Satu Tangan" if c in ONE_HAND_CLASSES else "Dua Tangan",
            }
            for c in CLASSES
        ]

        risks = [
            {
                "id": "R-01",
                "title": "Pose di Luar Distribusi (OOD / Gerakan Acak)",
                "severity": "Tinggi",
                "impact": "Klasifier tertutup cenderung memaksa menebak salah satu dari 11 huruf meski pengguna memperagakan pose acak.",
                "mitigation": "Diterapkan OOD Anomaly Guard berbasis Isolation Forest & rasio ambang jarak Manhattan (P95/P98) dengan penjelasan penyebab real-time.",
            },
            {
                "id": "R-02",
                "title": "Ketidakseimbangan Jumlah Sampel Antar Kelas",
                "severity": "Sedang",
                "impact": "Kelas satu tangan (C: 95, L: 96) jauh lebih banyak dari dua tangan (G: 22, F: 27), berpotensi menurunkan recall kelas minoritas.",
                "mitigation": "Evaluasi menggunakan Macro F1-Score Out-of-Fold seluruh 554 sampel & pelacakan bucket stabilitas kelas (Optimal ≥90%, Stabil 75–89%, Perlu Latih <75%).",
            },
            {
                "id": "R-03",
                "title": "Tangan Terpotong atau Terhalang (Okulasi)",
                "severity": "Tinggi",
                "impact": "Huruf dua tangan (A, B, D, F, G, H, K) yang hanya terdeteksi 1 tangan oleh MediaPipe menghasilkan vektor nol pada slot tangan kedua.",
                "mitigation": "Validasi aturan jumlah tangan otomatis (hand_count_mismatch) langsung menampilkan panduan spesifik dan menahan auto-commit.",
            },
            {
                "id": "R-04",
                "title": "Keterbatasan Huruf Dinamis (J & Z)",
                "severity": "Sedang",
                "impact": "Model berbasis 1 frame statis belum menangkap lintasan gerak temporal untuk huruf dinamis seperti J dan Z.",
                "mitigation": "Ruang lingkup dibatasi secara transparan pada Modul 1 (11 huruf statis A–L tanpa J); pengembangan selanjutnya menggunakan LSTM/GRU sekuensial.",
            },
            {
                "id": "R-05",
                "title": "Generalisasi Lintas Subjek (Signer-Independent LOSO)",
                "severity": "Sedang",
                "impact": "Variasi ukuran tangan, sudut kemiringan kamera, dan cahaya ekstrem di responden baru dapat menggeser landmark 128-D.",
                "mitigation": (
                    "LOSO Cross-Validation aktif memisahkan seluruh subjek secara ketat tanpa kebocoran scaler/PCA/OOD."
                    if self.loso_active
                    else "Pipeline LeaveOneGroupOut (LOSO) bebas kebocoran data sudah terpasang otomatis; saat ini berjalan pada Stratified 5-Fold OOF CV sampai kolom subject_id ditambahkan ke landmarks.csv."
                ),
            },
            {
                "id": "R-06",
                "title": "Privasi Kamera & Variasi Pencahayaan",
                "severity": "Sedang",
                "impact": "Pencahayaan redup atau backlight ekstrem dapat menurunkan stabilitas koordinat landmark MediaPipe di sisi pengguna.",
                "mitigation": "Ekstraksi 128-D berjalan 100% di sisi browser tanpa mengunggah bingkai video mentah ke server, dilengkapi pre-check kualitas cahaya dan jarak kamera real-time.",
            },
        ]

        # Peringkat pasangan huruf rawan tertukar dari Confusion Matrix OOF Meta-Ensemble
        ens_cm = np.asarray(conf_matrices["ENSEMBLE"], dtype=int)
        pair_candidates: List[Dict[str, Any]] = []
        class_means_eval = {
            c: (self.X[self.y == c].mean(axis=0) if (self.y == c).any() else np.zeros(128))
            for c in CLASSES
        }
        for i in range(len(CLASSES)):
            for j in range(i + 1, len(CLASSES)):
                a_as_b = int(ens_cm[i, j])
                b_as_a = int(ens_cm[j, i])
                total_err = a_as_b + b_as_a
                if total_err > 0:
                    c1, c2 = CLASSES[i], CLASSES[j]
                    diff_vec = np.abs(class_means_eval[c1] - class_means_eval[c2])
                    finger_diffs = []
                    for fg in FINGER_GROUPS_STRUCTURED:
                        idxs = REGION_INDICES[fg["label"]]
                        finger_diffs.append((fg["label"], float(np.mean(diff_vec[idxs]))))
                    finger_diffs.sort(key=lambda it: it[1], reverse=True)
                    top_diff_fingers = [name for name, _ in finger_diffs[:2]]
                    pair_candidates.append(
                        {
                            "pair": [c1, c2],
                            "label": f"{c1} ↔ {c2}",
                            "errors": total_err,
                            "a_as_b": a_as_b,
                            "b_as_a": b_as_a,
                            "diff_fingers": top_diff_fingers,
                            "diff_summary": (
                                f"Pembeda utama antara {c1} dan {c2} berada pada posisi "
                                f"{' & '.join(top_diff_fingers)}."
                            ),
                        }
                    )
        pair_candidates.sort(key=lambda p: (-p["errors"], p["label"]))
        confused_pairs = pair_candidates[:4]

        return {
            "cv_protocol": cv_protocol,
            "dataset": {
                "total_samples": int(n_total),
                "oof_samples": int(n_total),
                "feature_dim": 128,
                "num_classes": len(CLASSES),
                "classes": CLASSES,
                "distribution": class_distribution,
            },
            "models": metrics_out,
            "per_subject": per_subject_rows,
            "subject_summary": subject_summary,
            "confusion_matrices": conf_matrices,
            "confused_pairs": confused_pairs,
            "per_class_f1": per_class_f1,
            "per_class_metrics": per_class_metrics,
            "stability_buckets": stability_buckets,
            "risks": risks,
        }

    def _build_pca_payload(self) -> Dict[str, Any]:
        points = []
        for idx in range(len(self.X_pca)):
            points.append(
                {
                    "id": int(idx),
                    "x": round(float(self.X_pca[idx, 0]), 4),
                    "y": round(float(self.X_pca[idx, 1]), 4),
                    "label": str(self.y[idx]),
                    "hands": expected_hands(str(self.y[idx])),
                }
            )
        centroids = []
        for c in CLASSES:
            mask = self.y == c
            if mask.any():
                cx = float(self.X_pca[mask, 0].mean())
                cy = float(self.X_pca[mask, 1].mean())
                centroids.append({"label": c, "x": round(cx, 4), "y": round(cy, 4)})
        var_ratio = self.pca.explained_variance_ratio_
        return {
            "points": points,
            "centroids": centroids,
            "explained_variance": [
                round(float(var_ratio[0]) * 100.0, 2),
                round(float(var_ratio[1]) * 100.0, 2),
            ],
        }

    def _compute_xai_feedback(
        self,
        feat: np.ndarray,
        reference_label: str,
        detected_hands: int,
    ) -> Dict[str, Any]:
        """Menghitung kontribusi & status visual per 5 kelompok jari terhadap centroid ideal."""
        ideal = self.class_centroids[reference_label]
        req_hands = expected_hands(reference_label)
        diff = np.abs(feat - ideal)

        region_scores = []
        finger_statuses: List[Dict[str, Any]] = []

        for item in FINGER_GROUPS_STRUCTURED:
            r_name = item["label"]
            idxs = REGION_INDICES[r_name]
            active_idxs = [i for i in idxs if i < 63] if (req_hands == 1 and detected_hands == 1) else idxs
            err = float(np.mean(diff[active_idxs])) if active_idxs else 0.0
            match_pct = round(min(100.0, max(0.0, float(np.exp(-err * 2.8) * 100.0))), 1)

            if detected_hands != req_hands:
                status = "warning" if match_pct >= 55.0 else "error"
                tip = f"Pastikan {req_hands} tangan terlihat penuh agar sendi {r_name.lower()} terbaca akurat."
            elif match_pct >= 72.0:
                status = "optimal"
                tip = f"Posisi {r_name.lower()} selaras dengan geometri huruf {reference_label}."
            elif match_pct >= 48.0:
                status = "warning"
                tip = item["tip_fix"]
            else:
                status = "error"
                tip = f"{item['tip_fix']} (deviasi cukup besar untuk huruf {reference_label})."

            region_scores.append(
                {
                    "region": r_name,
                    "deviation": round(err, 4),
                    "match_pct": match_pct,
                }
            )
            finger_statuses.append(
                {
                    "group": item["group"],
                    "label": r_name,
                    "landmarks": item["landmarks"],
                    "score": match_pct,
                    "deviation": round(err, 4),
                    "status": status,
                    "tip": tip,
                }
            )

        # Relasi 2 Tangan (dx, dy) untuk tabel wilayah penuh
        rel_idxs = REGION_INDICES["Relasi 2 Tangan"]
        rel_err = float(np.mean(diff[rel_idxs]))
        rel_match = round(min(100.0, max(0.0, float(np.exp(-rel_err * 2.8) * 100.0))), 1)
        region_scores.append(
            {
                "region": "Relasi 2 Tangan",
                "deviation": round(rel_err, 4),
                "match_pct": rel_match,
            }
        )

        sorted_by_err = sorted(region_scores, key=lambda it: it["deviation"], reverse=True)
        weakest = sorted_by_err[0]
        second_weak = sorted_by_err[1] if len(sorted_by_err) > 1 else None
        strongest = sorted_by_err[-1]

        if detected_hands != req_hands:
            coaching = (
                f"Huruf {reference_label} memerlukan {req_hands} tangan, namun terdeteksi {detected_hands} tangan. "
                f"Pastikan seluruh pergelangan tangan masuk ke bingkai."
            )
        elif weakest["match_pct"] >= 72.0:
            coaching = (
                f"Postur jari sangat presisi terhadap pola ideal huruf {reference_label} "
                f"(terkuat pada {strongest['region']}: {strongest['match_pct']}%)."
            )
        else:
            extra = f" & {second_weak['region']}" if (second_weak and second_weak["match_pct"] < 65.0) else ""
            coaching = (
                f"Perbaiki posisi {weakest['region']}{extra} agar lebih mendekati geometri ideal huruf {reference_label}. "
                f"{LETTER_GUIDES[reference_label]['tip']}"
            )

        return {
            "reference_label": reference_label,
            "regions": region_scores,
            "fingers": finger_statuses,
            "weakest_region": weakest["region"],
            "strongest_region": strongest["region"],
            "coaching_tip": coaching,
        }

    def predict_vector(
        self,
        features_128: List[float],
        active_model: str = "ENSEMBLE",
        detected_hands: Optional[int] = None,
        target_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Inferensi lengkap: 4 model, konsensus, top-3 margin, OOD diagnostics, PCA 2D, & Visual XAI."""
        t0 = time.perf_counter()
        feat = np.asarray(features_128, dtype=np.float64)
        if feat.shape != (128,):
            raise ValueError(f"Vektor fitur harus 128 dimensi, diterima {feat.shape}.")

        n_hands = detected_hands if detected_hands is not None else detect_num_hands_from_features(feat)
        active_key = active_model.upper()
        if active_key not in {"KNN", "SVM", "RF", "ENSEMBLE"}:
            active_key = "ENSEMBLE"

        # 1. KNN
        knn_dists, d_all = _knn_class_distances(self.models["KNN"], feat)
        knn_label = min(knn_dists, key=knn_dists.get)
        knn_proba = _knn_soft_proba(knn_dists)

        # 2. SVM
        svm_raw = self.models["SVM"].predict_proba(feat.reshape(1, -1))[0]
        svm_cls = list(self.models["SVM"].named_steps["clf"].classes_)
        svm_idx = {c: i for i, c in enumerate(svm_cls)}
        svm_proba = {c: (float(svm_raw[svm_idx[c]]) if c in svm_idx else 0.0) for c in CLASSES}
        svm_label = str(self.models["SVM"].predict(feat.reshape(1, -1))[0])

        # 3. Random Forest
        rf_raw = self.models["RF"].predict_proba(feat.reshape(1, -1))[0]
        rf_cls = list(self.models["RF"].named_steps["clf"].classes_)
        rf_idx = {c: i for i, c in enumerate(rf_cls)}
        rf_proba = {c: (float(rf_raw[rf_idx[c]]) if c in rf_idx else 0.0) for c in CLASSES}
        rf_label = str(self.models["RF"].predict(feat.reshape(1, -1))[0])

        # 4. Meta-Ensemble + Top-3 & Ambiguity Margin
        ens_proba = _ensemble_proba(knn_proba, svm_proba, rf_proba)
        ens_ranked = sorted(CLASSES, key=lambda c: ens_proba[c], reverse=True)
        ens_label = ens_ranked[0]
        top3 = [
            {
                "label": c,
                "probability": round(float(ens_proba[c]), 4),
                "confidence": round(float(ens_proba[c]) * 100.0, 2),
            }
            for c in ens_ranked[:3]
        ]
        margin = round(float(top3[0]["probability"] - (top3[1]["probability"] if len(top3) > 1 else 0.0)), 4)
        is_ambiguous = bool(margin < 0.15)

        # Konsensus 3 base model (KNN, SVM, RF)
        base_votes = [knn_label, svm_label, rf_label]
        vote_counts = {c: base_votes.count(c) for c in set(base_votes)}
        consensus_label = max(vote_counts, key=vote_counts.get)
        agreement_count = vote_counts[consensus_label]
        is_unanimous = agreement_count == 3
        if is_unanimous:
            consensus_status = "UNANIMOUS"
            consensus_text = f"3/3 Model Sepakat ({consensus_label})"
        elif agreement_count == 2:
            consensus_status = "MAJORITY"
            consensus_text = f"2/3 Mayoritas ({consensus_label})"
        else:
            consensus_status = "SPLIT"
            consensus_text = "Model Terbelah (Perlu Posisi Lebih Jelas)"

        model_results = {
            "KNN": {
                "label": knn_label,
                "confidence": round(knn_proba[knn_label] * 100.0, 2),
                "distance": round(knn_dists[knn_label], 4),
                "probabilities": {c: round(v * 100.0, 2) for c, v in knn_proba.items()},
            },
            "SVM": {
                "label": svm_label,
                "confidence": round(svm_proba[svm_label] * 100.0, 2),
                "probabilities": {c: round(v * 100.0, 2) for c, v in svm_proba.items()},
            },
            "RF": {
                "label": rf_label,
                "confidence": round(rf_proba[rf_label] * 100.0, 2),
                "probabilities": {c: round(v * 100.0, 2) for c, v in rf_proba.items()},
            },
            "ENSEMBLE": {
                "label": ens_label,
                "confidence": round(ens_proba[ens_label] * 100.0, 2),
                "probabilities": {c: round(v * 100.0, 2) for c, v in ens_proba.items()},
            },
        }

        primary = model_results[active_key]
        pred_label = primary["label"]
        req_hands = expected_hands(pred_label)
        hand_valid = n_hands == req_hands

        # Top-5 kandidat untuk model aktif (kompatibilitas inspektor)
        probs_map = primary["probabilities"]
        top5 = [
            {"label": c, "score": probs_map[c], "distance": round(knn_dists[c], 3)}
            for c in sorted(probs_map, key=probs_map.get, reverse=True)[:5]
        ]

        # 5. Explainable OOD / Anomaly Diagnostics
        x_scaled = self.scaler_all.transform(feat.reshape(1, -1))
        nearest_dist = float(np.min(d_all))
        iso_score = float(self.ood_forest.decision_function(x_scaled)[0])
        p95 = self.ood_thresholds["p95"]
        p98 = self.ood_thresholds["p98"]
        dist_ratio = round(nearest_dist / max(p95, 1e-6), 2)

        dist_anomaly = nearest_dist > p98 * 1.15
        iso_anomaly = iso_score < -0.10
        dist_border = nearest_dist > p95
        iso_border = iso_score < -0.02

        if dist_anomaly or iso_anomaly:
            ood_status = "ANOMALY"
            ood_message = "Pose jauh dari distribusi 11 huruf BISINDO (kemungkinan bukan huruf A–L)."
        elif dist_border or iso_border:
            ood_status = "BORDERLINE"
            ood_message = "Pose berada di tepi distribusi data latih — rapikan posisi jari atau pencahayaan."
        else:
            ood_status = "IN_DISTRIBUTION"
            ood_message = "Pose konsisten dengan distribusi fitur 11 huruf BISINDO."

        if not hand_valid:
            reason_code = "hand_count_mismatch"
            is_ood = True
            message_id = f"Huruf {pred_label} butuh {req_hands} tangan, terdeteksi {n_hands} tangan"
        elif dist_anomaly:
            reason_code = "distance_threshold"
            is_ood = True
            message_id = f"Jarak fitur {dist_ratio:.1f}× melebihi batas klaster terdekat ({pred_label})"
        elif iso_anomaly:
            reason_code = "isolation_anomaly"
            is_ood = True
            message_id = f"Pola sendi terdeteksi anomali oleh Isolation Forest (skor {iso_score:.2f})"
        elif dist_border:
            reason_code = "distance_threshold"
            is_ood = False
            message_id = f"Pose di tepi klaster {pred_label} ({dist_ratio:.1f}× batas P95) — rapikan posisi jari"
        elif iso_border:
            reason_code = "isolation_anomaly"
            is_ood = False
            message_id = f"Skor kerapatan fitur di ambang batas ({iso_score:.2f}) — stabilkan tangan"
        else:
            reason_code = "ok"
            is_ood = False
            message_id = f"Pose valid dalam klaster huruf {pred_label} ({dist_ratio:.2f}× batas P95)"

        # 6. PCA 2D Projection + 3 Tetangga Terdekat
        proj = self.pca.transform(x_scaled)[0]
        nn_indices = np.argsort(d_all)[:3]
        neighbors = [
            {
                "id": int(i),
                "label": str(self.y[i]),
                "distance": round(float(d_all[i]), 3),
                "x": round(float(self.X_pca[i, 0]), 4),
                "y": round(float(self.X_pca[i, 1]), 4),
            }
            for i in nn_indices
        ]

        # 7. Visual XAI Anatomy Breakdown
        ref_lbl = target_label.upper() if (target_label and target_label.upper() in CLASSES) else pred_label
        xai = self._compute_xai_feedback(feat, ref_lbl, n_hands)

        inference_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return {
            "active_model": active_key,
            "prediction": pred_label,
            "confidence": primary["confidence"],
            "detected_hands": n_hands,
            "expected_hands": req_hands,
            "hand_valid": hand_valid,
            "top3": top3,
            "margin": margin,
            "is_ambiguous": is_ambiguous,
            "top5": top5,
            "models": model_results,
            "consensus": {
                "status": consensus_status,
                "label": consensus_label,
                "agreement": agreement_count,
                "text": consensus_text,
                "unanimous": is_unanimous,
                "knn": {
                    "label": knn_label,
                    "confidence": round(knn_proba[knn_label] * 100.0, 2),
                },
                "svm": {
                    "label": svm_label,
                    "confidence": round(svm_proba[svm_label] * 100.0, 2),
                },
                "rf": {
                    "label": rf_label,
                    "confidence": round(rf_proba[rf_label] * 100.0, 2),
                },
            },
            "ood": {
                "status": ood_status,
                "nearest_distance": round(nearest_dist, 3),
                "threshold_p95": round(p95, 3),
                "threshold_p98": round(p98, 3),
                "isolation_score": round(iso_score, 4),
                "message": ood_message,
            },
            "ood_detail": {
                "is_ood": is_ood,
                "is_borderline": ood_status == "BORDERLINE",
                "reason_code": reason_code,
                "distance_ratio": dist_ratio,
                "expected_hands": req_hands,
                "detected_hands": n_hands,
                "message_id": message_id,
            },
            "pca_point": {
                "x": round(float(proj[0]), 4),
                "y": round(float(proj[1]), 4),
                "neighbors": neighbors,
            },
            "xai": xai,
            "latency_ms": inference_ms,
            "inference_ms": inference_ms,
        }

    def get_guide_catalog(self) -> List[Dict[str, Any]]:
        global_mean = self.X.mean(axis=0)
        rf_imp = self.models["RF"].named_steps["clf"].feature_importances_
        ens_cm = self.evaluation_report.get("confusion_matrices", {}).get("ENSEMBLE", [])
        per_cls_m = self.evaluation_report.get("per_class_metrics", {}).get("ENSEMBLE", {})

        catalog = []
        for idx, c in enumerate(CLASSES):
            # Hitung 3 jari paling menentukan untuk huruf ini (kontras terhadap rata-rata global × RF importance)
            delta = np.abs(self.class_centroids[c] - global_mean) * (rf_imp + 1e-4)
            req_h = expected_hands(c)
            scored_fingers = []
            for fg in FINGER_GROUPS_STRUCTURED:
                idxs = REGION_INDICES[fg["label"]]
                use_idxs = [i for i in idxs if i < 63] if req_h == 1 else idxs
                scored_fingers.append((fg["label"], float(np.sum(delta[use_idxs]))))
            scored_fingers.sort(key=lambda it: it[1], reverse=True)
            key_fingers = [name for name, _ in scored_fingers[:3]]

            # Pasangan huruf yang pernah tertukar dari OOF Confusion Matrix
            confused_with = []
            if idx < len(ens_cm):
                row = ens_cm[idx]
                for j, cnt in enumerate(row):
                    if j != idx and cnt > 0:
                        confused_with.append({"label": CLASSES[j], "count": int(cnt)})
                confused_with.sort(key=lambda it: -it["count"])

            cls_stat = per_cls_m.get(c, {})
            catalog.append(
                {
                    "label": c,
                    "hands": LETTER_GUIDES[c]["hands"],
                    "tip": LETTER_GUIDES[c]["tip"],
                    "key_fingers": key_fingers,
                    "confused_with": confused_with,
                    "oof_f1": cls_stat.get("f1"),
                    "perfect_oof": len(confused_with) == 0,
                    "medoid_features": [round(float(v), 5) for v in self.class_medoids[c]],
                    "centroid_features": [round(float(v), 5) for v in self.class_centroids[c]],
                    "ghost_landmarks": self.ghost_landmarks_map[c],
                }
            )
        return catalog

    def get_random_test_sample(self, label_filter: Optional[str] = None) -> Dict[str, Any]:
        """Mengambil sampel nyata dari dataset 554 sampel untuk simulasi/demo tanpa kamera."""
        candidates = np.arange(len(self.X))
        if label_filter and label_filter.upper() in CLASSES:
            mask = self.y == label_filter.upper()
            if mask.any():
                candidates = candidates[mask]
        chosen = int(np.random.choice(candidates))
        feat = self.X[chosen]
        true_label = str(self.y[chosen])
        return {
            "sample_index": chosen,
            "true_label": true_label,
            "detected_hands": detect_num_hands_from_features(feat),
            "features": [float(v) for v in feat],
        }
