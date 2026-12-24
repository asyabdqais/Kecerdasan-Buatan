"""Modul ekstraksi fitur koordinat sendi tangan BISINDO berbasis MediaPipe Hands."""

from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np
import pandas as pd

# Daftar 11 kelas huruf BISINDO statis (tanpa J karena J bersifat dinamis)
CLASSES = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "K", "L"]
ONE_HAND_CLASSES = {"C", "E", "I", "L"}
TWO_HAND_CLASSES = {"A", "B", "D", "F", "G", "H", "K"}

NUM_LANDMARKS = 21
HAND_FEATURE_DIM = NUM_LANDMARKS * 3  # 63 nilai (x, y, z) per tangan
FEATURE_DIM = HAND_FEATURE_DIM * 2 + 2  # 128 fitur: 2x63 + (dx, dy)
FEATURE_COLUMNS = [f"f{i}" for i in range(FEATURE_DIM)]
CSV_COLUMNS = ["label"] + FEATURE_COLUMNS

# Kandidat kolom pengelompokan subjek/signer untuk Leave-One-Subject-Out (LOSO) CV
SUBJECT_COLUMN_CANDIDATES: Tuple[str, ...] = (
    "subject_id",
    "signer",
    "signer_id",
    "person",
    "person_id",
    "respondent",
    "user_id",
    "participant",
)
SOURCE_COLUMN_CANDIDATES: Tuple[str, ...] = (
    "source",
    "filename",
    "file",
    "image",
    "filepath",
)

# Pemetaan terstruktur 5 kelompok anatomis jari ke indeks landmark MediaPipe (0..20)
FINGER_GROUPS_STRUCTURED: List[Dict[str, Any]] = [
    {
        "group": "ibu_jari",
        "label": "Ibu Jari",
        "landmarks": [1, 2, 3, 4],
        "tip_fix": "Sesuaikan bukaan dan sudut tekuk ibu jari terhadap telapak.",
    },
    {
        "group": "telunjuk",
        "label": "Telunjuk",
        "landmarks": [5, 6, 7, 8],
        "tip_fix": "Luruskan atau arahkan ujung jari telunjuk sejajar bidang kamera.",
    },
    {
        "group": "jari_tengah",
        "label": "Jari Tengah",
        "landmarks": [9, 10, 11, 12],
        "tip_fix": "Rapikan posisi jari tengah agar tidak menutupi sendi lain.",
    },
    {
        "group": "jari_manis",
        "label": "Jari Manis",
        "landmarks": [13, 14, 15, 16],
        "tip_fix": "Sejajarkan tekukan jari manis dengan kontur huruf target.",
    },
    {
        "group": "kelingking",
        "label": "Kelingking",
        "landmarks": [17, 18, 19, 20],
        "tip_fix": "Perhatikan elevasi atau lipatan jari kelingking di tepi tangan.",
    },
]


def detect_subject_groups(df: pd.DataFrame) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """Mendeteksi kolom ID subjek/signer nyata pada dataframe tanpa memalsukan grup.

    Mengembalikan (groups_array, source_column_name) jika ditemukan >= 2 subjek valid,
    atau (None, None) jika dataset tidak memiliki kolom subjek/signer.
    """
    lower_map = {str(col).strip().lower(): str(col) for col in df.columns}

    # 1. Cek kolom subjek eksplisit (subject_id, signer, person, respondent, user_id, dll.)
    for cand in SUBJECT_COLUMN_CANDIDATES:
        col_name = lower_map.get(cand)
        if col_name is not None:
            raw = df[col_name].dropna().astype(str).str.strip()
            if len(raw) == len(df):
                unique_vals = [v for v in raw.unique() if v]
                if 2 <= len(unique_vals) < len(df):
                    return raw.to_numpy(dtype=str), col_name

    # 2. Cek prefix subjek pada kolom filename/source (mis. "subj01/A_001.jpg" atau "s1_A_01.jpg")
    class_set = set(CLASSES)
    for cand in SOURCE_COLUMN_CANDIDATES:
        col_name = lower_map.get(cand)
        if col_name is not None:
            raw = df[col_name].dropna().astype(str).str.strip()
            if len(raw) == len(df):
                extracted = []
                for item in raw:
                    norm = item.replace("\\", "/")
                    parts = [p for p in norm.split("/") if p]
                    token = parts[0] if len(parts) > 1 else parts[0].split("_")[0].split("-")[0]
                    extracted.append(token.strip())
                uniq = {t for t in extracted if t}
                # Pastikan prefix bukan sekadar nama kelas huruf (A..L) dan memiliki >= 2 subjek
                if 2 <= len(uniq) < len(df) and not uniq.issubset(class_set):
                    return np.asarray(extracted, dtype=str), f"{col_name} (prefix)"

    return None, None


