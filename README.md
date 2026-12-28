# Klasifikasi Isyarat Tangan BISINDO (MediaPipe + KNN)

Proyek UAS Kecerdasan Buatan (pengembangan dari proyek mata kuliah Pengenalan Pola) untuk klasifikasi 11 huruf abjad statis BISINDO (**A, B, C, D, E, F, G, H, I, K, L**) berbasis koordinat sendi tangan menggunakan **MediaPipe Hands** dan **K-Nearest Neighbors (KNN)** dengan pembanding **SVM** dan **Random Forest**. Huruf **J** tidak disertakan karena merupakan isyarat dinamis (memerlukan gerakan).

**Anggota Kelompok:**
- Anggun Cahaya Adinda
- Mutia Putri Elvira
- Nazhiva Syauqi Ayera
- Asyajj The bonty Hunter and imparable and monlucans Abdul Qais

Sistem ini dirancang agar ringan dan bisa dijalankan langsung di laptop biasa tanpa GPU.

## Pembagian Kelas

| Jenis Isyarat | Huruf |
|---|---|
| Satu tangan | `C`, `E`, `I`, `L` |
| Dua tangan | `A`, `B`, `D`, `F`, `G`, `H`, `K` |

## Gambaran Fitur & Metode

1. **Deteksi Sendi:** `mediapipe` (`mp.solutions.hands`, `max_num_hands=2`) mengekstrak 21 titik sendi `(x, y, z)` per tangan.
2. **Normalisasi:** Koordinat tiap tangan digeser relatif terhadap pergelangan (landmark `0`) lalu dibagi jarak terjauh pada bidang `(x, y)` agar tahan pergeseran posisi dan jarak kamera.
3. **Vektor Fitur (128 dimensi):**
   - `f0..f62`: tangan pertama (paling kiri di gambar berdasarkan `x` pergelangan).
   - `f63..f125`: tangan kedua (diisi `0` untuk huruf satu tangan).
   - `f126..f127`: selisih posisi kedua pergelangan `(dx, dy)` dibagi skala rata-rata (diisi `0` untuk satu tangan).
4. **Klasifikasi:** `StandardScaler` + `KNeighborsClassifier`, dengan tuning `GridSearchCV` (5-fold `StratifiedKFold`) pada 80% data latih.

## Hasil Eksperimen (Dataset Diperbarui: 554 Sampel)

- **Dataset gabungan (`dataset_filter/`):** 423 sampel bersih awal (dari 1.368 foto awal) + tambahan foto baru kelas dua tangan (`A, B, D, F, G, H, K`) = **554 sampel bersih** lolos ke `output/landmarks.csv` (`A: 45, B: 30, C: 95, D: 36, E: 59, F: 27, G: 22, H: 36, I: 77, K: 31, L: 96`).
- **Split data:** 80% latih (443 sampel) / 20% uji (111 sampel) secara stratified (`random_state=42`).
- **Parameter terbaik (`GridSearchCV`):** `K = 1`, metrik `manhattan`, bobot `uniform`.
- **Akurasi Cross-Validation (5-fold):** `95,94%` (`0.9594`)
- **Akurasi Data Uji:** `93,69%` (`0.9369`, 104/111 benar) | **Macro Avg F1-Score:** `0.9218` (naik dari `0.8629` pada dataset 423 sampel) | **Weighted F1-Score:** `0.9394`

![Confusion Matrix BISINDO](output/confusion_matrix.png)

## Struktur Proyek

```text
pepol-bisindo/
  bisindo_app/              # Prototipe web Streamlit (KNN, SVM, Random Forest)
    app.py                  # Antarmuka web (upload foto & kamera)
    engine.py               # Pipeline StandardScaler + KNN/SVM/Random Forest
    features.py             # Modul ekstraksi fitur 128 dimensi
    landmarks.csv           # 554 sampel x 128 fitur + label
    requirements.txt
    .streamlit/config.toml  # Tema terang futuristik
  dataset/                  # Foto .jpg per kelas A..L (lokal, tidak di-upload)
  output/
    landmarks.csv           # 554 sampel x 128 fitur + label
    cv_results.csv          # Hasil perbandingan K = 1..15 dari GridSearchCV
    confusion_matrix.csv    # Matriks kebingungan 11x11
    confusion_matrix.png    # Heatmap confusion matrix
    knn_bisindo.joblib      # Model KNN final siap demo
    realtime_log.csv        # Log hasil prediksi per frame saat demo (otomatis dibuat)
  Notebook_UAS_KB_BISINDO.ipynb  # Notebook Google Colab (EDA, preprocessing, KNN vs SVM vs RF, risiko)
  features.py               # Modul ekstraksi fitur 128 dimensi
  capture_dataset.py        # Pengambilan dataset langsung dari webcam
  extract_landmarks.py      # Ekstraksi & filter foto dataset menjadi CSV
  train_knn.py              # Pelatihan, tuning KNN, dan evaluasi
  generate_excel.py         # Generator lembar hitung manual Excel (11 sheet)
  realtime_demo.py          # Demo klasifikasi webcam real-time
  requirements.txt
```

## Cara Menjalankan

Disarankan menggunakan **Python 3.10 – 3.12** agar kompatibel dengan `mediapipe<0.10.30`.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Urutan pemakaian:

```powershell
# 1. Ambil foto dataset lewat webcam (opsional simpan ke folder terpisah via --output-dir)
python capture_dataset.py --output-dir dataset_tambahan --label A --target 10

# 2. Ekstrak landmark dan filter jumlah tangan ke output/landmarks.csv
python extract_landmarks.py

# 3. Latih model KNN dan simpan hasil evaluasi ke folder output/
python train_knn.py

# 4. Jalankan demo real-time lewat webcam (tekan q untuk keluar; log ke output/realtime_log.csv)
python realtime_demo.py

# 5. Jalankan prototipe web Streamlit (unggah foto / kamera)
pip install -r bisindo_app/requirements.txt
streamlit run bisindo_app/app.py
```

## Catatan

- Tampilan webcam di `capture_dataset.py` dan `realtime_demo.py` tidak di-flip agar orientasi kiri-kanan tetap konsisten antara foto latih dan demo langsung.
- Penambahan sampel kelas dua tangan (`A, B, D, F, G, H, K`) meningkatkan keseimbangan data dan menaikkan Macro Avg F1-Score uji dari `0.8629` menjadi `0.9218`.
