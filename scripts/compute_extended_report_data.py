"""Compute extended academic analytics & 5 additional 300 DPI figures (fig8-fig12)
strictly from bisindo_web/landmarks.csv with zero data leakage.
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore", category=FutureWarning)

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "bisindo_web"
sys.path.insert(0, str(WEB_DIR))

from features import CLASSES, FEATURE_COLUMNS, ONE_HAND_CLASSES  # noqa: E402
from ai_engine import _knn_class_distances, _knn_soft_proba, _compute_loo_distance_thresholds  # noqa: E402

CSV_PATH = WEB_DIR / "landmarks.csv"
DOCS_DIR = ROOT_DIR / "docs"
FIG_DIR = DOCS_DIR / "figures"
OUT_JSON = DOCS_DIR / "report_metrics_extended.json"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": "#333333",
    "axes.linewidth": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(CSV_PATH)
    X = df[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    y = df["label"].astype(str).to_numpy()
    n_samples = len(X)

    # =========================================================================
    # 1. Per-class descriptive geometry & standardized centroid distance matrix
    # =========================================================================
    scaler_full = StandardScaler().fit(X)
    X_sc = scaler_full.transform(X)

    centroids_sc = {c: X_sc[y == c].mean(axis=0) for c in CLASSES}
    centroid_mat = np.zeros((len(CLASSES), len(CLASSES)), dtype=np.float64)
    for i, c1 in enumerate(CLASSES):
        for j, c2 in enumerate(CLASSES):
            centroid_mat[i, j] = float(np.abs(centroids_sc[c1] - centroids_sc[c2]).sum())

    per_class_stats = []
    for i, c in enumerate(CLASSES):
        mask = y == c
        Xc_raw = X[mask]
        Xc_sc = X_sc[mask]
        dists_to_cent = np.abs(Xc_sc - centroids_sc[c]).sum(axis=1)
        row_dists = centroid_mat[i].copy()
        row_dists[i] = np.inf
        nearest_j = int(np.argmin(row_dists))
        is_1h = c in ONE_HAND_CLASSES
        dx_vals = Xc_raw[:, 126]
        dy_vals = Xc_raw[:, 127]
        per_class_stats.append({
            "label": c,
            "hands": 1 if is_1h else 2,
            "count": int(mask.sum()),
            "intra_l1_mean": round(float(dists_to_cent.mean()), 2),
            "intra_l1_std": round(float(dists_to_cent.std()), 2),
            "dx_mean": round(float(dx_vals.mean()), 3) if not is_1h else 0.0,
            "dx_std": round(float(dx_vals.std()), 3) if not is_1h else 0.0,
            "dy_mean": round(float(dy_vals.mean()), 3) if not is_1h else 0.0,
            "dy_std": round(float(dy_vals.std()), 3) if not is_1h else 0.0,
            "nearest_rival": CLASSES[nearest_j],
            "nearest_rival_l1": round(float(row_dists[nearest_j]), 2),
        })

    # Figure 8: Centroid Distance Matrix Heatmap
    fig, ax = plt.subplots(figsize=(8.6, 6.8), dpi=300)
    im = ax.imshow(centroid_mat, cmap="YlGnBu_r", aspect="equal")
    ax.set_xticks(range(len(CLASSES)))
    ax.set_yticks(range(len(CLASSES)))
    ax.set_xticklabels([f"{c}\n({'1T' if c in ONE_HAND_CLASSES else '2T'})" for c in CLASSES], fontsize=8.5, fontweight="bold")
    ax.set_yticklabels([f"{c} ({'1T' if c in ONE_HAND_CLASSES else '2T'})" for c in CLASSES], fontsize=8.5, fontweight="bold")
    vmax = centroid_mat.max()
    for i in range(len(CLASSES)):
        for j in range(len(CLASSES)):
            v = centroid_mat[i, j]
            txt = "0" if i == j else f"{v:.0f}"
            color = "white" if v < vmax * 0.42 else "#111111"
            ax.text(j, i, txt, ha="center", va="center", fontsize=7.8, color=color, fontweight="bold" if i == j else "normal")
    cbar = fig.colorbar(im, ax=ax, fraction=0.044, pad=0.03)
    cbar.set_label("Jarak Manhattan L1 Antar-Centroid (Ruang Z-Score 128-D)", fontsize=9)
    ax.set_title("Matriks Jarak Antar-Centroid 11 Kelas Abjad BISINDO (Skala Z-Score)", fontsize=11.5, fontweight="bold", pad=12)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig8_centroid_distance_matrix.png", dpi=300)
    plt.close(fig)

    # =========================================================================
    # 2. PCA Scree & Cumulative Variance (PC1..PC20)
    # =========================================================================
    pca_full = PCA(n_components=min(40, X_sc.shape[1]), random_state=42).fit(X_sc)
    evr = pca_full.explained_variance_ratio_ * 100.0
    cum = np.cumsum(evr)
    n_pc_80 = int(np.searchsorted(cum, 80.0) + 1)
    n_pc_90 = int(np.searchsorted(cum, 90.0) + 1)
    n_pc_95 = int(np.searchsorted(cum, 95.0) + 1)
    pca_scree = [
        {"pc": f"PC{i+1}", "variance_pct": round(float(evr[i]), 2), "cumulative_pct": round(float(cum[i]), 2)}
        for i in range(20)
    ]

    # Figure 9: PCA Scree & Cumulative Variance
    fig, ax1 = plt.subplots(figsize=(9.2, 4.6), dpi=300)
    xs = np.arange(1, 21)
    bars = ax1.bar(xs, evr[:20], color="#1D5B79", alpha=0.85, label="Varians Individual (%)")
    ax1.set_xlabel("Komponen Utama (Principal Component)", fontsize=10, fontweight="bold")
    ax1.set_ylabel("Varians Terjelaskan Individual (%)", fontsize=9.5, color="#1D5B79", fontweight="bold")
    ax1.set_xticks(xs)
    ax1.set_xticklabels([f"PC{i}" for i in xs], fontsize=8, rotation=35)
    ax1.set_ylim(0, max(evr[:20]) * 1.2)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    ax2 = ax1.twinx()
    ax2.plot(xs, cum[:20], color="#B45309", marker="o", markersize=4.5, linewidth=2.0, label="Varians Kumulatif (%)")
    ax2.axhline(80.0, color="#666666", linestyle=":", linewidth=1.1, label=f"Batas 80% (PC{n_pc_80})")
    ax2.axhline(90.0, color="#0F766E", linestyle="--", linewidth=1.1, label=f"Batas 90% (PC{n_pc_90})")
    ax2.axhline(95.0, color="#991B1B", linestyle="-.", linewidth=1.1, label=f"Batas 95% (PC{n_pc_95})")
    ax2.set_ylabel("Varians Kumulatif (%)", fontsize=9.5, color="#B45309", fontweight="bold")
    ax2.set_ylim(0, 105)
    for i in (0, 1, n_pc_80 - 1, n_pc_90 - 1, n_pc_95 - 1):
        if i < 20:
            ax2.annotate(f"{cum[i]:.1f}%", (xs[i], cum[i]), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=7.8, fontweight="bold", color="#7C2D12")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="center right", fontsize=8.2, frameon=True, facecolor="white")
    ax1.set_title("Scree Plot dan Kurva Varians Kumulatif PCA pada Ruang Fitur 128-Dimensi", fontsize=11.5, fontweight="bold", pad=10)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig9_pca_scree_variance.png", dpi=300)
    plt.close(fig)

    # =========================================================================
    # 3. Leak-Free Learning Curve (20%, 40%, 60%, 80%, 100% of Fold Train)
    # =========================================================================
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    splits = list(skf.split(X, y))
    fractions = [0.20, 0.40, 0.60, 0.80, 1.00]
    learning_curve = []
    rng = np.random.default_rng(42)

    for frac in fractions:
        knn_oof = np.empty(n_samples, dtype=object)
        svm_oof = np.empty(n_samples, dtype=object)
        train_sizes = []
        for tr_idx, te_idx in splits:
            if frac < 1.0:
                chosen = []
                for c in CLASSES:
                    c_idx = tr_idx[y[tr_idx] == c]
                    k_take = max(2, int(round(len(c_idx) * frac)))
                    k_take = min(k_take, len(c_idx))
                    chosen.extend(rng.choice(c_idx, size=k_take, replace=False).tolist())
                sub_tr = np.array(sorted(chosen))
            else:
                sub_tr = tr_idx
            train_sizes.append(len(sub_tr))

            knn_pipe = Pipeline([("scaler", StandardScaler()), ("clf", KNeighborsClassifier(n_neighbors=1, metric="manhattan", weights="uniform"))])
            svm_pipe = Pipeline([("scaler", StandardScaler()), ("clf", SVC(kernel="linear", C=1.0, probability=True, random_state=42))])
            knn_pipe.fit(X[sub_tr], y[sub_tr])
            svm_pipe.fit(X[sub_tr], y[sub_tr])
            knn_oof[te_idx] = knn_pipe.predict(X[te_idx])
            svm_oof[te_idx] = svm_pipe.predict(X[te_idx])

        learning_curve.append({
            "fraction_pct": int(round(frac * 100)),
            "avg_train_samples": round(float(np.mean(train_sizes)), 1),
            "knn_acc": round(float(accuracy_score(y, knn_oof) * 100.0), 2),
            "knn_macro_f1": round(float(f1_score(y, knn_oof, labels=CLASSES, average="macro", zero_division=0) * 100.0), 2),
            "svm_acc": round(float(accuracy_score(y, svm_oof) * 100.0), 2),
            "svm_macro_f1": round(float(f1_score(y, svm_oof, labels=CLASSES, average="macro", zero_division=0) * 100.0), 2),
        })

    # Figure 10: Learning Curve
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=300)
    xs_lc = [r["avg_train_samples"] for r in learning_curve]
    ax1.plot(xs_lc, [r["svm_acc"] for r in learning_curve], marker="o", linewidth=2.2, color="#0F4C81", label="SVM Linear (C=1.0)")
    ax1.plot(xs_lc, [r["knn_acc"] for r in learning_curve], marker="s", linewidth=2.0, linestyle="--", color="#0F766E", label="KNN (K=1, Manhattan)")
    for r in learning_curve:
        ax1.annotate(f"{r['svm_acc']:.1f}%", (r["avg_train_samples"], r["svm_acc"]), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8, color="#0F4C81", fontweight="bold")
        ax1.annotate(f"{r['knn_acc']:.1f}%", (r["avg_train_samples"], r["knn_acc"]), textcoords="offset points", xytext=(0, -13), ha="center", fontsize=8, color="#0F766E")
    ax1.set_title("(A) Kurva Pembelajaran — OOF Accuracy", fontsize=10.5, fontweight="bold")
    ax1.set_xlabel("Rata-rata Jumlah Sampel Latih per Fold", fontsize=9.2)
    ax1.set_ylabel("OOF Accuracy (%)", fontsize=9.2)
    ax1.set_ylim(78, 101)
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="lower right", fontsize=8.5)

    ax2.plot(xs_lc, [r["svm_macro_f1"] for r in learning_curve], marker="o", linewidth=2.2, color="#0F4C81", label="SVM Linear (C=1.0)")
    ax2.plot(xs_lc, [r["knn_macro_f1"] for r in learning_curve], marker="s", linewidth=2.0, linestyle="--", color="#0F766E", label="KNN (K=1, Manhattan)")
    for r in learning_curve:
        ax2.annotate(f"{r['svm_macro_f1']:.1f}%", (r["avg_train_samples"], r["svm_macro_f1"]), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8, color="#0F4C81", fontweight="bold")
        ax2.annotate(f"{r['knn_macro_f1']:.1f}%", (r["avg_train_samples"], r["knn_macro_f1"]), textcoords="offset points", xytext=(0, -13), ha="center", fontsize=8, color="#0F766E")
    ax2.set_title("(B) Kurva Pembelajaran — OOF Macro F1-Score", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Rata-rata Jumlah Sampel Latih per Fold", fontsize=9.2)
    ax2.set_ylabel("OOF Macro F1-Score (%)", fontsize=9.2)
    ax2.set_ylim(75, 100)
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(loc="lower right", fontsize=8.5)

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig10_learning_curve_knn_svm.png", dpi=300)
    plt.close(fig)

    # =========================================================================
    # 4. Exact OOF Forensics, Confidence Calibration, & OOD Stress Test
    # =========================================================================
    knn_pred_all = np.empty(n_samples, dtype=object)
    svm_pred_all = np.empty(n_samples, dtype=object)
    svm_conf_all = np.zeros(n_samples, dtype=np.float64)
    svm_margin_all = np.zeros(n_samples, dtype=np.float64)
    knn_conf_all = np.zeros(n_samples, dtype=np.float64)
    knn_margin_all = np.zeros(n_samples, dtype=np.float64)
    ood_ratio_all = np.zeros(n_samples, dtype=np.float64)
    ood_status_all = np.empty(n_samples, dtype=object)
    fold_idx_all = np.zeros(n_samples, dtype=int)

    for fold_no, (tr_idx, te_idx) in enumerate(splits, start=1):
        knn_p = Pipeline([("scaler", StandardScaler()), ("clf", KNeighborsClassifier(n_neighbors=1, metric="manhattan", weights="uniform"))])
        svm_p = Pipeline([("scaler", StandardScaler()), ("clf", SVC(kernel="linear", C=1.0, probability=True, random_state=42))])
        knn_p.fit(X[tr_idx], y[tr_idx])
        svm_p.fit(X[tr_idx], y[tr_idx])

        X_tr_sc = svm_p.named_steps["scaler"].transform(X[tr_idx])
        X_te_sc = svm_p.named_steps["scaler"].transform(X[te_idx])
        thresh = _compute_loo_distance_thresholds(X_tr_sc)
        iso = IsolationForest(n_estimators=200, contamination=0.03, random_state=42).fit(X_tr_sc)

        svm_preds_fold = svm_p.predict(X[te_idx])
        knn_preds_fold = knn_p.predict(X[te_idx])
        svm_probs = svm_p.predict_proba(X[te_idx])
        svm_cls = list(svm_p.named_steps["clf"].classes_)

        for local_i, global_i in enumerate(te_idx):
            fold_idx_all[global_i] = fold_no
            # SVM (gunakan .predict() identik dengan primary_comparison; probabilitas untuk kalibrasi)
            p_vec = svm_probs[local_i]
            order = np.argsort(p_vec)[::-1]
            svm_pred_all[global_i] = str(svm_preds_fold[local_i])
            svm_conf_all[global_i] = float(p_vec[order[0]] * 100.0)
            svm_margin_all[global_i] = float(p_vec[order[0]] - p_vec[order[1]])

            # KNN (gunakan .predict() identik dengan primary_comparison; soft_proba untuk kalibrasi)
            per_c_d, d_all = _knn_class_distances(knn_p, X[global_i])
            k_probs = _knn_soft_proba(per_c_d)
            k_sorted = sorted(k_probs.items(), key=lambda kv: kv[1], reverse=True)
            knn_pred_all[global_i] = str(knn_preds_fold[local_i])
            knn_conf_all[global_i] = float(k_sorted[0][1] * 100.0)
            knn_margin_all[global_i] = float(k_sorted[0][1] - k_sorted[1][1])

            # OOD check (matching ai_engine.py logic)
            min_d = float(d_all.min())
            ratio_p95 = min_d / max(1e-6, thresh["p95"])
            ood_ratio_all[global_i] = ratio_p95
            iso_flag = int(iso.predict(X_te_sc[local_i : local_i + 1])[0]) == -1
            if min_d > thresh["p98"] or (iso_flag and min_d > thresh["p95"]):
                ood_status_all[global_i] = "OUT_OF_DISTRIBUTION"
            elif min_d > thresh["p95"] or iso_flag:
                ood_status_all[global_i] = "BORDERLINE"
            else:
                ood_status_all[global_i] = "IN_DISTRIBUTION"

    # Forensics of all OOF errors (KNN and/or SVM)
    error_cases = []
    for i in range(n_samples):
        k_ok = knn_pred_all[i] == y[i]
        s_ok = svm_pred_all[i] == y[i]
        if not (k_ok and s_ok):
            cat = "Keduanya Salah" if (not k_ok and not s_ok) else ("Hanya KNN Salah" if not k_ok else "Hanya SVM Salah")
            error_cases.append({
                "sample_index": int(i),
                "fold": int(fold_idx_all[i]),
                "true_label": str(y[i]),
                "hands": 1 if y[i] in ONE_HAND_CLASSES else 2,
                "knn_pred": str(knn_pred_all[i]),
                "svm_pred": str(svm_pred_all[i]),
                "svm_conf": round(float(svm_conf_all[i]), 1),
                "svm_margin": round(float(svm_margin_all[i]), 3),
                "ood_status": str(ood_status_all[i]),
                "category": cat,
            })

    # Confidence & Margin Calibration Summary
    svm_ok_mask = svm_pred_all == y
    knn_ok_mask = knn_pred_all == y
    svm_ambig_mask = svm_margin_all < 0.15
    knn_ambig_mask = knn_margin_all < 0.15

    calibration = {
        "svm_conf_correct_mean": round(float(svm_conf_all[svm_ok_mask].mean()), 2),
        "svm_conf_wrong_mean": round(float(svm_conf_all[~svm_ok_mask].mean()), 2),
        "svm_margin_correct_mean": round(float(svm_margin_all[svm_ok_mask].mean()), 3),
        "svm_margin_wrong_mean": round(float(svm_margin_all[~svm_ok_mask].mean()), 3),
        "svm_ambig_count": int(svm_ambig_mask.sum()),
        "svm_ambig_pct": round(float(svm_ambig_mask.mean() * 100.0), 2),
        "svm_acc_when_clear": round(float(svm_ok_mask[~svm_ambig_mask].mean() * 100.0), 2),
        "svm_acc_when_ambig": round(float(svm_ok_mask[svm_ambig_mask].mean() * 100.0), 2) if svm_ambig_mask.any() else 0.0,
        "knn_conf_correct_mean": round(float(knn_conf_all[knn_ok_mask].mean()), 2),
        "knn_conf_wrong_mean": round(float(knn_conf_all[~knn_ok_mask].mean()), 2),
        "knn_margin_correct_mean": round(float(knn_margin_all[knn_ok_mask].mean()), 3),
        "knn_margin_wrong_mean": round(float(knn_margin_all[~knn_ok_mask].mean()), 3),
        "knn_ambig_count": int(knn_ambig_mask.sum()),
        "knn_ambig_pct": round(float(knn_ambig_mask.mean() * 100.0), 2),
        "knn_acc_when_clear": round(float(knn_ok_mask[~knn_ambig_mask].mean() * 100.0), 2),
        "knn_acc_when_ambig": round(float(knn_ok_mask[knn_ambig_mask].mean() * 100.0), 2) if knn_ambig_mask.any() else 0.0,
    }

    # Figure 11: Confidence & Margin Calibration
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=300)
    bp1 = ax1.boxplot(
        [svm_conf_all[svm_ok_mask], svm_conf_all[~svm_ok_mask], knn_conf_all[knn_ok_mask], knn_conf_all[~knn_ok_mask]],
        tick_labels=["SVM\nBenar\n(n=534)", "SVM\nSalah\n(n=20)", "KNN\nBenar\n(n=530)", "KNN\nSalah\n(n=24)"],
        patch_artist=True,
        widths=0.52,
        medianprops={"color": "#111111", "linewidth": 1.8},
    )
    for patch, col in zip(bp1["boxes"], ["#0F4C81", "#B91C1C", "#0F766E", "#D97706"]):
        patch.set_facecolor(col)
        patch.set_alpha(0.75)
    ax1.set_title("(A) Distribusi Skor Keyakinan Prediksi OOF", fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Skor Keyakinan (%)", fontsize=9.2)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    # Panel B: Clear vs Ambiguous Accuracy Comparison
    cats = ["Margin Jelas\n(>= 0,15)", "Margin Ambigu\n(< 0,15)"]
    svm_vals = [calibration["svm_acc_when_clear"], calibration["svm_acc_when_ambig"]]
    knn_vals = [calibration["knn_acc_when_clear"], calibration["knn_acc_when_ambig"]]
    x_pos = np.arange(len(cats))
    w = 0.34
    b1 = ax2.bar(x_pos - w / 2, svm_vals, w, color="#0F4C81", label="SVM Linear")
    b2 = ax2.bar(x_pos + w / 2, knn_vals, w, color="#0F766E", label="KNN (K=1, L1)")
    for bars_g in (b1, b2):
        for bar in bars_g:
            h = bar.get_height()
            ax2.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=8.5, fontweight="bold")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(cats, fontsize=9)
    ax2.set_ylim(0, 112)
    ax2.set_ylabel("Akurasi Aktual OOF (%)", fontsize=9.2)
    ax2.set_title("(B) Akurasi pada Margin Jelas vs Ambigu", fontsize=10.5, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.legend(loc="upper right", fontsize=8.5)

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig11_confidence_calibration.png", dpi=300)
    plt.close(fig)

    # =========================================================================
    # 5. OOD Diagnostics & 3 Synthetic Stress-Test Scenarios
    # =========================================================================
    thresh_full = _compute_loo_distance_thresholds(X_sc)
    iso_full = IsolationForest(n_estimators=200, contamination=0.03, random_state=42).fit(X_sc)

    def eval_ood_batch(X_raw_batch: np.ndarray) -> dict:
        Xb_sc = scaler_full.transform(X_raw_batch)
        dists = np.abs(Xb_sc[:, None, :] - X_sc[None, :, :]).sum(axis=2).min(axis=1)
        iso_flags = iso_full.predict(Xb_sc) == -1
        n_ood = int(((dists > thresh_full["p98"]) | (iso_flags & (dists > thresh_full["p95"]))).sum())
        n_border = int((((dists > thresh_full["p95"]) | iso_flags) & ~((dists > thresh_full["p98"]) | (iso_flags & (dists > thresh_full["p95"])))).sum())
        n_in = len(X_raw_batch) - n_ood - n_border
        return {
            "n": len(X_raw_batch),
            "in_dist": n_in,
            "borderline": n_border,
            "ood": n_ood,
            "flagged_pct": round((n_ood + n_border) / len(X_raw_batch) * 100.0, 2),
            "strict_ood_pct": round(n_ood / len(X_raw_batch) * 100.0, 2),
            "mean_ratio_p95": round(float((dists / max(1e-6, thresh_full["p95"])).mean()), 2),
            "ratios": (dists / max(1e-6, thresh_full["p95"])).tolist(),
        }

    # Scenario 1: Gaussian Random Noise in feature range
    noise_batch = rng.normal(loc=0.0, scale=0.65, size=(200, 128))
    # Scenario 2: Severely perturbed poses (+Gaussian sigma=0.45 on real poses)
    idx_pert = rng.choice(n_samples, size=200, replace=False)
    pert_batch = X[idx_pert] + rng.normal(0.0, 0.45, size=(200, 128))
    # Scenario 3: Occluded 2-hand poses (drop hand 2 on real 2-hand samples)
    two_h_mask = np.array([lbl not in ONE_HAND_CLASSES for lbl in y])
    occ_batch = X[two_h_mask].copy()
    occ_batch[:, 63:128] = 0.0

    ood_noise = eval_ood_batch(noise_batch)
    ood_pert = eval_ood_batch(pert_batch)
    ood_occ = eval_ood_batch(occ_batch)

    oof_in_cnt = int((ood_status_all == "IN_DISTRIBUTION").sum())
    oof_bd_cnt = int((ood_status_all == "BORDERLINE").sum())
    oof_od_cnt = int((ood_status_all == "OUT_OF_DISTRIBUTION").sum())

    ood_summary = {
        "thresholds_full": {k: round(v, 2) for k, v in thresh_full.items()},
        "oof_in_dist_count": oof_in_cnt,
        "oof_in_dist_pct": round(oof_in_cnt / n_samples * 100.0, 2),
        "oof_borderline_count": oof_bd_cnt,
        "oof_borderline_pct": round(oof_bd_cnt / n_samples * 100.0, 2),
        "oof_ood_count": oof_od_cnt,
        "oof_ood_pct": round(oof_od_cnt / n_samples * 100.0, 2),
        "oof_mean_ratio_p95": round(float(ood_ratio_all.mean()), 2),
        "stress_tests": [
            {
                "scenario": "Pose Valid OOF (N=554)",
                "n": n_samples,
                "in_dist": oof_in_cnt,
                "borderline": oof_bd_cnt,
                "ood": oof_od_cnt,
                "flagged_pct": round((oof_bd_cnt + oof_od_cnt) / n_samples * 100.0, 2),
                "strict_ood_pct": round(oof_od_cnt / n_samples * 100.0, 2),
                "mean_ratio_p95": round(float(ood_ratio_all.mean()), 2),
            },
            {"scenario": "Okulasi Tangan ke-2 Hilang (2T→1T)", **{k: v for k, v in ood_occ.items() if k != "ratios"}},
            {"scenario": "Pose Terdistorsi Ekstrem (σ=0,45)", **{k: v for k, v in ood_pert.items() if k != "ratios"}},
            {"scenario": "Derau Acak Gaussian (Pose Non-Isyarat)", **{k: v for k, v in ood_noise.items() if k != "ratios"}},
        ],
    }

    # Figure 12: OOD Diagnostics
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.3), dpi=300)
    bins = np.linspace(0, 3.2, 34)
    ax1.hist(np.clip(ood_ratio_all, 0, 3.2), bins=bins, alpha=0.75, color="#0F766E", label="Sampel Valid OOF (N=554)", density=True)
    ax1.hist(np.clip(ood_pert["ratios"], 0, 3.2), bins=bins, alpha=0.60, color="#D97706", label="Pose Terdistorsi (σ=0,45)", density=True)
    ax1.hist(np.clip(ood_noise["ratios"], 0, 3.2), bins=bins, alpha=0.55, color="#B91C1C", label="Derau Acak Gaussian", density=True)
    ax1.axvline(1.0, color="#111111", linestyle="--", linewidth=1.4, label="Ambang P95 (Rasio = 1,0)")
    ax1.set_title("(A) Distribusi Rasio Jarak Manhattan terhadap P95", fontsize=10.2, fontweight="bold")
    ax1.set_xlabel("Rasio Jarak Manhattan / P95 (dipotong di 3,2)", fontsize=9)
    ax1.set_ylabel("Kepadatan Probabilitas", fontsize=9)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(loc="upper right", fontsize=7.6)

    scen_labels = ["Valid OOF\n(N=554)", "Okulasi\n2T→1T\n(N=227)", "Distorsi\nσ=0,45\n(N=200)", "Derau\nGaussian\n(N=200)"]
    in_pcts = [s["in_dist"] / s["n"] * 100.0 for s in ood_summary["stress_tests"]]
    bd_pcts = [s["borderline"] / s["n"] * 100.0 for s in ood_summary["stress_tests"]]
    od_pcts = [s["ood"] / s["n"] * 100.0 for s in ood_summary["stress_tests"]]
    x_s = np.arange(len(scen_labels))
    ax2.bar(x_s, in_pcts, 0.55, color="#0F766E", label="In-Distribution (Lolos)")
    ax2.bar(x_s, bd_pcts, 0.55, bottom=in_pcts, color="#D97706", label="Borderline (Peringatan)")
    ax2.bar(x_s, od_pcts, 0.55, bottom=np.array(in_pcts) + np.array(bd_pcts), color="#B91C1C", label="Out-of-Distribution (Tolak)")
    for xi, (inp, flg) in enumerate(zip(in_pcts, [b + o for b, o in zip(bd_pcts, od_pcts)])):
        ax2.annotate(f"Tandai:\n{flg:.1f}%", (xi, 102), ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#111111")
    ax2.set_xticks(x_s)
    ax2.set_xticklabels(scen_labels, fontsize=8.3)
    ax2.set_ylim(0, 120)
    ax2.set_ylabel("Proporsi Sampel (%)", fontsize=9)
    ax2.set_title("(B) Hasil Uji Stres Penyaring OOD (IsoForest + P95/P98)", fontsize=10.2, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.legend(loc="lower left", fontsize=7.5, frameon=True, facecolor="white")

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig12_ood_diagnostics.png", dpi=300)
    plt.close(fig)

    payload = {
        "per_class_stats": per_class_stats,
        "centroid_l1_matrix": [[round(float(v), 1) for v in row] for row in centroid_mat],
        "pca_scree": pca_scree,
        "pca_thresholds": {"pc_80": n_pc_80, "pc_90": n_pc_90, "pc_95": n_pc_95},
        "learning_curve": learning_curve,
        "error_cases": error_cases,
        "calibration": calibration,
        "ood_diagnostics": ood_summary,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Saved {OUT_JSON} ({OUT_JSON.stat().st_size:,} bytes)")
    print(f"PCA thresholds: 80%={n_pc_80} PCs, 90%={n_pc_90} PCs, 95%={n_pc_95} PCs")
    print(f"Error cases total: {len(error_cases)} (Both={sum(1 for e in error_cases if e['category']=='Keduanya Salah')}, OnlyKNN={sum(1 for e in error_cases if e['category']=='Hanya KNN Salah')}, OnlySVM={sum(1 for e in error_cases if e['category']=='Hanya SVM Salah')})")
    print("Calibration:", calibration)
    print("OOD Stress Tests:", [(s["scenario"], s["flagged_pct"], s["strict_ood_pct"]) for s in ood_summary["stress_tests"]])
    print("Learning Curve:", [(r["fraction_pct"], r["knn_acc"], r["svm_acc"], r["knn_macro_f1"], r["svm_macro_f1"]) for r in learning_curve])


if __name__ == "__main__":
    main()
