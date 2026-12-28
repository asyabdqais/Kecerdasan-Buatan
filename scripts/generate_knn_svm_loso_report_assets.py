"""Skrip evaluasi reproduksibel KNN vs SVM (LOSO / Stratified 5-Fold OOF) & generator 6 gambar 300 DPI.

Menghasilkan:
- docs/report_metrics.json (seluruh metrik aktual tanpa fabrikasi)
- docs/figures/fig1_pipeline_bisindo.png
- docs/figures/fig2_distribusi_dataset.png
- docs/figures/fig3_ablation_knn_svm.png
- docs/figures/fig4_loso_per_fold_comparison.png
- docs/figures/fig5_confusion_matrix_knn_vs_svm.png
- docs/figures/fig6_per_class_f1_comparison.png
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import LeaveOneGroupOut, StratifiedKFold
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn.svm")

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "bisindo_web"
sys.path.insert(0, str(WEB_DIR))

from features import (  # noqa: E402
    CLASSES,
    FEATURE_COLUMNS,
    FINGER_GROUPS_STRUCTURED,
    ONE_HAND_CLASSES,
    TWO_HAND_CLASSES,
    detect_subject_groups,
)

CSV_PATH = WEB_DIR / "landmarks.csv"
DOCS_DIR = ROOT_DIR / "docs"
FIG_DIR = DOCS_DIR / "figures"
METRICS_JSON = DOCS_DIR / "report_metrics.json"

# Palette akademis bersih untuk cetak (latar putih, kontras tinggi)
C_NAVY = "#1B365D"
C_TEAL = "#0F766E"
C_SLATE = "#334155"
C_MUTED = "#64748B"
C_AMBER = "#B45309"
C_RED = "#B91C1C"
C_LIGHT_BG = "#F8FAFC"
C_BORDER = "#CBD5E1"


def configure_matplotlib() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "axes.labelcolor": "#0F172A",
            "axes.edgecolor": "#475569",
            "axes.linewidth": 0.9,
            "xtick.color": "#1E293B",
            "ytick.color": "#1E293B",
            "text.color": "#0F172A",
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
        }
    )


def evaluate_estimator_cv(
    X: np.ndarray,
    y: np.ndarray,
    splits: List[Tuple[np.ndarray, np.ndarray]],
    split_labels: List[str],
    estimator_factory,
    timing_repeats: int = 5,
) -> Dict[str, Any]:
    """Evaluasi leak-free OOF dengan StandardScaler + classifier dilatih ketat di setiap fold."""
    n_total = len(X)
    oof_pred = np.empty(n_total, dtype=object)
    fold_rows: List[Dict[str, Any]] = []
    train_times_ms: List[float] = []
    infer_times_per_sample_ms: List[float] = []

    for idx, ((tr_i, te_i), split_lbl) in enumerate(zip(splits, split_labels)):
        Xtr, ytr = X[tr_i], y[tr_i]
        Xte, yte = X[te_i], y[te_i]

        pipe = Pipeline([("scaler", StandardScaler()), ("clf", estimator_factory())])

        t0 = time.perf_counter()
        pipe.fit(Xtr, ytr)
        train_ms = (time.perf_counter() - t0) * 1000.0
        train_times_ms.append(train_ms)

        # Ukur latensi inferensi rata-rata beberapa pengulangan agar stabil
        t1 = time.perf_counter()
        yp = None
        for _ in range(timing_repeats):
            yp = pipe.predict(Xte)
        elapsed_ms = (time.perf_counter() - t1) * 1000.0
        per_sample_ms = elapsed_ms / (timing_repeats * max(1, len(Xte)))
        infer_times_per_sample_ms.append(per_sample_ms)

        oof_pred[te_i] = yp
        f_acc = float(accuracy_score(yte, yp)) * 100.0
        f_f1 = float(f1_score(yte, yp, average="macro", zero_division=0)) * 100.0
        f_prec = float(precision_score(yte, yp, average="macro", zero_division=0)) * 100.0
        f_rec = float(recall_score(yte, yp, average="macro", zero_division=0)) * 100.0

        fold_rows.append(
            {
                "fold_index": idx + 1,
                "label": split_lbl,
                "n_train": int(len(Xtr)),
                "n_test": int(len(Xte)),
                "correct": int(np.sum(yp == yte)),
                "accuracy": round(f_acc, 2),
                "macro_f1": round(f_f1, 2),
                "macro_precision": round(f_prec, 2),
                "macro_recall": round(f_rec, 2),
                "train_ms": round(train_ms, 2),
                "infer_ms_per_sample": round(per_sample_ms, 4),
            }
        )

    y_pred_str = oof_pred.astype(str)
    oof_correct = int(np.sum(y_pred_str == y))
    oof_acc = float(accuracy_score(y, y_pred_str)) * 100.0
    macro_prec = float(precision_score(y, y_pred_str, average="macro", zero_division=0)) * 100.0
    macro_rec = float(recall_score(y, y_pred_str, average="macro", zero_division=0)) * 100.0
    macro_f1 = float(f1_score(y, y_pred_str, average="macro", zero_division=0)) * 100.0
    weighted_f1 = float(f1_score(y, y_pred_str, average="weighted", zero_division=0)) * 100.0

    cm = confusion_matrix(y, y_pred_str, labels=CLASSES)
    prec_c = precision_score(y, y_pred_str, labels=CLASSES, average=None, zero_division=0) * 100.0
    rec_c = recall_score(y, y_pred_str, labels=CLASSES, average=None, zero_division=0) * 100.0
    f1_c = f1_score(y, y_pred_str, labels=CLASSES, average=None, zero_division=0) * 100.0

    per_class: Dict[str, Dict[str, Any]] = {}
    for i, c in enumerate(CLASSES):
        sup = int(np.sum(y == c))
        per_class[c] = {
            "hands": 1 if c in ONE_HAND_CLASSES else 2,
            "support": sup,
            "tp": int(cm[i, i]),
            "errors": int(sup - cm[i, i]),
            "precision": round(float(prec_c[i]), 2),
            "recall": round(float(rec_c[i]), 2),
            "f1": round(float(f1_c[i]), 2),
        }

    # Ekstrak pasangan huruf tertukar (off-diagonal)
    confused_pairs: List[Dict[str, Any]] = []
    for i in range(len(CLASSES)):
        for j in range(i + 1, len(CLASSES)):
            ab = int(cm[i, j])
            ba = int(cm[j, i])
            if ab + ba > 0:
                confused_pairs.append(
                    {
                        "pair": f"{CLASSES[i]} <-> {CLASSES[j]}",
                        "c1": CLASSES[i],
                        "c2": CLASSES[j],
                        "c1_as_c2": ab,
                        "c2_as_c1": ba,
                        "total_errors": ab + ba,
                    }
                )
    confused_pairs.sort(key=lambda r: (-r["total_errors"], r["pair"]))

    accs = [r["accuracy"] for r in fold_rows]
    f1s = [r["macro_f1"] for r in fold_rows]

    return {
        "oof_correct": oof_correct,
        "oof_total": int(n_total),
        "oof_errors": int(n_total - oof_correct),
        "oof_accuracy": round(oof_acc, 2),
        "macro_precision": round(macro_prec, 2),
        "macro_recall": round(macro_rec, 2),
        "macro_f1": round(macro_f1, 2),
        "weighted_f1": round(weighted_f1, 2),
        "fold_acc_mean": round(float(np.mean(accs)), 2),
        "fold_acc_std": round(float(np.std(accs)), 2),
        "fold_acc_min": round(float(np.min(accs)), 2),
        "fold_acc_max": round(float(np.max(accs)), 2),
        "fold_f1_mean": round(float(np.mean(f1s)), 2),
        "fold_f1_std": round(float(np.std(f1s)), 2),
        "fold_f1_min": round(float(np.min(f1s)), 2),
        "fold_f1_max": round(float(np.max(f1s)), 2),
        "avg_train_ms_per_fold": round(float(np.mean(train_times_ms)), 2),
        "total_train_ms": round(float(np.sum(train_times_ms)), 2),
        "avg_infer_ms_per_sample": round(float(np.mean(infer_times_per_sample_ms)), 4),
        "folds": fold_rows,
        "confusion_matrix": cm.tolist(),
        "per_class": per_class,
        "confused_pairs": confused_pairs,
        "oof_pred": y_pred_str.tolist(),
    }


def compute_region_importance(X: np.ndarray, y: np.ndarray) -> List[Dict[str, Any]]:
    pipe = Pipeline([("scaler", StandardScaler()), ("clf", SVC(kernel="linear", C=1.0, random_state=42))])
    pipe.fit(X, y)
    w = np.mean(np.abs(pipe.named_steps["clf"].coef_), axis=0)
    regions: Dict[str, List[int]] = {}
    for item in FINGER_GROUPS_STRUCTURED:
        idxs: List[int] = []
        for lm in item["landmarks"]:
            idxs.extend([lm * 3, lm * 3 + 1, lm * 3 + 2])
            idxs.extend([63 + lm * 3, 63 + lm * 3 + 1, 63 + lm * 3 + 2])
        regions[item["label"]] = idxs
    regions["Relasi 2 Tangan (dx, dy)"] = [126, 127]

    raw = {k: float(np.sum(w[v])) for k, v in regions.items()}
    total = sum(raw.values()) or 1.0
    out = [{"region": k, "importance_pct": round(v / total * 100.0, 2), "n_features": len(regions[k])} for k, v in raw.items()]
    out.sort(key=lambda r: -r["importance_pct"])
    return out


# ============================================================================
# FIGURE GENERATORS (300 DPI, Print-Ready White Background)
# ============================================================================


def plot_fig1_pipeline(save_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11.5, 4.3))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 4.3)
    ax.axis("off")

    ax.text(
        5.75,
        4.02,
        "Arsitektur Pipeline Pengenalan Abjad Statis BISINDO (128-D -> KNN & SVM -> Validasi Silang LOSO)",
        ha="center",
        va="center",
        fontsize=11.5,
        fontweight="bold",
        color="#0F172A",
    )

    def draw_box(x, y, w, h, title, body, edge=C_NAVY, fill="#F8FAFC", title_bg=C_NAVY):
        box = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.05,rounding_size=0.12",
            linewidth=1.2,
            edgecolor=edge,
            facecolor=fill,
        )
        ax.add_patch(box)
        header = mpatches.FancyBboxPatch(
            (x, y + h - 0.44),
            w,
            0.44,
            boxstyle="round,pad=0.05,rounding_size=0.10",
            linewidth=0,
            facecolor=title_bg,
        )
        ax.add_patch(header)
        ax.text(x + w / 2, y + h - 0.22, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color="white")
        ax.text(x + w / 2, y + (h - 0.44) / 2, body, ha="center", va="center", fontsize=8.0, color="#1E293B", linespacing=1.35)

    def arrow(x1, y1, x2, y2):
        ax.annotate(
            "",
            xy=(x2, y2),
            xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_width=0.22,head_length=0.35", lw=1.35, color="#334155"),
        )

    # Baris atas: 4 tahap utama (Akuisisi -> MediaPipe -> Ekstraksi 128-D -> Pra-pemrosesan Leak-Free)
    y_top = 2.15
    h_top = 1.42
    draw_box(
        0.22, y_top, 2.25, h_top,
        "1. Akuisisi Citra",
        "Foto statis / frame RGB\n11 kelas abjad BISINDO\n(A–L tanpa J)\n4 kelas 1T | 7 kelas 2T",
        edge="#334155", title_bg="#334155",
    )
    draw_box(
        2.95, y_top, 2.45, h_top,
        "2. MediaPipe Hands",
        "Deteksi maks. 2 tangan\n21 landmark (x, y, z)\nper tangan + validasi\naturan jumlah tangan",
        edge=C_TEAL, title_bg=C_TEAL,
    )
    draw_box(
        5.88, y_top, 2.55, h_top,
        "3. Ekstraksi Fitur 128-D",
        "Urut kiri -> kanan (x0)\nTranslasi Wrist-0 & skala XY\nZero-padding 1T (f63..f125)\n+ relasi pergelangan (dx, dy)",
        edge=C_NAVY, title_bg=C_NAVY,
    )
    draw_box(
        8.91, y_top, 2.35, h_top,
        "4. Pra-pemrosesan",
        "StandardScaler (z-score)\nFit KETAT hanya pada\ndata latih tiap fold\n(Zero Data Leakage)",
        edge=C_AMBER, title_bg=C_AMBER,
    )

    arrow(2.53, y_top + h_top / 2, 2.89, y_top + h_top / 2)
    arrow(5.46, y_top + h_top / 2, 5.82, y_top + h_top / 2)
    arrow(8.49, y_top + h_top / 2, 8.85, y_top + h_top / 2)

    # Baris bawah: Klasifikasi Paralel (KNN & SVM) -> Evaluasi Validasi Silang LOSO
    y_bot = 0.25
    h_bot = 1.38
    draw_box(
        0.95, y_bot, 3.05, h_bot,
        "5A. K-Nearest Neighbors (KNN)",
        "K = 1, jarak Manhattan (L1)\nweights = uniform\nSoft-probability (tau = 28.0)\nBerbasis kemiripan lokal 128-D",
        edge=C_TEAL, fill="#F0FDFA", title_bg=C_TEAL,
    )
    draw_box(
        4.45, y_bot, 3.15, h_bot,
        "5B. Support Vector Machine (SVM)",
        "Kernel Linear, C = 1.0\n55 hyperplane OvO (11 kelas)\nKalibrasi probabilitas Platt\nMargin global pada ruang 128-D",
        edge=C_NAVY, fill="#EFF6FF", title_bg=C_NAVY,
    )
    draw_box(
        8.05, y_bot, 3.21, h_bot,
        "6. Validasi Silang LOSO / 5-Fold",
        "Leave-One-Subject-Out (otomatis\nbila subject_id tersedia) /\nStratified 5-Fold OOF Baseline\nMetrik: Acc, Macro F1, CM 11x11",
        edge="#334155", fill="#F8FAFC", title_bg="#1E293B",
    )

    # Konektor dari blok 4 turun lalu bercabang ke 5A & 5B
    ax.plot([10.08, 10.08, 2.47], [y_top - 0.05, 1.88, 1.88], color="#334155", lw=1.3)
    arrow(2.47, 1.88, 2.47, y_bot + h_bot + 0.06)
    arrow(6.02, 1.88, 6.02, y_bot + h_bot + 0.06)

    # Konektor 5A & 5B menuju 6 (keduanya dengan panah tegas)
    ax.plot([4.05, 4.25, 4.25, 9.65], [y_bot + h_bot / 2, y_bot + h_bot / 2, 0.08, 0.08], color="#334155", lw=1.2, ls="--")
    arrow(9.65, 0.08, 9.65, y_bot - 0.02)
    arrow(7.66, y_bot + h_bot / 2, 7.99, y_bot + h_bot / 2)

    fig.tight_layout(pad=0.3)
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig2_distribution(dist_rows: List[Dict[str, Any]], save_path: Path) -> None:
    labels = [r["label"] for r in dist_rows]
    counts = [r["count"] for r in dist_rows]
    colors = [C_TEAL if r["hands"] == 1 else C_NAVY for r in dist_rows]
    mean_val = float(np.mean(counts))

    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    x = np.arange(len(labels))
    bars = ax.bar(x, counts, width=0.64, color=colors, edgecolor="#0F172A", linewidth=0.6, zorder=3)

    ax.axhline(mean_val, color=C_AMBER, linestyle="--", linewidth=1.3, zorder=4, label=f"Rata-rata ({mean_val:.1f} sampel/kelas)")

    for bar, r in zip(bars, dist_rows):
        h = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            h + 1.8,
            f"{h}\n({r['hands']}T)",
            ha="center",
            va="bottom",
            fontsize=8.3,
            fontweight="bold",
            color="#0F172A",
        )

    p1 = mpatches.Patch(facecolor=C_TEAL, edgecolor="#0F172A", linewidth=0.6, label="Kelas 1 Tangan (C, E, I, L)")
    p2 = mpatches.Patch(facecolor=C_NAVY, edgecolor="#0F172A", linewidth=0.6, label="Kelas 2 Tangan (A, B, D, F, G, H, K)")
    l_mean = plt.Line2D([0], [0], color=C_AMBER, linestyle="--", linewidth=1.3, label=f"Rata-rata ({mean_val:.1f} sampel)")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10, fontweight="bold")
    ax.set_xlabel("Kelas Abjad Statis BISINDO (A–L tanpa J)")
    ax.set_ylabel("Jumlah Sampel Valid")
    ax.set_title(f"Distribusi Jumlah Sampel Dataset landmarks.csv (Total N = {sum(counts)} Sampel)")
    ax.set_ylim(0, max(counts) + 26)
    ax.grid(axis="y", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(
        handles=[p1, p2, l_mean],
        loc="upper center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=3,
        frameon=True,
        facecolor="white",
        edgecolor=C_BORDER,
        fontsize=8.3,
    )

    fig.tight_layout()
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig3_ablation(knn_ab: List[Dict[str, Any]], svm_ab: List[Dict[str, Any]], save_path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.6))

    # Panel A: KNN (k = 1, 3, 5, 7 | L1 vs L2)
    ks = [1, 3, 5, 7]
    l1_acc = [next(r["oof_accuracy"] for r in knn_ab if r["k"] == k and r["metric"] == "manhattan") for k in ks]
    l2_acc = [next(r["oof_accuracy"] for r in knn_ab if r["k"] == k and r["metric"] == "euclidean") for k in ks]
    l1_f1 = [next(r["macro_f1"] for r in knn_ab if r["k"] == k and r["metric"] == "manhattan") for k in ks]
    l2_f1 = [next(r["macro_f1"] for r in knn_ab if r["k"] == k and r["metric"] == "euclidean") for k in ks]

    ax1.plot(ks, l1_acc, marker="o", linewidth=2.0, color=C_TEAL, label="Manhattan (L1) — Akurasi")
    ax1.plot(ks, l1_f1, marker="o", linewidth=1.6, linestyle="--", color=C_TEAL, alpha=0.8, label="Manhattan (L1) — Macro F1")
    ax1.plot(ks, l2_acc, marker="s", linewidth=2.0, color=C_SLATE, label="Euclidean (L2) — Akurasi")
    ax1.plot(ks, l2_f1, marker="s", linewidth=1.6, linestyle="--", color=C_SLATE, alpha=0.75, label="Euclidean (L2) — Macro F1")

    for x_v, y_v in zip(ks, l1_acc):
        ax1.annotate(f"{y_v:.2f}%", (x_v, y_v), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.2, fontweight="bold", color=C_TEAL)
    for x_v, y_v in zip(ks, l2_f1):
        ax1.annotate(f"{y_v:.2f}%", (x_v, y_v), textcoords="offset points", xytext=(0, -13), ha="center", fontsize=7.8, color=C_SLATE)

    ax1.scatter([1], [l1_acc[0]], s=110, facecolors="none", edgecolors=C_AMBER, linewidths=2.0, zorder=5)
    ax1.set_xticks(ks)
    ax1.set_xlabel("Jumlah Tetangga Terdekat (k)")
    ax1.set_ylabel("Skor Out-of-Fold (%)")
    ax1.set_title("(A) Sensitivitas Hyperparameter KNN (k & Metrik Jarak)")
    low_a = min(l1_acc + l2_acc + l1_f1 + l2_f1)
    ax1.set_ylim(max(60, low_a - 4.5), 100.5)
    ax1.grid(True, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower left", fontsize=8.0, frameon=True, facecolor="white", edgecolor=C_BORDER)

    # Panel B: SVM (C = 0.1, 1.0, 10.0 | Linear vs RBF)
    cs = [0.1, 1.0, 10.0]
    x_pos = np.arange(len(cs))
    lin_acc = [next(r["oof_accuracy"] for r in svm_ab if r["C"] == c and r["kernel"] == "linear") for c in cs]
    rbf_acc = [next(r["oof_accuracy"] for r in svm_ab if r["C"] == c and r["kernel"] == "rbf") for c in cs]
    lin_f1 = [next(r["macro_f1"] for r in svm_ab if r["C"] == c and r["kernel"] == "linear") for c in cs]
    rbf_f1 = [next(r["macro_f1"] for r in svm_ab if r["C"] == c and r["kernel"] == "rbf") for c in cs]

    ax2.plot(x_pos, lin_acc, marker="o", linewidth=2.0, color=C_NAVY, label="Linear — Akurasi")
    ax2.plot(x_pos, lin_f1, marker="o", linewidth=1.6, linestyle="--", color=C_NAVY, alpha=0.8, label="Linear — Macro F1")
    ax2.plot(x_pos, rbf_acc, marker="^", linewidth=2.0, color=C_AMBER, label="RBF — Akurasi")
    ax2.plot(x_pos, rbf_f1, marker="^", linewidth=1.6, linestyle="--", color=C_AMBER, alpha=0.8, label="RBF — Macro F1")

    for xp, yv in zip(x_pos, lin_acc):
        ax2.annotate(f"{yv:.2f}%", (xp, yv), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.2, fontweight="bold", color=C_NAVY)
    for xp, yv in zip(x_pos, rbf_f1):
        ax2.annotate(f"{yv:.2f}%", (xp, yv), textcoords="offset points", xytext=(0, -13), ha="center", fontsize=7.8, color=C_AMBER)

    ax2.scatter([1], [lin_acc[1]], s=110, facecolors="none", edgecolors=C_RED, linewidths=2.0, zorder=5)
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels([f"C = {c}" for c in cs])
    ax2.set_xlabel("Parameter Regularisasi (C)")
    ax2.set_ylabel("Skor Out-of-Fold (%)")
    ax2.set_title("(B) Sensitivitas Hyperparameter SVM (C & Kernel)")
    low_b = min(lin_acc + rbf_acc + lin_f1 + rbf_f1)
    ax2.set_ylim(max(50, low_b - 5.5), 100.5)
    ax2.grid(True, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="white", edgecolor=C_BORDER)

    fig.tight_layout(w_pad=2.4)
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig4_per_fold(knn_res: Dict[str, Any], svm_res: Dict[str, Any], is_loso: bool, save_path: Path) -> None:
    labels = [f["label"] for f in knn_res["folds"]]
    x = np.arange(len(labels))
    w = 0.36

    knn_acc = [f["accuracy"] for f in knn_res["folds"]]
    svm_acc = [f["accuracy"] for f in svm_res["folds"]]
    knn_f1 = [f["macro_f1"] for f in knn_res["folds"]]
    svm_f1 = [f["macro_f1"] for f in svm_res["folds"]]

    proto_lbl = "Per Subjek (LOSO)" if is_loso else "Per Fold (Stratified 5-Fold OOF)"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.6))

    # Accuracy subplot
    b1 = ax1.bar(x - w / 2, knn_acc, width=w, color=C_TEAL, edgecolor="#0F172A", linewidth=0.5, label=f"KNN (Mean {knn_res['fold_acc_mean']:.2f}% ± {knn_res['fold_acc_std']:.2f}%)", zorder=3)
    b2 = ax1.bar(x + w / 2, svm_acc, width=w, color=C_NAVY, edgecolor="#0F172A", linewidth=0.5, label=f"SVM (Mean {svm_res['fold_acc_mean']:.2f}% ± {svm_res['fold_acc_std']:.2f}%)", zorder=3)
    ax1.axhline(knn_res["fold_acc_mean"], color=C_TEAL, linestyle="--", linewidth=1.1, alpha=0.85, zorder=4)
    ax1.axhline(svm_res["fold_acc_mean"], color=C_NAVY, linestyle=":", linewidth=1.3, alpha=0.9, zorder=4)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.35,
                f"{h:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.6,
                fontweight="bold",
                zorder=6,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.88),
            )
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel("Akurasi (%)")
    ax1.set_title(f"(A) Perbandingan Akurasi {proto_lbl}")
    ax1.set_ylim(max(65, min(knn_acc + svm_acc) - 8), 101.8)
    ax1.grid(axis="y", zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="white", edgecolor=C_BORDER)

    # Macro F1 subplot
    b3 = ax2.bar(x - w / 2, knn_f1, width=w, color=C_TEAL, edgecolor="#0F172A", linewidth=0.5, label=f"KNN (Mean {knn_res['fold_f1_mean']:.2f}% ± {knn_res['fold_f1_std']:.2f}%)", zorder=3)
    b4 = ax2.bar(x + w / 2, svm_f1, width=w, color=C_NAVY, edgecolor="#0F172A", linewidth=0.5, label=f"SVM (Mean {svm_res['fold_f1_mean']:.2f}% ± {svm_res['fold_f1_std']:.2f}%)", zorder=3)
    ax2.axhline(knn_res["fold_f1_mean"], color=C_TEAL, linestyle="--", linewidth=1.1, alpha=0.85, zorder=4)
    ax2.axhline(svm_res["fold_f1_mean"], color=C_NAVY, linestyle=":", linewidth=1.3, alpha=0.9, zorder=4)
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.35,
                f"{h:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.6,
                fontweight="bold",
                zorder=6,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.88),
            )
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Macro F1-Score (%)")
    ax2.set_title(f"(B) Perbandingan Macro F1 {proto_lbl}")
    ax2.set_ylim(max(65, min(knn_f1 + svm_f1) - 8), 102.5)
    ax2.grid(axis="y", zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="white", edgecolor=C_BORDER)

    fig.tight_layout(w_pad=2.4)
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig5_confusion_matrices(knn_res: Dict[str, Any], svm_res: Dict[str, Any], save_path: Path) -> None:
    cm_knn = np.array(knn_res["confusion_matrix"], dtype=int)
    cm_svm = np.array(svm_res["confusion_matrix"], dtype=int)
    vmax = int(max(cm_knn.max(), cm_svm.max()))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 5.1))

    for ax, cm, title in [
        (ax1, cm_knn, f"(A) KNN (K=1, Manhattan)\nAkurasi OOF: {knn_res['oof_accuracy']:.2f}% | Salah: {knn_res['oof_errors']}/{knn_res['oof_total']}"),
        (ax2, cm_svm, f"(B) SVM (Linear, C=1.0)\nAkurasi OOF: {svm_res['oof_accuracy']:.2f}% | Salah: {svm_res['oof_errors']}/{svm_res['oof_total']}"),
    ]:
        im = ax.imshow(cm, interpolation="nearest", cmap="Blues", vmin=0, vmax=vmax)
        ax.set_xticks(np.arange(len(CLASSES)))
        ax.set_yticks(np.arange(len(CLASSES)))
        ax.set_xticklabels(CLASSES, fontsize=9, fontweight="bold")
        ax.set_yticklabels(CLASSES, fontsize=9, fontweight="bold")
        ax.set_xlabel("Label Prediksi")
        ax.set_ylabel("Label Aktual")
        ax.set_title(title, fontsize=10.2, pad=10)

        # Grid halus antar sel
        ax.set_xticks(np.arange(-0.5, len(CLASSES), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(CLASSES), 1), minor=True)
        ax.grid(which="minor", color="#CBD5E1", linestyle="-", linewidth=0.5)
        ax.tick_params(which="minor", bottom=False, left=False)

        thresh = vmax * 0.52
        for i in range(len(CLASSES)):
            for j in range(len(CLASSES)):
                val = cm[i, j]
                if val == 0:
                    color = "#CBD5E1"
                    weight = "normal"
                elif i == j:
                    color = "white" if val > thresh else "#0F172A"
                    weight = "bold"
                else:
                    color = C_RED
                    weight = "bold"
                ax.text(j, i, str(val), ha="center", va="center", fontsize=8.3, color=color, fontweight=weight)

    cbar = fig.colorbar(im, ax=[ax1, ax2], fraction=0.022, pad=0.03)
    cbar.set_label("Jumlah Sampel", fontsize=9)
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig6_per_class_f1(knn_res: Dict[str, Any], svm_res: Dict[str, Any], save_path: Path) -> None:
    x = np.arange(len(CLASSES))
    w = 0.37
    knn_f1 = [knn_res["per_class"][c]["f1"] for c in CLASSES]
    svm_f1 = [svm_res["per_class"][c]["f1"] for c in CLASSES]
    x_labels = [f"{c}\n({'1T' if c in ONE_HAND_CLASSES else '2T'})" for c in CLASSES]

    fig, ax = plt.subplots(figsize=(10.4, 4.8))
    b1 = ax.bar(x - w / 2, knn_f1, width=w, color=C_TEAL, edgecolor="#0F172A", linewidth=0.5, label=f"KNN (Macro F1: {knn_res['macro_f1']:.2f}%)", zorder=3)
    b2 = ax.bar(x + w / 2, svm_f1, width=w, color=C_NAVY, edgecolor="#0F172A", linewidth=0.5, label=f"SVM Linear (Macro F1: {svm_res['macro_f1']:.2f}%)", zorder=3)
    ax.axhline(90.0, color=C_AMBER, linestyle="--", linewidth=1.1, zorder=4, label="Batas Stabilitas Optimal (90%)")

    for bars, col in [(b1, C_TEAL), (b2, C_NAVY)]:
        for bar in bars:
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.55,
                f"{h:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.3,
                fontweight="bold",
                color=col,
                zorder=6,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.7, alpha=0.9),
            )

    ax.set_xticks(x)
    ax.set_xticklabels(x_labels, fontsize=9, fontweight="bold")
    ax.set_xlabel("Kelas Abjad Statis BISINDO (1T = Satu Tangan, 2T = Dua Tangan)")
    ax.set_ylabel("F1-Score Out-of-Fold (%)")
    ax.set_title("Perbandingan F1-Score Per Kelas (A–L): KNN (K=1, L1) vs SVM (Linear, C=1.0)")
    ax.set_ylim(max(60, min(knn_f1 + svm_f1) - 8), 104.5)
    ax.grid(axis="y", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", fontsize=8.8, frameon=True, facecolor="white", edgecolor=C_BORDER)

    fig.tight_layout()
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig7_system_architecture(save_path: Path) -> None:
    """Diagram alur sistem wajib sesuai Tahapan C.5 Proyek UAS:
    Data -> Preprocessing -> Model AI -> API/Inference Service -> Aplikasi -> Pengguna.
    """
    fig, ax = plt.subplots(figsize=(11.8, 3.9))
    ax.set_xlim(0, 11.8)
    ax.set_ylim(0, 3.9)
    ax.axis("off")

    ax.text(
        5.9,
        3.62,
        "Arsitektur Sistem Aplikasi AI BISINDO (Data -> Preprocessing -> Model AI -> API -> Aplikasi -> Pengguna)",
        ha="center",
        va="center",
        fontsize=10.8,
        fontweight="bold",
        color="#0F172A",
    )

    stages = [
        ("1. Data", "Webcam / Foto\nDataset 554 sampel\n11 kelas (A–L)\n(1T & 2T)", "#334155", "#F8FAFC"),
        ("2. Preprocessing", "MediaPipe Hands\n21 landmark 3D\nVektor 128-D\nStandardScaler", C_TEAL, "#F0FDFA"),
        ("3. Model AI", "KNN (K=1, L1)\nSVM (Linear, C=1)\nOOD Guard\n(IsoForest + P98)", C_NAVY, "#EFF6FF"),
        ("4. API / Inference", "FastAPI (server.py)\n/api/predict\n/api/predict-batch\n/api/bootstrap", C_AMBER, "#FFFBEB"),
        ("5. Aplikasi", "Web App (Svelte 5)\nRailway Deployment\n+ Prototipe Lokal\nStreamlit (app.py)", "#1E293B", "#F8FAFC"),
        ("6. Pengguna", "Teman Tuli\nPelajar & Umum\nGuru SLB\n(Input -> Output)", "#0F766E", "#F0FDFA"),
    ]

    w = 1.66
    h = 2.05
    gap = 0.28
    start_x = 0.22
    y0 = 1.12

    for i, (title, body, col, fill) in enumerate(stages):
        x = start_x + i * (w + gap)
        box = mpatches.FancyBboxPatch(
            (x, y0), w, h,
            boxstyle="round,pad=0.04,rounding_size=0.11",
            linewidth=1.2, edgecolor=col, facecolor=fill,
        )
        ax.add_patch(box)
        hdr = mpatches.FancyBboxPatch(
            (x, y0 + h - 0.44), w, 0.44,
            boxstyle="round,pad=0.04,rounding_size=0.09",
            linewidth=0, facecolor=col,
        )
        ax.add_patch(hdr)
        ax.text(x + w / 2, y0 + h - 0.22, title, ha="center", va="center", fontsize=8.5, fontweight="bold", color="white")
        ax.text(x + w / 2, y0 + (h - 0.44) / 2, body, ha="center", va="center", fontsize=7.6, color="#1E293B", linespacing=1.38)

        if i < len(stages) - 1:
            ax.annotate(
                "",
                xy=(x + w + gap - 0.04, y0 + h / 2),
                xytext=(x + w + 0.04, y0 + h / 2),
                arrowprops=dict(arrowstyle="-|>,head_width=0.2,head_length=0.28", lw=1.35, color="#334155"),
            )

    # Feedback / Privasi kamera annotation bar at bottom
    note_box = mpatches.FancyBboxPatch(
        (0.22, 0.18), 11.36, 0.64,
        boxstyle="round,pad=0.04,rounding_size=0.10",
        linewidth=0.9, edgecolor=C_BORDER, facecolor="#F8FAFC", linestyle="--",
    )
    ax.add_patch(note_box)
    ax.text(
        5.9,
        0.50,
        "Privasi & Efisiensi Real-Time: Ekstraksi landmark MediaPipe 128-D berjalan di sisi browser (tanpa unggah video ke server);\n"
        "API FastAPI hanya menerima vektor numerik 128 float (< 1 KB) dan mengembalikan prediksi, skor OOD, XAI jari, serta proyeksi PCA 2D.",
        ha="center",
        va="center",
        fontsize=7.8,
        color="#334155",
        linespacing=1.35,
    )

    fig.tight_layout(pad=0.25)
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_matplotlib()
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(CSV_PATH)
    X = df[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    y = df["label"].to_numpy(dtype=str)

    # 1. Audit kolom subject_id (LOSO vs Stratified 5-Fold fallback)
    subject_groups, subject_col = detect_subject_groups(df)
    is_loso = subject_groups is not None

    if is_loso:
        logo = LeaveOneGroupOut()
        splits = list(logo.split(X, y, groups=subject_groups))
        split_labels = [str(subject_groups[te[0]]) for _, te in splits]
        cv_protocol_name = f"Leave-One-Subject-Out (LOSO, {len(splits)} Subjek via '{subject_col}')"
    else:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        splits = list(skf.split(X, y))
        split_labels = [f"Fold {i + 1}" for i in range(len(splits))]
        cv_protocol_name = "Stratified 5-Fold Out-of-Fold CV (LOSO-Ready; kolom subject_id belum tersedia)"

    # 2. Audit Distribusi Dataset
    counts_ser = df["label"].value_counts()
    dist_rows = [
        {
            "label": c,
            "count": int(counts_ser.get(c, 0)),
            "pct": round(int(counts_ser.get(c, 0)) / len(df) * 100.0, 2),
            "hands": 1 if c in ONE_HAND_CLASSES else 2,
        }
        for c in CLASSES
    ]
    one_hand_total = sum(r["count"] for r in dist_rows if r["hands"] == 1)
    two_hand_total = sum(r["count"] for r in dist_rows if r["hands"] == 2)
    min_cls = min(dist_rows, key=lambda r: r["count"])
    max_cls = max(dist_rows, key=lambda r: r["count"])

    # Verifikasi sifat zero-padding pada sampel 1 tangan vs 2 tangan
    mask_1h = np.isin(y, list(ONE_HAND_CLASSES))
    hand2_energy_1h = float(np.max(np.abs(X[mask_1h, 63:128])))
    hand2_nonzero_2h = int(np.sum(np.abs(X[~mask_1h, 63:126]).sum(axis=1) > 1e-5))

    # 3. Evaluasi Utama: KNN (K=1, Manhattan) vs SVM (Linear, C=1.0, probability=True)
    knn_primary = evaluate_estimator_cv(
        X, y, splits, split_labels,
        lambda: KNeighborsClassifier(n_neighbors=1, metric="manhattan", weights="uniform"),
    )
    svm_primary = evaluate_estimator_cv(
        X, y, splits, split_labels,
        lambda: SVC(kernel="linear", C=1.0, probability=True, random_state=42),
    )

    # Analisis kesepakatan / perbedaan sampel OOF antara KNN & SVM
    yp_knn = np.array(knn_primary["oof_pred"])
    yp_svm = np.array(svm_primary["oof_pred"])
    both_correct = int(np.sum((yp_knn == y) & (yp_svm == y)))
    only_svm_correct = int(np.sum((yp_knn != y) & (yp_svm == y)))
    only_knn_correct = int(np.sum((yp_knn == y) & (yp_svm != y)))
    both_wrong = int(np.sum((yp_knn != y) & (yp_svm != y)))
    agreement_count = int(np.sum(yp_knn == yp_svm))

    # 4. Ablasi Hyperparameter KNN: k in {1, 3, 5, 7} x {manhattan, euclidean}
    knn_ablation: List[Dict[str, Any]] = []
    for metric in ["manhattan", "euclidean"]:
        for k in [1, 3, 5, 7]:
            res = evaluate_estimator_cv(
                X, y, splits, split_labels,
                lambda k=k, m=metric: KNeighborsClassifier(n_neighbors=k, metric=m, weights="uniform"),
            )
            knn_ablation.append(
                {
                    "k": k,
                    "metric": metric,
                    "oof_accuracy": res["oof_accuracy"],
                    "macro_f1": res["macro_f1"],
                    "weighted_f1": res["weighted_f1"],
                    "fold_acc_mean": res["fold_acc_mean"],
                    "fold_acc_std": res["fold_acc_std"],
                    "avg_train_ms_per_fold": res["avg_train_ms_per_fold"],
                    "avg_infer_ms_per_sample": res["avg_infer_ms_per_sample"],
                    "oof_errors": res["oof_errors"],
                }
            )

    # 5. Ablasi Hyperparameter SVM: C in {0.1, 1.0, 10.0} x {linear, rbf}
    svm_ablation: List[Dict[str, Any]] = []
    for kernel in ["linear", "rbf"]:
        for c_val in [0.1, 1.0, 10.0]:
            res = evaluate_estimator_cv(
                X, y, splits, split_labels,
                lambda c=c_val, kr=kernel: SVC(kernel=kr, C=c, probability=True, random_state=42),
            )
            svm_ablation.append(
                {
                    "kernel": kernel,
                    "C": c_val,
                    "oof_accuracy": res["oof_accuracy"],
                    "macro_f1": res["macro_f1"],
                    "weighted_f1": res["weighted_f1"],
                    "fold_acc_mean": res["fold_acc_mean"],
                    "fold_acc_std": res["fold_acc_std"],
                    "avg_train_ms_per_fold": res["avg_train_ms_per_fold"],
                    "avg_infer_ms_per_sample": res["avg_infer_ms_per_sample"],
                    "oof_errors": res["oof_errors"],
                }
            )

    # 6. Pentingnya Wilayah Anatomis Jari dari Bobot Hyperplane SVM Linear
    region_importance = compute_region_importance(X, y)

    # 7. Simpan seluruh metrik ke docs/report_metrics.json (tanpa array prediksi mentah agar ringkas)
    knn_clean = {k: v for k, v in knn_primary.items() if k != "oof_pred"}
    svm_clean = {k: v for k, v in svm_primary.items() if k != "oof_pred"}

    report_data = {
        "dataset": {
            "csv_path": str(CSV_PATH.relative_to(ROOT_DIR)),
            "n_samples": int(len(df)),
            "n_columns": int(len(df.columns)),
            "feature_dim": len(FEATURE_COLUMNS),
            "n_classes": len(CLASSES),
            "classes": CLASSES,
            "one_hand_classes": sorted(ONE_HAND_CLASSES),
            "two_hand_classes": sorted(TWO_HAND_CLASSES),
            "one_hand_samples": one_hand_total,
            "one_hand_pct": round(one_hand_total / len(df) * 100.0, 2),
            "two_hand_samples": two_hand_total,
            "two_hand_pct": round(two_hand_total / len(df) * 100.0, 2),
            "min_class": min_cls,
            "max_class": max_cls,
            "imbalance_ratio": round(max_cls["count"] / max(1, min_cls["count"]), 2),
            "max_abs_hand2_on_1h_samples": hand2_energy_1h,
            "nonzero_hand2_on_2h_samples": hand2_nonzero_2h,
            "distribution": dist_rows,
        },
        "cv_protocol": {
            "is_loso_active": is_loso,
            "subject_column": subject_col,
            "n_splits": len(splits),
            "protocol_name": cv_protocol_name,
        },
        "primary_comparison": {
            "KNN": knn_clean,
            "SVM": svm_clean,
            "agreement": {
                "both_correct": both_correct,
                "only_svm_correct": only_svm_correct,
                "only_knn_correct": only_knn_correct,
                "both_wrong": both_wrong,
                "prediction_agreement_count": agreement_count,
                "prediction_agreement_pct": round(agreement_count / len(df) * 100.0, 2),
            },
        },
        "knn_ablation": knn_ablation,
        "svm_ablation": svm_ablation,
        "region_importance": region_importance,
    }

    METRICS_JSON.write_text(json.dumps(report_data, indent=2, ensure_ascii=False), encoding="utf-8")

    # 8. Bangun 6 Gambar Akademis 300 DPI
    plot_fig1_pipeline(FIG_DIR / "fig1_pipeline_bisindo.png")
    plot_fig2_distribution(dist_rows, FIG_DIR / "fig2_distribusi_dataset.png")
    plot_fig3_ablation(knn_ablation, svm_ablation, FIG_DIR / "fig3_ablation_knn_svm.png")
    plot_fig4_per_fold(knn_clean, svm_clean, is_loso, FIG_DIR / "fig4_loso_per_fold_comparison.png")
    plot_fig5_confusion_matrices(knn_clean, svm_clean, FIG_DIR / "fig5_confusion_matrix_knn_vs_svm.png")
    plot_fig6_per_class_f1(knn_clean, svm_clean, FIG_DIR / "fig6_per_class_f1_comparison.png")
    plot_fig7_system_architecture(FIG_DIR / "fig7_arsitektur_sistem_aplikasi.png")

    # 9. Cetak ringkasan hasil reproduksibel ke stdout
    print("=" * 78)
    print("AUDIT DATASET & PROTOKOL VALIDASI")
    print("=" * 78)
    print(f"File CSV          : {CSV_PATH}")
    print(f"Total Sampel      : {len(df)} | Kolom: {len(df.columns)} (label + 128 fitur)")
    print(f"Kolom subject_id  : {subject_col if is_loso else 'TIDAK ADA (Stratified 5-Fold OOF Fallback, LOSO-Ready)'}")
    print(f"Protokol Aktif    : {cv_protocol_name}")
    print(f"1-Tangan (C,E,I,L): {one_hand_total} ({one_hand_total/len(df)*100:.2f}%) | 2-Tangan: {two_hand_total} ({two_hand_total/len(df)*100:.2f}%)")
    print(f"Min/Max Kelas     : {min_cls['label']} ({min_cls['count']}) vs {max_cls['label']} ({max_cls['count']}) | Rasio: {max_cls['count']/min_cls['count']:.2f}x")
    print(f"Zero-pad 1T max   : {hand2_energy_1h:.6f} | 2T aktif penuh: {hand2_nonzero_2h}/{two_hand_total}")

    print("\n" + "=" * 78)
    print("PERBANDINGAN UTAMA OOF: KNN (K=1, Manhattan) vs SVM (Linear, C=1.0)")
    print("=" * 78)
    for label_m, m in [("KNN (K=1, L1)", knn_clean), ("SVM (Linear, C=1)", svm_clean)]:
        print(
            f"{label_m:<18} | Acc={m['oof_accuracy']:6.2f}% ({m['oof_correct']}/{m['oof_total']}) | "
            f"MacroP={m['macro_precision']:6.2f}% | MacroR={m['macro_recall']:6.2f}% | "
            f"MacroF1={m['macro_f1']:6.2f}% | WtF1={m['weighted_f1']:6.2f}% | "
            f"Mean±Std={m['fold_acc_mean']:.2f}±{m['fold_acc_std']:.2f}% | "
            f"Train={m['avg_train_ms_per_fold']:.2f}ms | Infer={m['avg_infer_ms_per_sample']:.4f}ms/sampel"
        )
    print(
        f"Agreement OOF     : BothRight={both_correct}, OnlySVM={only_svm_correct}, "
        f"OnlyKNN={only_knn_correct}, BothWrong={both_wrong}, Agree={agreement_count}/{len(df)} ({agreement_count/len(df)*100:.2f}%)"
    )

    print("\n--- Per-Fold Breakdown ---")
    for fk, fs in zip(knn_clean["folds"], svm_clean["folds"]):
        print(
            f"{fk['label']:<8} (n={fk['n_test']:>3}) | KNN Acc={fk['accuracy']:6.2f}% F1={fk['macro_f1']:6.2f}% | "
            f"SVM Acc={fs['accuracy']:6.2f}% F1={fs['macro_f1']:6.2f}%"
        )

    print("\n--- Per-Class Metrics (KNN vs SVM) ---")
    print(f"{'Kls':<4} {'T':<3} {'N':>4} | {'KNN-P':>6} {'KNN-R':>6} {'KNN-F1':>7} | {'SVM-P':>6} {'SVM-R':>6} {'SVM-F1':>7} | {'Delta F1':>8}")
    for c in CLASSES:
        pk = knn_clean["per_class"][c]
        ps = svm_clean["per_class"][c]
        df1 = ps["f1"] - pk["f1"]
        print(
            f"{c:<4} {pk['hands']}T  {pk['support']:>4} | "
            f"{pk['precision']:6.2f} {pk['recall']:6.2f} {pk['f1']:7.2f} | "
            f"{ps['precision']:6.2f} {ps['recall']:6.2f} {ps['f1']:7.2f} | {df1:+8.2f}"
        )

    print("\n--- Top Confused Pairs ---")
    print("KNN:", knn_clean["confused_pairs"][:6])
    print("SVM:", svm_clean["confused_pairs"][:6])

    print("\n--- KNN Hyperparameter Ablation ---")
    for r in knn_ablation:
        print(
            f"KNN k={r['k']} {r['metric']:<9} | Acc={r['oof_accuracy']:6.2f}% | MacroF1={r['macro_f1']:6.2f}% | "
            f"Std={r['fold_acc_std']:4.2f}% | Infer={r['avg_infer_ms_per_sample']:.4f} ms/s | Err={r['oof_errors']}"
        )

    print("\n--- SVM Hyperparameter Ablation ---")
    for r in svm_ablation:
        print(
            f"SVM {r['kernel']:<6} C={r['C']:<4} | Acc={r['oof_accuracy']:6.2f}% | MacroF1={r['macro_f1']:6.2f}% | "
            f"Std={r['fold_acc_std']:4.2f}% | Train={r['avg_train_ms_per_fold']:6.2f}ms | Infer={r['avg_infer_ms_per_sample']:.4f} ms/s | Err={r['oof_errors']}"
        )

    print("\n--- Region Importance (Linear SVM |w|) ---")
    for r in region_importance:
        print(f"  {r['region']:<26}: {r['importance_pct']:5.2f}% ({r['n_features']} fitur)")

    print("\nMetrik JSON & 6 gambar 300 DPI berhasil dibuat di:", DOCS_DIR)


if __name__ == "__main__":
    main()