def create_hands(
    static_image_mode: bool = False,
    max_num_hands: int = 2,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
):
    """Membuat objek MediaPipe Hands menggunakan API legacy mp.solutions.hands."""
    import mediapipe as mp

    return mp.solutions.hands.Hands(
        static_image_mode=static_image_mode,
        max_num_hands=max_num_hands,
        min_detection_confidence=min_detection_confidence,
        min_tracking_confidence=min_tracking_confidence,
    )


def _normalize_single_hand(hand_landmarks) -> Tuple[np.ndarray, float, np.ndarray]:
    """Menormalisasi 21 landmark satu tangan relatif terhadap pergelangan."""
    landmarks = getattr(hand_landmarks, "landmark", hand_landmarks)
    if len(landmarks) != NUM_LANDMARKS:
        raise ValueError(f"Jumlah landmark harus {NUM_LANDMARKS}, bukan {len(landmarks)}.")

    coords = np.array(
        [[float(lm.x), float(lm.y), float(lm.z)] for lm in landmarks],
        dtype=np.float64,
    )

    # (1) Kurangi seluruh koordinat dengan landmark 0 (pergelangan tangan)
    wrist = coords[0].copy()
    relative = coords - wrist

    # (2) Skala diambil dari jarak terjauh terhadap pergelangan pada bidang x-y saja
    distances_xy = np.linalg.norm(relative[:, :2], axis=1)
    scale = float(np.max(distances_xy))
    if scale < 1e-6:
        scale = 1.0

    normalized = (relative / scale).reshape(-1)
    return normalized, scale, wrist[:2]


def extract_features(multi_hand_landmarks: Optional[Sequence]) -> Optional[np.ndarray]:
    """Mengekstrak vektor fitur 128 dimensi dari hasil deteksi tangan MediaPipe.

    Mengembalikan None jika tidak ada tangan yang terdeteksi.
    """
    if not multi_hand_landmarks:
        return None

    # Urutkan tangan dari kiri ke kanan berdasarkan koordinat x pergelangan (landmark 0)
    sorted_hands = sorted(
        multi_hand_landmarks,
        key=lambda hand: float(getattr(hand, "landmark", hand)[0].x),
    )[:2]

    feat_hand1, scale1, wrist1 = _normalize_single_hand(sorted_hands[0])

    if len(sorted_hands) >= 2:
        feat_hand2, scale2, wrist2 = _normalize_single_hand(sorted_hands[1])
        avg_scale = (scale1 + scale2) / 2.0
        if avg_scale < 1e-6:
            avg_scale = 1.0
        # Selisih posisi pergelangan kedua tangan dibagi skala rata-rata
        wrist_diff = (wrist2 - wrist1) / avg_scale
    else:
        # Isi nol untuk tangan kedua dan selisih pergelangan jika hanya satu tangan
        feat_hand2 = np.zeros(HAND_FEATURE_DIM, dtype=np.float64)
        wrist_diff = np.zeros(2, dtype=np.float64)

    return np.concatenate([feat_hand1, feat_hand2, wrist_diff]).astype(np.float64)
