# Sistem Pengenalan Abjad Statis Bahasa Isyarat Indonesia (BISINDO) Berbasis Ekstraksi Fitur Landmark Tangan 128-Dimensi Menggunakan Metode K-Nearest Neighbors (KNN) dan Support Vector Machine (SVM) dengan Validasi Silang Leave-One-Subject-Out (LOSO)

**Laporan Proyek Ujian Akhir Semester (UAS) — Mata Kuliah Kecerdasan Buatan**  
**Tema:** Perancangan dan Implementasi Sistem AI untuk Menyelesaikan Permasalahan Nyata

**Anggota Kelompok:**
- Anggun Cahaya Adinda
- Asyajj Abdul Qais
- M. Zacky Pratama
- Mutia Putri Elvira
- Nazhiva Syauqi Ayera

**Institusi:**
Program Studi S1 Teknik Informatika  
Fakultas Sains dan Teknologi  
Universitas Islam Negeri Sultan Syarif Kasim Riau  
Pekanbaru, 2026

---

## ABSTRAK

Pengenalan abjad Bahasa Isyarat Indonesia (BISINDO) secara otomatis menghadapi tantangan geometris yang tidak ringan karena memadukan pola satu tangan dan dua tangan dengan variasi ukuran telapak, jarak kamera, serta kemiripan konfigurasi jari antarhuruf. Penelitian dan proyek UAS ini merancang, mengimplementasikan, serta mengevaluasi secara komparatif sistem pengenalan 11 abjad statis BISINDO (A–L tanpa J) berbasis ekstraksi vektor fitur landmark tangan 128-dimensi (`features.py`) menggunakan metode *K-Nearest Neighbors* (KNN) dan *Support Vector Machine* (SVM) di bawah kerangka validasi silang *Leave-One-Subject-Out* (LOSO) bebas kebocoran data (`ai_engine.py`), lengkap dengan integrasi layanan REST API FastAPI dan prototipe aplikasi web serta Streamlit. Dataset primer dikumpulkan secara mandiri melalui webcam laptop (1.368 foto awal dari 12 partisipan menghasilkan 423 sampel bersih, lalu ditambah foto khusus kelas dua tangan hingga mencapai $N = 554$ sampel valid pada `landmarks.csv`). Audit dataset menunjukkan belum tersedianya kolom `subject_id`, sehingga evaluasi empiris dijalankan menggunakan *Stratified 5-Fold Out-of-Fold* (OOF) bebas kebocoran data seraya menyediakan mekanisme aktivasi otomatis LOSO. Hasil eksperimen membuktikan SVM Linear ($C = 1{,}0$) meraih akurasi OOF **96,39%** (534/554), Macro F1 **95,09%**, dan latensi inferensi **0,0301 ms/sampel**, melampaui KNN ($K = 1$, Manhattan) dengan akurasi **95,67%** (530/554), Macro F1 **94,20%**, dan latensi **0,1948 ms/sampel**. Peningkatan terbesar SVM terjadi pada huruf B (+10,55 poin F1 dari 77,97% menjadi 88,52%), sementara KNN unggul pada waktu latih (7,72 ms/fold vs 73,59 ms/fold) dan nol kesalahan lintas domain 1T↔2T. Evaluasi sistem turut dilengkapi analisis enam risiko operasional (`R-01` s.d. `R-06`) beserta strategi mitigasinya, termasuk penyaring *Out-of-Distribution* (OOD) berbasis *Isolation Forest* dan ambang jarak Manhattan.

**Kata Kunci:** BISINDO, MediaPipe Hands, Ekstraksi Fitur 128-Dimensi, *K-Nearest Neighbors*, *Support Vector Machine*, *Leave-One-Subject-Out* (LOSO), FastAPI, Prototipe AI.

---

## BAB I — PENDAHULUAN

### 1.1 Latar Belakang

Bahasa Isyarat Indonesia (BISINDO) merupakan sistem komunikasi visual alami yang berkembang dan digunakan secara luas oleh komunitas Tuli di Indonesia. Berbeda dari Sistem Isyarat Bahasa Indonesia (SIBI) yang diadaptasi dari bahasa isyarat Amerika (ASL) dengan dominasi gestur satu tangan, sebagian besar abjad BISINDO memanfaatkan kombinasi dua tangan secara simultan untuk membentuk kontur huruf secara ikonis. Pada cakupan 11 abjad statis awal (A hingga L tanpa J), terdapat empat kelas satu tangan (`C, E, I, L`) dan tujuh kelas dua tangan (`A, B, D, F, G, H, K`). Di lapangan, masih terdapat kesenjangan komunikasi antara Teman Tuli dan masyarakat dengar karena keterbatasan media pembelajaran interaktif yang mampu membaca gestur secara langsung dan memberi umpan balik korektif tanpa perangkat keras khusus.

Pendekatan pengenalan citra berbasis piksel mentah seperti jaringan konvolusional mendalam kerap sensitif terhadap perubahan latar belakang, pencahayaan, warna kulit, posisi tangan dalam bingkai, serta membutuhkan korpus citra besar dan akselerator GPU agar dapat berjalan real-time. Sebagai alternatif yang ringan, transparan, dan tetap akurat pada laptop standar, ekstraksi kerangka sendi (*hand landmarks*) melalui MediaPipe Hands memetakan setiap tangan ke dalam 21 titik koordinat tiga dimensi $(x, y, z)$, yang dalam kajian pengenalan abjad BISINDO terkini terbukti efektif dipasangkan dengan klasifier pembelajaran mesin berbasis margin (Wiliam et al., 2024). Meski demikian, koordinat mentah MediaPipe masih terikat pada posisi tangan terhadap sudut bingkai serta ukuran telapak yang berubah mengikuti jarak kamera, sehingga memerlukan normalisasi geometris menjadi vektor fitur 128-dimensi yang invarian terhadap translasi dan skala.

Pada ruang fitur tabular 128-dimensi dengan ratusan sampel, pemilihan metode klasifikasi menentukan keseimbangan antara ketepatan prediksi, ketahanan terhadap ketidakseimbangan kelas, dan kecepatan inferensi. Proyek ini membandingkan dua paradigma klasifikasi yang kontras: *K-Nearest Neighbors* (KNN) sebagai wakil *instance-based learning* berbasis jarak lokal Manhattan ($L_1$), melawan *Support Vector Machine* (SVM) sebagai pemisah *maximum-margin* global berbasis hyperplane linear. Kedua metode diuji pada partisi identik bebas kebocoran data (*zero data leakage*), dirancang mendukung protokol validasi silang *Leave-One-Subject-Out* (LOSO) guna mencegah *identity leakage*, serta diintegrasikan ke dalam layanan API FastAPI dan prototipe aplikasi web yang dapat diuji langsung oleh pengguna.

### 1.2 Rumusan Masalah

1. Bagaimana merumuskan dan mengimplementasikan ekstraksi vektor fitur landmark tangan 128-dimensi yang invarian terhadap translasi posisi dan skala jarak kamera, serta mampu merepresentasikan kelas abjad BISINDO satu tangan maupun dua tangan secara seragam?
2. Bagaimana perbandingan kinerja klasifikasi (Accuracy, Macro Precision, Macro Recall, Macro F1-Score, Weighted F1-Score), sensitivitas hyperparameter, pola kesalahan *confusion matrix*, serta efisiensi komputasi antara metode KNN dan SVM pada ruang fitur 128-dimensi?
3. Bagaimana merancang protokol evaluasi *Leave-One-Subject-Out* (LOSO) bebas kebocoran data untuk mencegah bias ketergantungan penutur, sekaligus mengintegrasikan model ke dalam arsitektur layanan API dan prototipe aplikasi beserta analisis risiko dan mitigasinya?

### 1.3 Tujuan Penelitian

1. Merancang dan memverifikasi integritas pipeline ekstraksi fitur 128-dimensi dari 21 landmark 3D MediaPipe Hands (`features.py` dan `extract_landmarks.py`) serta mengevaluasi kualitas dataset `landmarks.csv`.
2. Mengimplementasikan dan membandingkan secara empiris metode KNN dan SVM—beserta eksperimen ablasi hyperparameter—pada partisi evaluasi identik bebas kebocoran data.
3. Merancang arsitektur sistem end-to-end (`Data → Preprocessing → Model AI → API/Inference Service → Aplikasi → Pengguna`) dan membangun prototipe aplikasi AI yang dapat dijalankan dan diuji secara langsung.
4. Menganalisis pola kesalahan melalui *Confusion Matrix* $11 \times 11$, merumuskan keterbatasan sistem, serta mengidentifikasi risiko operasional beserta strategi mitigasinya.

### 1.4 Calon Pengguna dan Manfaat Sistem

Sesuai tujuan perancangan sistem AI untuk menyelesaikan permasalahan nyata, prototipe ini ditujukan bagi empat kelompok calon pengguna utama:

1. **Komunitas Tuli (Teman Tuli):** Memperoleh alat bantu penerjemahan ejaan abjad BISINDO ke teks dan suara (*text-to-speech* bahasa Indonesia) guna memudahkan interaksi dasar dengan masyarakat dengar.
2. **Pelajar dan Masyarakat Umum Pemula BISINDO:** Memperoleh media latihan mandiri yang interaktif melalui panduan visual huruf, pemeriksaan pose real-time, serta umpan balik koreksi jari (*Explainable AI* per kelompok jari).
3. **Guru dan Pengajar Sekolah Luar Biasa (SLB):** Memanfaatkan fitur uji massal (*batch evaluation*) dan kuis abjad untuk mengevaluasi ketepatan peragaan isyarat siswa secara cepat dan terukur dalam format tabel/CSV.
4. **Peneliti dan Pengembang AI Isyarat:** Memperoleh *baseline* terbuka berbasis fitur 128-dimensi, evaluasi bebas kebocoran data (5-Fold OOF & LOSO-Ready), serta layanan REST API modular yang dapat diuji atau diperluas ke kelas huruf berikutnya.

Manfaat utama sistem meliputi peningkatan aksesibilitas komunikasi inklusif, tersedianya alat belajar BISINDO ringan tanpa GPU khusus, serta dokumentasi metodologi perbandingan KNN vs SVM yang transparan dan reproduksibel.

### 1.5 Batasan Masalah

1. Kelas target mencakup **11 abjad statis BISINDO** (`A, B, C, D, E, F, G, H, I, K, L`). Huruf `J` dikecualikan karena melibatkan lintasan gerak dinamis (*temporal trajectory*) di luar cakupan inferensi satu frame statis.
2. Evaluasi dilakukan terhadap dataset primer `landmarks.csv` berjumlah 554 sampel valid yang lolos penyaringan MediaPipe Hands dan aturan validasi jumlah tangan.
3. Algoritma klasifikasi dibatasi pada perbandingan **KNN** dan **SVM** beserta variasi hyperparameter keduanya pada ruang fitur 128-dimensi (tanpa *ensemble* ataupun *deep learning* piksel mentah).
4. Audit dataset memastikan kolom `subject_id` belum tersedia di `landmarks.csv` saat laporan disusun; oleh karena itu seluruh metrik empiris pada Bab V dilaporkan secara jujur menggunakan *Stratified 5-Fold Out-of-Fold* CV bebas kebocoran data, disertai mekanisme LOSO otomatis yang langsung aktif begitu label subjek ditambahkan.

---

## BAB II — LANDASAN TEORI DAN ARSITEKTUR EKSTRAKSI FITUR 128-DIMENSI

### 2.1 Bahasa Isyarat Indonesia (BISINDO) dan Pemetaan 1 Tangan vs 2 Tangan

BISINDO memiliki struktur fonologi visual yang bertumpu pada bentuk tangan (*handshape*), orientasi telapak (*orientation*), lokasi relatif (*location*), dan gerakan (*movement*). Untuk abjad statis, pembeda utama terletak pada konfigurasi kelima jari serta posisi relatif antara tangan kiri dan kanan. Pada implementasi repositori (`features.py` dan `ai_engine.py`), 11 kelas statis dipetakan secara eksplisit ke dalam `ONE_HAND_CLASSES = {"C", "E", "I", "L"}` dan `TWO_HAND_CLASSES = {"A", "B", "D", "F", "G", "H", "K"}`, seperti disajikan pada Tabel 2.1.

**Tabel 2.1.** Pemetaan Karakteristik Geometris 11 Abjad Statis BISINDO

| Huruf | Kategori | Jumlah Tangan | Ciri Geometris Utama Konfigurasi Jari |
|:---:|:---:|:---:|:---|
| **A** | Dua Tangan | 2 | Ujung telunjuk kedua tangan dipertemukan membentuk puncak segitiga huruf A. |
| **B** | Dua Tangan | 2 | Satu tangan berdiri vertikal sebagai batang, tangan lain melengkung membentuk perut B. |
| **C** | Satu Tangan | 1 | Ibu jari dan keempat jari lain melengkung membentuk busur setengah lingkaran C. |
| **D** | Dua Tangan | 2 | Satu tangan tegak lurus sebagai garis vertikal, tangan lain melengkung menempel membentuk D. |
| **E** | Satu Tangan | 1 | Jari-jari ditekuk sejajar secara horizontal menyerupai tiga garis huruf E. |
| **F** | Dua Tangan | 2 | Dua jari satu tangan menempel horizontal pada jari tegak tangan lainnya membentuk F. |
| **G** | Dua Tangan | 2 | Kedua tangan membentuk posisi kepalan dan kait berdekatan khas huruf G BISINDO. |
| **H** | Dua Tangan | 2 | Kedua tangan sejajar dengan jari penghubung horizontal di tengah menyerupai H. |
| **I** | Satu Tangan | 1 | Jari kelingking diacungkan tegak lurus ke atas sementara jari lainnya terlipat. |
| **K** | Dua Tangan | 2 | Satu tangan tegak vertikal, dua jari tangan lain menempel menyudut membentuk cabang K. |
| **L** | Satu Tangan | 1 | Ibu jari dan telunjuk direntangkan membentuk sudut siku-siku $90^\circ$. |

### 2.2 Deteksi 21 Landmark Tangan 3D dengan MediaPipe Hands

MediaPipe Hands (Lugaresi et al., 2019; Zhang et al., 2020) menerapkan pipeline dua tahap (*palm detector* diikuti *hand landmark regressor*) untuk melokalisasi 21 titik sendi kunci per tangan dalam koordinat ternormalisasi $(x, y, z)$. Koordinat $x$ dan $y$ berada pada rentang $[0, 1]$ terhadap dimensi citra, sedangkan $z$ menyatakan kedalaman relatif terhadap pergelangan tangan (landmark 0) dengan skala sebanding terhadap sumbu $x$.

Dalam pembangunan dataset (`extract_landmarks.py`), MediaPipe dijalankan dalam mode gambar statis (`static_image_mode=True`, `max_num_hands=2`, `min_detection_confidence=0.5`). Setiap citra harus melewati dua saringan: (1) minimal satu tangan terdeteksi, dan (2) jumlah tangan terdeteksi wajib tepat sesuai aturan kelas (`expected_hands = 1` untuk `C, E, I, L`; `expected_hands = 2` untuk `A, B, D, F, G, H, K`). Ke-21 titik sendi dikelompokkan dalam `features.py` menjadi pergelangan (indeks `0`) dan lima rantai jari: Ibu Jari (`[1–4]`), Telunjuk (`[5–8]`), Jari Tengah (`[9–12]`), Jari Manis (`[13–16]`), serta Kelingking (`[17–20]`).

### 2.3 Formulasi Matematis Ekstraksi Fitur 128-Dimensi

Transformasi dari koordinat mentah MediaPipe menjadi vektor fitur berdimensi tetap 128 diimplementasikan pada `_normalize_single_hand()` dan `extract_features()` dalam `features.py`. Alur pemrosesan fitur hingga evaluasi model diilustrasikan pada Gambar 2.1.

![Arsitektur Pipeline Pengenalan Abjad Statis BISINDO](figures/fig1_pipeline_bisindo.png)

**Gambar 2.1.** Pipeline pemrosesan fitur 128-dimensi, pra-pemrosesan bebas kebocoran data, klasifikasi paralel KNN dan SVM, serta evaluasi validasi silang LOSO / Stratified 5-Fold.

Tahapan matematis ekstraksi fitur 128-dimensi didefinisikan sebagai berikut:

**1. Pengurutan Tangan Kiri ke Kanan (*Spatial Ordering*)**  
Daftar tangan terdeteksi diurutkan menaik berdasarkan koordinat horizontal pergelangan ($x_0$) dan dibatasi maksimum dua tangan:

$$\mathcal{H}_{\text{urut}} = \operatorname{sort}\bigl(\mathcal{H},\; \text{key}=x_0^{(h)}\bigr)_{1:\min(2, |\mathcal{H}|)}$$

**2. Translasi Relatif Terhadap Pergelangan Tangan (Wrist-0)**  
Untuk setiap tangan $h \in \{1, 2\}$ dengan koordinat $\mathbf{p}_i^{(h)} = (x_i^{(h)}, y_i^{(h)}, z_i^{(h)})^\top$ pada $i = 0, 1, \dots, 20$, seluruh titik ditranslasikan terhadap pergelangan $\mathbf{p}_0^{(h)}$ agar invarian terhadap posisi tangan dalam bingkai kamera:

$$x'^{(h)}_i = x_i^{(h)} - x_0^{(h)}, \qquad y'^{(h)}_i = y_i^{(h)} - y_0^{(h)}, \qquad z'^{(h)}_i = z_i^{(h)} - z_0^{(h)}$$

**3. Normalisasi Skala Bidang XY**  
Faktor skala $s_h$ diambil dari jarak Euclidean terjauh terhadap pergelangan pada bidang citra $(x, y)$ saja agar fluktuasi kedalaman $z$ tidak mendistorsi skala (dengan penjagaan numerik $s_h \leftarrow 1{,}0$ bila $s_h < 10^{-6}$):

$$s_h = \max_{0 \le i \le 20} \sqrt{\bigl(x'^{(h)}_i\bigr)^2 + \bigl(y'^{(h)}_i\bigr)^2}, \qquad \tilde{\mathbf{p}}_i^{(h)} = \frac{1}{s_h}\bigl(x'^{(h)}_i,\; y'^{(h)}_i,\; z'^{(h)}_i\bigr)^\top$$

**4. Penanganan Kelas Satu Tangan (*Zero-Padding*) dan Relasi Antarpergelangan**  
Pada gestur dua tangan, selisih posisi pergelangan tangan kedua terhadap tangan pertama dibagi skala rata-rata $s_{\text{avg}} = (s_1 + s_2)/2$; sedangkan pada gestur satu tangan diterapkan *zero-padding* penuh ($\mathbf{v}^{(2)} = \mathbf{0}_{63}$ dan $\mathbf{r} = (0, 0)^\top$):

$$\mathbf{r} = \begin{bmatrix} dx \\ dy \end{bmatrix} = \frac{1}{s_{\text{avg}}} \begin{bmatrix} x_0^{(2)} - x_0^{(1)} \\ y_0^{(2)} - y_0^{(1)} \end{bmatrix}, \qquad \mathbf{x} = \bigl[\,\mathbf{v}^{(1)},\; \mathbf{v}^{(2)},\; dx,\; dy\,\bigr]^\top \in \mathbb{R}^{128}$$

Struktur lengkap indeks fitur `f0` hingga `f127` disajikan pada Tabel 2.2.

**Tabel 2.2.** Struktur Vektor Fitur 128-Dimensi (`features.py` & `landmarks.csv`)

| Rentang Indeks | Dimensi | Komponen Representasi | Perilaku pada Kelas 1 Tangan | Perilaku pada Kelas 2 Tangan |
|:---:|:---:|:---|:---|:---|
| `f0` – `f62` | 63 | 21 landmark $(x, y, z)$ Tangan 1 (kiri), ternormalisasi Wrist-0 & $s_1$ | Aktif penuh (`f0..f2 = 0` di Wrist-0) | Aktif penuh (`f0..f2 = 0` di Wrist-0) |
| `f63` – `f125` | 63 | 21 landmark $(x, y, z)$ Tangan 2 (kanan), ternormalisasi Wrist-0 & $s_2$ | *Zero-padding* (`0,0`) | Aktif penuh (`f63..f65 = 0` di Wrist-0) |
| `f126` – `f127` | 2 | Selisih posisi pergelangan $(dx, dy) = (\mathbf{w}_2 - \mathbf{w}_1)/s_{\text{avg}}$ | *Zero-padding* (`0,0`) | Aktif, menangkap relasi spasial antartangan |
| **Total** | **128** | **Vektor fitur utuh $\mathbf{x} \in \mathbb{R}^{128}$** | **63 aktif + 65 nol** | **128 fitur aktif penuh** |

---

## BAB III — ANALISIS DATASET, METODOLOGI KLASIFIKASI (KNN & SVM), DAN VALIDASI SILANG LOSO

### 3.1 Sumber Dataset, Distribusi, dan Pemeriksaan Kualitas Data

**Sumber Dataset:** Dataset pada proyek ini merupakan **data primer yang dikumpulkan secara mandiri oleh kelompok** menggunakan webcam laptop (`capture_dataset.py`) sebagai pengembangan lanjutan dari proyek mata kuliah Pengenalan Pola. Pada tahap pengumpulan awal diperoleh **1.368 foto dari 12 partisipan**; setelah melewati ekstraksi landmark dan saringan ketat kecocokan jumlah tangan MediaPipe (`extract_landmarks.py`), sebanyak **423 sampel bersih** lolos verifikasi. Karena kelas dua tangan masih terlalu sedikit akibat okulasi antartangan, kelompok melakukan akuisisi tambahan khusus untuk tujuh kelas dua tangan (`A, B, D, F, G, H, K`) sehingga terkumpul **554 sampel bersih** dalam `landmarks.csv` (terverifikasi identik secara *bit-for-bit* antara `bisindo_web/landmarks.csv`, `bisindo_app/landmarks.csv`, dan `output/landmarks.csv`).

Sebaran jumlah sampel per kelas masih memperlihatkan ketimpangan dengan rasio **4,36×** antara kelas terbanyak (`L`: 96 sampel) dan paling sedikit (`G`: 22 sampel). Kelompok satu tangan menyumbang **327 sampel (59,03%)** dan dua tangan **227 sampel (40,97%)**, seperti tercantum pada Tabel 3.1 dan Gambar 3.1.

**Tabel 3.1.** Distribusi Jumlah Sampel Per Kelas pada `landmarks.csv` ($N = 554$)

| Kelas | Kategori Tangan | Jumlah Sampel | Proporsi (%) | Kelas | Kategori Tangan | Jumlah Sampel | Proporsi (%) |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **A** | 2 Tangan | 45 | 8,12 | **G** | 2 Tangan | 22 | 3,97 |
| **B** | 2 Tangan | 30 | 5,42 | **H** | 2 Tangan | 36 | 6,50 |
| **C** | 1 Tangan | 95 | 17,15 | **I** | 1 Tangan | 77 | 13,90 |
| **D** | 2 Tangan | 36 | 6,50 | **K** | 2 Tangan | 31 | 5,60 |
| **E** | 1 Tangan | 59 | 10,65 | **L** | 1 Tangan | 96 | 17,33 |
| **F** | 2 Tangan | 27 | 4,87 | **Total** | **4 (1T) / 7 (2T)** | **554** | **100,00** |

![Distribusi Jumlah Sampel Dataset landmarks.csv](figures/fig2_distribusi_dataset.png)

**Gambar 3.1.** Distribusi jumlah sampel valid pada 11 kelas statis BISINDO dalam `landmarks.csv` ($N = 554$), membedakan kelas satu tangan (hijau toska) dan dua tangan (biru dongker) terhadap garis rata-rata 50,4 sampel/kelas.

Sebelum pemodelan, dilakukan audit menyeluruh terhadap integritas dan kualitas data yang hasilnya dirangkum pada Tabel 3.2.

**Tabel 3.2.** Hasil Pemeriksaan Kualitas Data pada `landmarks.csv`

| Aspek Pemeriksaan Kualitas | Hasil Audit Aktual | Keterangan & Tindak Lanjut |
|:---|:---|:---|
| Jumlah Baris & Kolom | 554 baris × 129 kolom | 1 kolom target (`label`) + 128 fitur numerik (`f0`–`f127`). |
| Nilai Hilang (*Missing / NaN*) & Tak Hingga (`Inf`) | **0 nilai hilang, 0 `Inf`** | Seluruh entri numerik valid tanpa perlu imputasi. |
| Baris Duplikat Eksak | **0 baris duplikat** | Seluruh 554 sampel merupakan vektor pose unik. |
| Rentang Nilai Numerik Fitur | `[-1,7461 ; 1,9089]` | Koordinat per tangan berada di `[-1, 1]`; selisih $(dx, dy)$ dapat melebihi `1,0`. |
| Kolom Varians Nol (*Zero-Variance*) | 6 kolom (`f0, f1, f2, f63, f64, f65`) | Konsisten secara matematis: titik Wrist-0 selalu `(0, 0, 0)` pasca-translasi; aman pada `StandardScaler`. |
| Integritas *Zero-Padding* 1T & Keaktifan 2T | `max |f63..f127| = 0,000000` (327/327); 2T aktif 227/227 | Tidak ada kebocoran aturan jumlah tangan pada dataset latih. |
| Keseimbangan Kelas | Rasio 4,36× (`L = 96` vs `G = 22`) | Evaluasi wajib menyertakan **Macro F1-Score** di samping Accuracy. |
| Keberadaan Kolom Subjek (`subject_id`) | **Belum tersedia** | Evaluasi aktual memakai Stratified 5-Fold OOF; jalur LOSO siap aktif otomatis. |

### 3.2 Pra-pemrosesan Bebas Kebocoran Data (*Leak-Free Preprocessing*)

Karena rentang varians antarfitur 128-dimensi berbeda—pangkal jari memiliki sebaran sempit sementara ujung jari dan selisih pergelangan $(dx, dy)$ memiliki sebaran lebar—kedua model dibungkus dalam `Pipeline([("scaler", StandardScaler()), ("clf", estimator)])` pada `ai_engine.py`. Standardisasi *z-score* $z_{i,j} = (x_{i,j} - \mu_j)/\sigma_j$ dihitung **secara ketat hanya pada data latih $\mathcal{D}_{\text{train}}^{(m)}$ di setiap fold**, kemudian diterapkan ke data uji $\mathcal{D}_{\text{test}}^{(m)}$ agar tidak terjadi *data leakage*.

### 3.3 Metode Klasifikasi 1: K-Nearest Neighbors (KNN)

*K-Nearest Neighbors* (Cover & Hart, 1967) merupakan klasifier *instance-based* non-parametrik yang menentukan kelas sampel uji $\mathbf{q}$ berdasarkan $k$ sampel latih terdekat. Pada `ai_engine.py`, konfigurasi KNN memakai `KNeighborsClassifier(n_neighbors=1, metric="manhattan", weights="uniform")`. Jarak **Manhattan ($L_1$)** dipilih karena pada ruang berdimensi tinggi ($d = 128$) norma $L_1$ mempertahankan kontras jarak lebih stabil terhadap deviasi sendi tunggal dibandingkan Euclidean ($L_2$) (Aggarwal et al., 2001):

$$d_{L1}(\mathbf{p}, \mathbf{q}) = \sum_{j=1}^{128} |p_j - q_j|, \qquad d_{L2}(\mathbf{p}, \mathbf{q}) = \sqrt{\sum_{j=1}^{128} (p_j - q_j)^2}$$

Untuk menghasilkan skor keyakinan halus dari 1-NN, `ai_engine.py` menerapkan konversi *soft-probability* (`_knn_soft_proba`) dengan jarak terdekat per kelas $d_c$ dan suhu $\tau = 28{,}0$:

$$P_{\text{KNN}}(c \mid \mathbf{q}) = \frac{\exp\!\bigl(-(d_c - d_{\min}) / \tau\bigr)}{\sum_{c' \in \mathcal{C}} \exp\!\bigl(-(d_{c'} - d_{\min}) / \tau\bigr)}$$

### 3.4 Metode Klasifikasi 2: Support Vector Machine (SVM)

*Support Vector Machine* (Cortes & Vapnik, 1995) mencari hyperplane pemisah $\mathbf{w}^\top \mathbf{x} + b = 0$ yang memaksimalkan margin antarkelas melalui optimisasi *soft-margin* dengan parameter regularisasi $C > 0$ dan variabel *slack* $\xi_i \ge 0$:

$$\min_{\mathbf{w}, b, \boldsymbol{\xi}} \; \frac{1}{2} \|\mathbf{w}\|_2^2 + C \sum_{i=1}^{n} \xi_i \qquad \text{terhadap} \qquad y_i(\mathbf{w}^\top \mathbf{x}_i + b) \ge 1 - \xi_i, \quad \xi_i \ge 0$$

Pada ruang 128-dimensi dengan ratusan sampel, **kernel Linear** ($C = 1{,}0$, `probability=True`, `random_state=42`) dipilih dibanding RBF karena berisiko rendah mengalami *overfitting*, jauh lebih cepat saat inferensi, serta menghasilkan bobot $|\mathbf{w}|$ yang dapat diinterpretasikan langsung per wilayah jari. Strategi multikelas 11 huruf menggunakan **One-vs-One (OvO)** sebanyak $\binom{11}{2} = 55$ klasifier biner (Hsu & Lin, 2002) dengan kalibrasi probabilitas **Platt scaling** (Platt, 1999). Ringkasan alasan pemilihan dan kontras kedua metode disajikan pada Tabel 3.3.

**Tabel 3.3.** Alasan Pemilihan dan Perbandingan Karakteristik KNN vs SVM pada Fitur 128-D

| Aspek Perbandingan | K-Nearest Neighbors (KNN) | Support Vector Machine (SVM) |
|:---|:---|:---|
| Paradigma Belajar | *Instance-based / lazy learning* (batas lokal) | *Eager learning* (hyperplane *maximum-margin* global) |
| Konfigurasi Produksi | `K=1`, metrik Manhattan ($L_1$), `weights="uniform"` | Kernel Linear, `C=1.0`, OvO 55 biner, Platt scaling |
| Alasan Pemilihan | Cepat dilatih, tidak mengasumsikan linearitas, menjaga klaster ketat lokal & pemisahan 1T/2T | Tahan ruang dimensi tinggi 128-D, unggul pada kelas minoritas berdekatan, inferensi sangat cepat & bobot $|\mathbf{w}|$ terinterpretasi |
| Potensi Kelemahan | Sensitif pada *identity leakage* & kelas minoritas yang tumpang tindih; inferensi $O(n \cdot d)$ | Waktu pelatihan lebih lama karena optimisasi 55 hyperplane + kalibrasi Platt |

### 3.5 Skema Evaluasi Leave-One-Subject-Out (LOSO) Cross-Validation

Pembagian data acak biasa pada dataset isyarat tangan rentan menimbulkan ***identity leakage*** (Saeb et al., 2017) ketika foto dari penutur yang sama muncul di data latih sekaligus data uji. Efek tersebut memberi bias optimistis terutama pada 1-NN yang mudah menghafal morfologi jari subjek yang sama. Validasi silang ***Leave-One-Subject-Out* (LOSO)** mengisolasi seluruh sampel satu subjek $s_m$ sebagai data uji dan melatih model pada $M - 1$ subjek lainnya.

Fungsi `detect_subject_groups()` di `features.py` otomatis mendeteksi kolom subjek nyata (`subject_id`, `signer`, `person`, `respondent`, `user_id`, atau prefix berkas) tanpa memalsukan grup. Jika tersedia minimal dua subjek nyata, `ai_engine.py` menjalankan `LeaveOneGroupOut()`; jika belum tersedia seperti kondisi `landmarks.csv` saat ini, sistem melaporkannya secara eksplisit dan menjalankan *Stratified 5-Fold Out-of-Fold* CV sebagai *baseline* terkontrol (Algoritma 3.1).

```text
Algoritma 3.1: Validasi Silang LOSO (dengan Fallback Stratified 5-Fold) Bebas Kebocoran Data
Input  : Matriks fitur X (N x 128), label y (N), kolom subjek G (opsional)
Output : Prediksi OOF (y_hat_KNN, y_hat_SVM), metrik per-fold & agregat, Confusion Matrix 11x11

1. Deteksi grup subjek nyata via detect_subject_groups(df)
2. Jika G valid (>= 2 subjek unik):
       splits <- LeaveOneGroupOut().split(X, y, groups=G)      // Protokol LOSO penuh
   Selain itu:
       splits <- StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(X, y)
3. Untuk setiap lipatan m = 1 .. M dengan indeks (I_train, I_test) dalam splits:
   a. Pisahkan X_tr, y_tr <- X[I_train], y[I_train] dan X_te, y_te <- X[I_test], y[I_test]
   b. Fit StandardScaler HANYA pada X_tr -> transformasi X_tr_sc dan X_te_sc
   c. Latih KNN (K=1, Manhattan) pada (X_tr_sc, y_tr) -> prediksi y_hat_KNN[I_test]
   d. Latih SVM (Linear, C=1.0) pada (X_tr_sc, y_tr) -> prediksi y_hat_SVM[I_test]
   e. Catat akurasi, Macro F1, waktu latih, dan latensi inferensi lipatan m
4. Agregasikan seluruh prediksi OOF terhadap y aktual: Accuracy, Macro P/R/F1, Weighted F1, CM 11x11
5. Latih model produksi final pada 100% dataset (X, y) SETELAH evaluasi selesai
```

Metrik evaluasi formal pada prediksi *Out-of-Fold* penuh ($N = 554$) dihitung melalui:

$$\text{Accuracy} = \frac{\sum_{c=1}^{11} TP_c}{N}, \qquad \text{Precision}_c = \frac{TP_c}{TP_c + FP_c}, \qquad \text{Recall}_c = \frac{TP_c}{TP_c + FN_c}$$

$$\text{F1}_c = \frac{2 \cdot \text{Precision}_c \cdot \text{Recall}_c}{\text{Precision}_c + \text{Recall}_c}, \qquad \text{Macro F1} = \frac{1}{11} \sum_{c=1}^{11} \text{F1}_c, \qquad \text{Weighted F1} = \sum_{c=1}^{11} \frac{N_c}{N} \text{F1}_c$$

---

## BAB IV — PERANCANGAN ARSITEKTUR SISTEM DAN IMPLEMENTASI PROTOTIPE APLIKASI

### 4.1 Perancangan Arsitektur Sistem End-to-End

Untuk memenuhi kebutuhan implementasi sistem AI yang dapat dijalankan dan diuji secara nyata, arsitektur aplikasi dirancang mengikuti enam lapisan alur terpisah: **Data → Preprocessing → Model AI → API/Inference Service → Aplikasi → Pengguna**, sebagaimana ditunjukkan pada Gambar 4.1.

![Arsitektur Sistem Aplikasi AI BISINDO](figures/fig7_arsitektur_sistem_aplikasi.png)

**Gambar 4.1.** Diagram alur arsitektur sistem end-to-end mulai dari akuisisi data, pra-pemrosesan landmark 128-D, model AI (KNN, SVM, dan OOD Guard), layanan REST API FastAPI, antarmuka prototipe web & Streamlit, hingga pengguna akhir.

Keunggulan utama rancangan ini adalah pemisahan komputasi visi komputer dan inferensi klasifikasi:
- **Sisi Klien (Browser / MediaPipe WebAssembly):** Menangkap frame webcam atau berkas foto lokal, mendeteksi 21 landmark tangan 3D, dan mengekstrak vektor 128-dimensi langsung di perangkat pengguna. Tidak ada gambar atau video kamera yang diunggah ke server sehingga privasi pengguna terjaga dan ukuran *payload* jaringan sangat kecil ($< 1$ KB per permintaan).
- **Sisi Server (FastAPI + Scikit-Learn):** Memuat model KNN dan SVM terlatih pada saat startup (`lifespan`), menjalankan inferensi paralel dalam hitungan sub-milidetik, memeriksa anomali *Out-of-Distribution* (OOD) via *Isolation Forest* serta ambang jarak Manhattan ($P_{95}/P_{98}$), menghitung skor koreksi jari XAI terhadap centroid kelas target, dan memproyeksikan vektor pose ke ruang PCA 2D.

### 4.2 Layanan Inferensi REST API (`bisindo_web/server.py`)

Layanan backend diimplementasikan menggunakan FastAPI pada `bisindo_web/server.py` dengan dokumentasi OpenAPI otomatis (`/docs`) dan enam endpoint fungsional yang dirangkum pada Tabel 4.1.

**Tabel 4.1.** Spesifikasi Endpoint REST API Layanan Inferensi (`bisindo_web/server.py`)

| Metode & Endpoint | Input Utama | Output & Fungsi Utama |
|:---|:---|:---|
| `GET /api/health` | — | Status layanan (`online`), waktu booting, jumlah sampel (554), daftar model (`SVM, KNN`), dan status protokol CV (`LOSO / 5-Fold`). |
| `GET /api/bootstrap` | — | Muatan awal dasbor: metrik evaluasi CV lengkap, *Confusion Matrix*, pasangan rawan tertukar, proyeksi PCA 2D, bobot XAI global, katalog 11 panduan huruf, dan kamus kata Indonesia. |
| `POST /api/predict` | `features[128]`, `active_model`, `detected_hands`, `target_label` | Prediksi huruf, probabilitas Top-3 & margin ambiguitas, konsensus 2 model (SVM vs KNN), diagnostik OOD, skor XAI 5 kelompok jari, koordinat PCA 2D, dan latensi (`ms`). |
| `POST /api/predict-batch` | Array 1–100 item (`filename`, `features[128]`, `expected_label`) | Klasifikasi massal banyak sampel foto sekaligus beserta ringkasan akurasi batch, validitas tangan, konsensus, dan anomali OOD. |
| `GET /api/test-sample` | `label` (opsional), `active_model` | Mengambil sampel nyata dari 554 data `landmarks.csv` beserta hasil inferensi langsung untuk demo/simulasi tanpa kamera. |
| `GET /api/guides` | — | Katalog 11 abjad A–L lengkap dengan jumlah tangan, panduan posisi jari, vektor medoid, dan *ghost landmarks* centroid. |

### 4.3 Implementasi Prototipe Aplikasi (Input → Proses → Output → Evaluasi)

Repositori menyediakan dua prototipe aplikasi AI yang keduanya dapat dijalankan dan diuji langsung:

1. **Prototipe Web Produksi (*Isyarat · BISINDO Vision AI*, `bisindo_web/` — FastAPI + Svelte 5, dideploy di Railway):**
   - **Input:** Mendukung empat jalur masukan—kamera webcam real-time (kamera depan/belakang), unggah berkas foto tunggal (`.jpg/.png/.webp`), unggah uji massal hingga 100 foto sekaligus, serta simulasi sampel nyata dari dataset tanpa kamera.
   - **Proses:** MediaPipe mengekstrak vektor 128-D di browser lalu mengirimkannya ke `/api/predict` untuk diklasifikasikan oleh model aktif (**SVM Linear** atau **KNN**) disertai jendela perataan temporal (*temporal majority voting*), verifikasi jumlah tangan, deteksi OOD, dan evaluasi penyimpangan 5 kelompok jari XAI.
   - **Output:** Menampilkan huruf hasil prediksi, tingkat keyakinan, bar probabilitas Top-3, status konsensus 2 model (SVM vs KNN), koreksi anatomi jari XAI, serta pengeja kata otomatis (*hold-to-commit*) dengan saran kata Indonesia dan pembacaan suara (*Text-to-Speech*).
   - **Evaluasi & Visualisasi:** Menyediakan halaman khusus dasbor **Evaluasi & Arsitektur** (tabel benchmark KNN vs SVM, *Confusion Matrix* interaktif, rincian per fold/subjek, analisis 6 risiko & mitigasi) serta eksplorasi klaster **Ruang PCA 2D** dan modul **Belajar & Kuis**. Aplikasi dapat diakses daring pada deployment Railway (`kecerdasan-buatan-production-70572a6e.up.railway.app`).

2. **Prototipe Lokal Ringan Streamlit (`bisindo_app/app.py` & `engine.py`):**
   - Dibangun menggunakan Python + Streamlit + Scikit-Learn sesuai opsi teknologi ringan pada ketentuan prototipe UAS. Mendukung unggah gambar atau tangkapan kamera lokal, pemilihan model dari `engine.py`, tampilan prediksi beserta skor jarak/probabilitas per huruf, dan verifikasi aturan 1 tangan vs 2 tangan.

Bukti operasional antarmuka prototipe yang menangkap alur lengkap **Input → Proses → Output → Evaluasi** secara nyata pada server FastAPI lokal ditunjukkan pada Gambar 4.2 hingga Gambar 4.4, sedangkan dokumentasi tangkapan layar pendukung lainnya disajikan secara lengkap pada **Lampiran A**.

![Antarmuka Penerjemah Isyarat](screenshots/ss_02_penerjemah_hasil.png)

**Gambar 4.2.** Antarmuka Penerjemah Isyarat menampilkan hasil inferensi real-time (prediksi huruf, skor keyakinan, probabilitas Top-3, konsensus SVM dan KNN, status OOD Valid, serta koreksi anatomi jari XAI).

![Fitur Uji Massal Pengajar](screenshots/ss_04_uji_massal.png)

**Gambar 4.3.** Fitur Uji Massal Pengajar menampilkan hasil evaluasi 12 sampel secara serentak beserta ringkasan akurasi batch, konsensus model, validasi jumlah tangan, dan status OOD.

![Visualisasi Ruang PCA 2D](screenshots/ss_05_ruang_pca.png)

**Gambar 4.4.** Visualisasi Ruang PCA 2D menampilkan sebaran 11 klaster huruf, batas anomali OOD, proyeksi sampel uji aktif beserta tiga tetangga terdekat, dan kontribusi anatomis global.

### 4.4 Daftar Artefak Kode Sumber dan Reproduksibilitas

Seluruh berkas kode sumber, notebook, dataset, dan skrip reproduksi eksperimen yang menyusun proyek ini terangkum pada Tabel 4.2.

**Tabel 4.2.** Pemetaan Artefak Kode Sumber, Dataset, dan Reproduksibilitas Proyek

| Berkas / Direktori | Bahasa / Format | Peran dalam Pipeline Proyek UAS |
|:---|:---:|:---|
| `Notebook_UAS_KB_BISINDO.ipynb` | Jupyter / Colab | Notebook eksplorasi data, pra-pemrosesan, pemodelan, dan evaluasi eksperimen. |
| `bisindo_web/landmarks.csv` | CSV (554 × 129) | Dataset primer 11 huruf statis BISINDO hasil ekstraksi 128 fitur landmark. |
| `capture_dataset.py` & `extract_landmarks.py` | Python | Akuisisi foto webcam primer dan ekstraksi + penyaringan MediaPipe ke CSV. |
| `bisindo_web/features.py` | Python | Modul ekstraksi fitur 128-D, pemetaan jari anatomis, dan `detect_subject_groups()`. |
| `bisindo_web/ai_engine.py` | Python | Mesin pelatihan KNN & SVM, evaluasi leak-free 5-Fold/LOSO, OOD Guard, PCA, & XAI. |
| `bisindo_web/server.py` | Python (FastAPI) | Layanan REST API 6 endpoint + penyajian bundel statis aplikasi web. |
| `bisindo_web/frontend/` & `Dockerfile` | Svelte 5 / Docker | Antarmuka web interaktif *Isyarat · BISINDO Vision AI* & kontainer deployment Railway. |
| `bisindo_app/app.py` & `engine.py` | Python (Streamlit) | Prototipe aplikasi lokal berbasis Streamlit (unggah foto & kamera). |
| `scripts/generate_knn_svm_loso_report_assets.py` | Python | Skrip reproduksi seluruh metrik laporan, ablasi KNN/SVM, dan 7 gambar 300 DPI. |

---

## BAB V — HASIL EKSPERIMEN, ANALISIS KOMPARATIF, DAN EVALUASI RISIKO

Seluruh hasil eksperimen pada bab ini direproduksi secara otomatis melalui `scripts/generate_knn_svm_loso_report_assets.py` terhadap `bisindo_web/landmarks.csv` ($N = 554$, 128 fitur). Karena `landmarks.csv` belum memuat kolom `subject_id`, protokol aktif adalah **Stratified 5-Fold Out-of-Fold CV bebas kebocoran data** pada lipatan identik (`443–444` latih / `110–111` uji per fold).

### 5.1 Perbandingan Kinerja Utama KNN vs SVM

Ringkasan perbandingan metrik agregat OOF, stabilitas antar-fold, dan efisiensi waktu antara KNN (`K = 1`, Manhattan, `weights = uniform`) dan SVM (`kernel = linear`, `C = 1.0`, `probability = True`) disajikan pada Tabel 5.1.

**Tabel 5.1.** Perbandingan Kinerja Utama Out-of-Fold: KNN vs SVM ($N = 554$, Stratified 5-Fold Leak-Free)

| Metrik Evaluasi | KNN ($K = 1$, Manhattan) | SVM (Linear, $C = 1{,}0$) | Selisih (SVM − KNN) |
|:---|:---:|:---:|:---:|
| **OOF Accuracy (%)** | 95,67% (530/554) | **96,39% (534/554)** | +0,72% (+4 benar) |
| **Total Kesalahan OOF** | 24 sampel | **20 sampel** | −4 kesalahan |
| **Macro Precision (%)** | 94,22% | **95,02%** | +0,80% |
| **Macro Recall (%)** | 94,27% | **95,22%** | +0,95% |
| **Macro F1-Score (%)** | 94,20% | **95,09%** | +0,89% |
| **Weighted F1-Score (%)** | 95,67% | **96,39%** | +0,72% |
| **Akurasi Per Fold (Mean ± Std)** | 95,67% ± **0,87%** | **96,39%** ± 1,14% | +0,72% (Std +0,27%) |
| **Rentang Akurasi Fold (Min – Max)** | 94,59% – 97,27% | 94,59% – **97,30%** | — |
| **Macro F1 Per Fold (Mean ± Std)** | 94,08% ± **1,56%** | **95,06%** ± 1,77% | +0,98% |
| **Waktu Latih Rata-rata (ms/fold)** | **7,72 ms** | 73,59 ms | +65,87 ms (9,5×) |
| **Latensi Inferensi (ms/sampel)** | 0,1948 ms | **0,0301 ms** | −0,1647 ms (6,5× lebih cepat) |

SVM Linear unggul di seluruh metrik klasifikasi utama dengan selisih lebih besar pada **Macro F1 (+0,89 poin: 95,09% vs 94,20%)** dibandingkan akurasi global (+0,72 poin), membuktikan ketangguhan SVM pada kelas minoritas dua tangan. Dari sisi komputasi, KNN unggul saat pelatihan (**7,72 ms/fold**, ~9,5× lebih cepat), sedangkan SVM Linear **6,5× lebih cepat saat inferensi** (**0,0301 ms/sampel** vs **0,1948 ms/sampel**).

Analisis kesepakatan prediksi OOF menunjukkan kedua model memprediksi label identik pada **534 dari 554 sampel (96,39%)**, terdiri atas **525 sampel** keduanya benar, **9 sampel** hanya SVM benar, **5 sampel** hanya KNN benar, dan **15 sampel** keduanya keliru. Rincian kinerja tiap fold tercantum pada Tabel 5.2 dan Gambar 5.1.

**Tabel 5.2.** Rincian Kinerja Akurasi dan Macro F1 Per Fold (Partisi Identik)

| Fold | $n_{\text{latih}}$ | $n_{\text{uji}}$ | KNN Benar | KNN Akurasi (%) | KNN Macro F1 (%) | SVM Benar | SVM Akurasi (%) | SVM Macro F1 (%) |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Fold 1 | 443 | 111 | 106 | 95,50 | 92,02 | **108** | **97,30** | **95,82** |
| Fold 2 | 443 | 111 | 106 | 95,50 | **93,24** | 106 | 95,50 | 93,16 |
| Fold 3 | 443 | 111 | 106 | 95,50 | 94,44 | **108** | **97,30** | **96,56** |
| Fold 4 | 443 | 111 | 105 | 94,59 | **93,98** | 105 | 94,59 | 92,74 |
| Fold 5 | 444 | 110 | 107 | 97,27 | 96,73 | 107 | 97,27 | **97,04** |
| **Mean ± Std** | — | — | — | **95,67 ± 0,87** | **94,08 ± 1,56** | — | **96,39 ± 1,14** | **95,06 ± 1,77** |

![Perbandingan Akurasi dan Macro F1 Per Fold KNN vs SVM](figures/fig4_loso_per_fold_comparison.png)

**Gambar 5.1.** Perbandingan Akurasi (Panel A) dan Macro F1-Score (Panel B) pada setiap lipatan Stratified 5-Fold OOF antara KNN ($K = 1$, Manhattan) dan SVM (Linear, $C = 1{,}0$).

### 5.2 Eksperimen Sensitivitas Hyperparameter KNN dan SVM

Hasil eksperimen ablasi sistematis pada $k \in \{1, 3, 5, 7\} \times \{\text{Manhattan}, \text{Euclidean}\}$ untuk KNN dan $C \in \{0{,}1, 1{,}0, 10{,}0\} \times \{\text{Linear}, \text{RBF}\}$ untuk SVM disajikan pada Tabel 5.3, Tabel 5.4, dan Gambar 5.2.

**Tabel 5.3.** Hasil Eksperimen Ablasi Hyperparameter KNN ($k \times$ Metrik Jarak, 5-Fold OOF)

| Metrik Jarak | $k$ | OOF Accuracy (%) | Macro F1 (%) | Weighted F1 (%) | Std Akurasi Fold (%) | Total Salah | Latensi Inferensi (ms/sampel) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Manhattan ($L_1$)** | **1** | **95,67** | **94,20** | **95,67** | **0,87** | **24** | 0,1225 |
| Manhattan ($L_1$) | 3 | 94,95 | 93,60 | 94,93 | 1,22 | 28 | 0,1201 |
| Manhattan ($L_1$) | 5 | 93,68 | 91,45 | 93,66 | 2,05 | 35 | 0,1249 |
| Manhattan ($L_1$) | 7 | 91,70 | 88,98 | 91,66 | 3,08 | 46 | 0,1179 |
| Euclidean ($L_2$) | 1 | 95,13 | 93,33 | 95,11 | 1,21 | 27 | 0,1410 |
| Euclidean ($L_2$) | 3 | 94,40 | 92,97 | 94,35 | 1,04 | 31 | 0,1472 |
| Euclidean ($L_2$) | 5 | 93,14 | 90,67 | 93,10 | 2,17 | 38 | 0,1559 |
| Euclidean ($L_2$) | 7 | 90,79 | 87,73 | 90,79 | 1,74 | 51 | 0,1506 |

*Catatan: Latensi inferensi pada tabel ablasi ini diukur pada sesi benchmark terpisah dari Tabel 5.1 sehingga terdapat variasi kecil waktu dinding (wall-clock) akibat fluktuasi beban CPU dan kondisi pemanasan cache.*

Pada KNN, jarak **Manhattan ($L_1$)** konsisten mengungguli **Euclidean ($L_2$)** di seluruh nilai $k$ (+0,54 hingga +0,91 poin akurasi). Sementara itu, kenaikan $k$ dari 1 ke 7 menurunkan akurasi $L_1$ sebesar 3,97 poin dan Macro F1 sebesar 5,22 poin karena sebaran sampel kelas minoritas dua tangan masih jarang (~17–24 sampel latih/fold untuk `G, F, B`), sehingga tetangga ke-3 hingga ke-7 mulai melintasi batas kelas tetangga.

**Tabel 5.4.** Hasil Eksperimen Ablasi Hyperparameter SVM ($C \times$ Kernel, 5-Fold OOF)

| Kernel | $C$ | OOF Accuracy (%) | Macro F1 (%) | Weighted F1 (%) | Std Akurasi Fold (%) | Total Salah | Waktu Latih (ms/fold) | Latensi Inferensi (ms/sampel) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Linear** | **0,1** | **96,75** | **95,75** | **96,75** | 1,46 | **18** | **72,43** | **0,0329** |
| **Linear** | **1,0** | **96,39** | **95,09** | **96,39** | **1,14** | **20** | 100,99 | 0,0408 |
| Linear | 10,0 | 96,39 | 95,09 | 96,39 | 1,14 | 20 | 81,61 | 0,0349 |
| RBF | 0,1 | 75,81 | 65,35 | 73,77 | 3,04 | 134 | 270,40 | 0,1733 |
| RBF | 1,0 | 94,95 | 93,46 | 94,94 | 0,43 | 28 | 154,71 | 0,1114 |
| RBF | 10,0 | 96,39 | 95,19 | 96,41 | 0,98 | 20 | 135,45 | 0,0829 |

*Catatan: Waktu latih dan latensi inferensi pada tabel ablasi ini diukur pada sesi benchmark terpisah dari Tabel 5.1 sehingga terdapat variasi kecil waktu dinding (wall-clock) akibat fluktuasi beban CPU.*

![Ablasi Hyperparameter KNN dan SVM](figures/fig3_ablation_knn_svm.png)

**Gambar 5.2.** Sensitivitas hyperparameter Out-of-Fold untuk KNN pada $k \in \{1, 3, 5, 7\}$ dengan metrik $L_1$/$L_2$ (Panel A) dan SVM pada $C \in \{0{,}1, 1{,}0, 10{,}0\}$ dengan kernel Linear/RBF (Panel B).

Pada SVM, kernel **Linear** memperlihatkan keterpisahan ruang fitur 128-D yang kuat sejak $C = 0{,}1$ (**96,75%** akurasi, **95,75%** Macro F1, 18 salah) dan stabil pada $C = 1{,}0$ maupun $C = 10{,}0$ (**96,39%**, deviasi terendah `±1,14%`). Sebaliknya, kernel **RBF** anjlok ke **75,81%** (Macro F1 `65,35%`, 134 salah) pada $C = 0{,}1$ akibat *underfitting*, dan pada $C = 10{,}0$ membutuhkan latensi inferensi lebih dari 2× lebih lambat (`0,0829 ms/sampel`) sekadar untuk menyamai akurasi Linear.

### 5.3 Analisis Confusion Matrix $11 \times 11$, Performa Per Kelas, dan Bobot Anatomis

Gambar 5.3, Tabel 5.5, dan Gambar 5.4 merinci kesalahan per huruf antara KNN dan SVM Linear.

![Confusion Matrix Out-of-Fold 11x11 KNN vs SVM](figures/fig5_confusion_matrix_knn_vs_svm.png)

**Gambar 5.3.** Perbandingan *Confusion Matrix* Out-of-Fold $11 \times 11$ antara KNN ($K = 1$, Manhattan; 24 kesalahan) dan SVM (Linear, $C = 1{,}0$; 20 kesalahan).

**Tabel 5.5.** Perbandingan Precision, Recall, dan F1-Score Per Kelas ($N = 554$, 5-Fold OOF)

| Huruf | Tangan | Support | KNN Prec (%) | KNN Rec (%) | KNN F1 (%) | SVM Prec (%) | SVM Rec (%) | SVM F1 (%) | $\Delta\text{F1}$ (SVM−KNN) |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **A** | 2T | 45 | 97,83 | 100,00 | **98,90** | 95,65 | 97,78 | 96,70 | −2,20 |
| **B** | 2T | 30 | 79,31 | 76,67 | 77,97 | **87,10** | **90,00** | **88,52** | **+10,55** |
| **C** | 1T | 95 | 95,92 | 98,95 | 97,41 | **97,92** | 98,95 | **98,43** | +1,02 |
| **D** | 2T | 36 | 100,00 | 94,44 | **97,14** | 91,89 | 94,44 | 93,15 | −3,99 |
| **E** | 1T | 59 | 98,31 | 98,31 | 98,31 | **100,00** | 98,31 | **99,15** | +0,84 |
| **F** | 2T | 27 | 88,89 | 88,89 | 88,89 | **92,31** | 88,89 | **90,57** | +1,68 |
| **G** | 2T | 22 | 91,67 | 100,00 | 95,65 | 91,67 | 100,00 | 95,65 | 0,00 |
| **H** | 2T | 36 | 86,84 | 91,67 | 89,19 | **94,12** | 88,89 | **91,43** | +2,24 |
| **I** | 1T | 77 | 98,70 | 98,70 | 98,70 | **100,00** | 98,70 | **99,35** | +0,65 |
| **K** | 2T | 31 | 100,00 | 93,55 | **96,67** | 96,67 | 93,55 | 95,08 | −1,59 |
| **L** | 1T | 96 | 98,92 | 95,83 | 97,35 | 97,92 | **97,92** | **97,92** | +0,57 |
| **Macro Avg** | — | **554** | **94,22** | **94,27** | **94,20** | **95,02** | **95,22** | **95,09** | **+0,89** |

![Perbandingan F1-Score Per Kelas KNN vs SVM](figures/fig6_per_class_f1_comparison.png)

**Gambar 5.4.** Perbandingan F1-Score Out-of-Fold per kelas (A–L) antara KNN dan SVM Linear terhadap batas stabilitas optimal 90%.

Temuan utama dari analisis per kelas:
1. **Perbaikan Tajam SVM pada `B`, `H`, dan `F`:** Pada KNN, tiga kelas dua tangan berada di bawah 90% (`B = 77,97%`, `F = 88,89%`, `H = 89,19%`) akibat tingginya kesalahan **`B ↔ H` (6 kasus)** dan **`B ↔ F` (4 kasus)**. SVM Linear memangkas `B ↔ H` menjadi 3 kasus dan `B ↔ F` menjadi 2 kasus, mendongkrak F1 huruf **`B` sebesar +10,55 poin (88,52%)** serta mengangkat `F` (90,57%) dan `H` (91,43%) melampaui 90%.
2. **Keunggulan Klaster Lokal KNN pada `D`, `A`, dan `K`:** KNN lebih unggul pada `D` (+3,99 poin), `A` (+2,20 poin), dan `K` (+1,59 poin) karena batas lokal 1-NN lebih rapat menjaga isolasi ketiga kelas tersebut.
3. **Pemisahan Domain 1T vs 2T:** Seluruh kelas satu tangan (`C, E, I, L`) meraih F1 97,35%–99,35% (kekeliruan utama `C ↔ L`: 3 kasus di KNN, 2 kasus di SVM). KNN mencatat **0 kesalahan lintas 1T↔2T**, sedangkan SVM mencatat hanya **1 kasus** (`L` terbaca `K`).
4. **Kontribusi Wilayah Anatomis (Bobot $|\mathbf{w}|$ SVM Linear — Tabel 5.6):** Telunjuk (21,42%), Kelingking (20,46%), dan Ibu Jari (19,88%) merupakan tiga wilayah paling diskriminatif, sedangkan fitur relasi pergelangan $(dx, dy)$ menyumbang **2,26%** meski hanya 2 dari 128 dimensi (**1,45× bobot rata-rata per fitur**).

**Tabel 5.6.** Kontribusi Wilayah Anatomis Fitur 128-D Berdasarkan Bobot Hyperplane $|\mathbf{w}|$ SVM Linear

| Wilayah Anatomis | Indeks Landmark | Jumlah Fitur | Kontribusi Bobot (%) | Bobot Rata-rata Relatif / Fitur |
|:---|:---:|:---:|:---:|:---:|
| **Telunjuk** | `[5, 6, 7, 8]` (2 tangan) | 24 | **21,42%** | 1,14× |
| **Kelingking** | `[17, 18, 19, 20]` (2 tangan) | 24 | **20,46%** | 1,09× |
| **Ibu Jari** | `[1, 2, 3, 4]` (2 tangan) | 24 | **19,88%** | 1,06× |
| **Jari Manis** | `[13, 14, 15, 16]` (2 tangan) | 24 | **18,63%** | 0,99× |
| **Jari Tengah** | `[9, 10, 11, 12]` (2 tangan) | 24 | **17,34%** | 0,92× |
| **Relasi 2 Tangan $(dx, dy)$** | `f126, f127` | 2 | **2,26%** | **1,45×** |

### 5.4 Analisis Trade-off, Keterbatasan, dan Kesiapan LOSO

**SVM Linear ($C = 1{,}0$)** menjadi model primer terbaik karena unggul di akurasi (96,39%), Macro F1 (95,09%), kelas sulit `B/F/H`, dan kecepatan inferensi (`0,0301 ms/sampel`), sementara **KNN ($K = 1$, Manhattan)** ideal sebagai pembanding konsensus 2/2 model karena waktu latihnya instan (`7,72 ms/fold`) dan nol kesalahan lintas 1T↔2T.

Keterbatasan utama sistem meliputi: (1) belum adanya kolom `subject_id` pada `landmarks.csv` sehingga angka Stratified 5-Fold OOF merupakan *upper-bound baseline* menjelang aktivasi LOSO penuh; (2) ketimpangan sampel 4,36× pada kelas dua tangan minoritas (`G, F, B`); dan (3) cakupan masih terbatas pada 11 huruf statis (belum mencakup abjad dinamis `J` dan `Z`).

### 5.5 Identifikasi Risiko dan Strategi Mitigasi

Sesuai tahapan evaluasi dan manajemen risiko proyek UAS (minimal tiga risiko), Tabel 5.7 mengidentifikasi **enam risiko teknis dan operasional (`R-01` s.d. `R-06`)** yang juga telah diintegrasikan dalam layanan analitik `ai_engine.py` beserta mitigasinya.

**Tabel 5.7.** Identifikasi Risiko Sistem AI BISINDO dan Strategi Mitigasi (`ai_engine.py`)

| ID | Risiko Teridentifikasi | Keparahan | Dampak Teknis pada Sistem | Strategi Mitigasi yang Diimplementasikan |
|:---:|:---|:---:|:---|:---|
| **R-01** | Pose di Luar Distribusi (*Out-of-Distribution* / Gerakan Acak) | **Tinggi** | Klasifier tertutup (*closed-set*) tetap memaksa menebak salah satu huruf A–L meski pengguna memperagakan pose acak. | Penyaring OOD ganda menggunakan *Isolation Forest* (`n_estimators=200`) + ambang jarak Manhattan $P_{95}/P_{98}$ untuk menandai anomali dan menahan *auto-commit*. |
| **R-02** | Ketidakseimbangan Sampel Antarkelas (4,36×) | **Sedang** | Kelas dua tangan minoritas (`G=22`, `F=27`, `B=30`) lebih rentan tertukar dibandingkan kelas satu tangan mayoritas. | Pemantauan kinerja berbasis **Macro F1-Score** OOF, peta pasangan rawan tertukar, dan prioritas penambahan data dua tangan. |
| **R-03** | Tangan Terpotong atau Terhalang (*Self-Occlusion*) | **Tinggi** | Huruf dua tangan yang hanya terbaca 1 tangan menghasilkan vektor nol pada `f63..f125` sehingga salah masuk ke kelas 1 tangan. | Validasi otomatis kecocokan jumlah tangan (`expected_hands` vs `detected_hands`) serta pra-cek *framing* kamera (tepi layar & jarak terlalu jauh). |
| **R-04** | Keterbatasan Abjad Dinamis (`J` dan `Z`) | **Sedang** | Arsitektur berbasis 1 frame statis tidak menangkap lintasan temporal huruf dinamis `J` dan `Z`. | Pembatasan cakupan eksplisit pada 11 abjad statis A–L tanpa J pada fase ini; rancangan lanjutan memakai jendela temporal 1D-CNN/Bi-GRU. |
| **R-05** | Bias Generalisasi Lintas Subjek (*Identity Leakage*) | **Sedang** | Perbedaan ukuran jari dan sudut kamera responden baru dapat menggeser distribusi 128-D dibanding data latih. | Implementasi mekanisme **LOSO Cross-Validation** siap-pakai (`detect_subject_groups()` + `LeaveOneGroupOut()`) + perekam dataset berlabel `subject_id`. |
| **R-06** | Privasi Kamera dan Variasi Pencahayaan Ruangan | **Sedang** | Pengiriman video mentah berisiko terhadap privasi pengguna; cahaya redup menurunkan kepercayaan deteksi MediaPipe. | Ekstraksi landmark 128-D berjalan 100% lokal di browser (zero video upload) + peringatan dini bila skor kepercayaan MediaPipe $< 0{,}65$. |

---

## BAB VI — KESIMPULAN DAN SARAN

### 6.1 Kesimpulan

1. **Ekstraksi Fitur 128-Dimensi (`features.py`)** dari 21 landmark 3D MediaPipe Hands dengan pengurutan kiri–kanan, translasi Wrist-0, normalisasi skala XY, *zero-padding* 65 fitur untuk kelas satu tangan, serta vektor relasi pergelangan $(dx, dy)$ lolos audit kualitas data secara penuh (`0` nilai hilang, `0` duplikat, zero-padding absolut `0,000000` pada 327/327 sampel 1T, aktif penuh pada 227/227 sampel 2T). Kontribusi bobot $|\mathbf{w}|$ SVM Linear menegaskan dominasi Telunjuk (21,42%), Kelingking (20,46%), Ibu Jari (19,88%), serta nilai informatif vektor $(dx, dy)$ sebesar 1,45× bobot rata-rata per fitur.
2. **SVM Linear ($C = 1{,}0$) mengungguli KNN ($K = 1$, Manhattan)** pada evaluasi Out-of-Fold Stratified 5-Fold bebas kebocoran data dengan akurasi **96,39%** (534/554) vs **95,67%** (530/554), Macro F1 **95,09%** vs **94,20%**, dan inferensi **6,5× lebih cepat** (**0,0301 ms/sampel** vs **0,1948 ms/sampel**). SVM meningkatkan F1 huruf **B sebesar +10,55 poin** (77,97% → 88,52%) dengan memangkas kekeliruan `B ↔ H` dari 6 menjadi 3 kasus, sedangkan KNN unggul pada kecepatan latih (7,72 ms/fold), nol kesalahan lintas 1T↔2T, serta F1 lokal pada `D`, `A`, dan `K`.
3. **Ablasi Hyperparameter** memvalidasi keunggulan metrik Manhattan ($L_1$) atas Euclidean ($L_2$) di semua nilai $k$ untuk KNN, serta ketahanan dan kecepatan kernel Linear dibanding RBF pada ruang 128-D (termasuk temuan `Linear C = 0,1` meraih 96,75% / Macro F1 95,75%).
4. **Integrasi Sistem, Prototipe, dan Manajemen Risiko:** Arsitektur end-to-end (`Data → Preprocessing → Model AI → FastAPI → Aplikasi Web & Streamlit → Pengguna`) telah berjalan secara nyata beserta 6 endpoint API, penyaring OOD, umpan balik XAI jari, serta mitigasi 6 risiko (`R-01` s.d. `R-06`), sementara jalur **LOSO Cross-Validation** siap aktif otomatis begitu `subject_id` ditambahkan ke `landmarks.csv`.

### 6.2 Saran Pengembangan

1. Menambahkan minimal 8–10 responden baru berlabel `subject_id` pada `landmarks.csv` agar protokol **LOSO Cross-Validation** aktif penuh sekaligus mengevaluasi kandidat regularisasi `SVM Linear C ∈ {0,1; 0,5; 1,0}` pada uji lintas subjek sejati.
2. Menyeimbangkan sampel kelas dua tangan minoritas (`G=22`, `F=27`, `B=30`, `K=31`) hingga minimal 60 sampel per kelas dengan variasi pencahayaan dan sudut kamera untuk menekan kekeliruan `B ↔ H`, `B ↔ F`, dan `F ↔ G`.
3. Memperluas cakupan menuju 26 abjad BISINDO penuh termasuk gestur dinamis `J` dan `Z` dengan pemodelan sekuensial ringan (1D-CNN atau Bi-GRU) di atas rangkaian vektor 128-dimensi.

---

## DAFTAR PUSTAKA

### Referensi Akademis
1. Aggarwal, C. C., Hinneburg, A., & Keim, D. A. (2001). On the surprising behavior of distance metrics in high dimensional space. *International Conference on Database Theory (ICDT 2001)*, Lecture Notes in Computer Science, 1973, 420–434. Springer.
2. Cortes, C., & Vapnik, V. (1995). Support-vector networks. *Machine Learning*, 20(3), 273–297.
3. Cover, T., & Hart, P. (1967). Nearest neighbor pattern classification. *IEEE Transactions on Information Theory*, 13(1), 21–27.
4. Hsu, C.-W., & Lin, C.-J. (2002). A comparison of methods for multiclass support vector machines. *IEEE Transactions on Neural Networks*, 13(2), 415–425.
5. Lugaresi, C., Tang, J., Nash, H., McClanahan, C., Uboweja, E., Hays, M., Zhang, F., Chang, C.-L., Yong, M. G., Lee, J., Chang, W.-T., Hua, W., Georg, M., & Grundmann, M. (2019). MediaPipe: A framework for building perception pipelines. *arXiv preprint arXiv:1906.08172*.
6. Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.
7. Platt, J. C. (1999). Probabilistic outputs for support vector machines and comparisons to regularized likelihood methods. Dalam A. J. Smola, P. Bartlett, B. Schölkopf, & D. Schuurmans (Ed.), *Advances in Large Margin Classifiers* (hlm. 61–74). MIT Press.
8. Saeb, S., Lonini, L., Jayaraman, A., Mohr, D. C., & Kording, K. P. (2017). The need to approximate the use-case in clinical machine learning. *GigaScience*, 6(5), gix019.
9. Wiliam, R., Lufian, C., Meiliana, & Zakiyyah, A. Y. (2024). Recognitions of Bahasa Isyarat Indonesia (BISINDO) alphabets using SVM and MediaPipe. *Proceedings of the 6th International Conference on Cybernetics and Intelligent System (ICORIS)*, IEEE.
10. Zhang, F., Bazarevsky, V., Vakunov, A., Tkachenka, A., Sung, G., Chang, C.-L., & Grundmann, M. (2020). MediaPipe Hands: On-device real-time hand tracking. *CVPR Workshop on Computer Vision for Augmented and Virtual Reality (CV4ARVR)*.

### Sumber Dataset dan Kode Sumber Proyek
- **Dataset Primer:** `landmarks.csv` (554 sampel × 128 fitur + label), dikumpulkan secara primer oleh Tim Penyusun (1.368 foto awal dari 12 partisipan + tambahan kelas dua tangan via `capture_dataset.py` dan disaring melalui `extract_landmarks.py`).
- **Repositori Kode Sumber:** `https://github.com/asyabdqais/Kecerdasan-Buatan` (`bisindo_web/`, `bisindo_app/`, `Notebook_UAS_KB_BISINDO.ipynb`, `scripts/`).
- **Deployment Prototipe Web:** `https://kecerdasan-buatan-production-70572a6e.up.railway.app` (FastAPI + Svelte 5).

**Pernyataan Transparansi Penggunaan AI Generatif:** Perangkat AI generatif digunakan semata-mata sebagai alat bantu penataan struktur kode dan perapian tata bahasa laporan. Seluruh pengumpulan dataset primer, pelaksanaan eksperimen pemodelan KNN dan SVM, verifikasi kode sumber, serta analisis hasil dilakukan dan dikuasai sepenuhnya oleh anggota kelompok.

---

## LAMPIRAN A — DOKUMENTASI TANGKAPAN LAYAR PROTOTIPE APLIKASI

Lampiran ini menyajikan tangkapan layar resolusi tinggi (`1440×900` @ 2× DPI) dari modul-modul pendukung pada aplikasi **Isyarat · BISINDO Vision AI** yang diambil langsung dari server FastAPI aktif sebagai pelengkap dokumentasi fungsional pada Subbab 4.3.

![Halaman Beranda Isyarat](screenshots/ss_01_beranda.png)

**Gambar A.1.** Halaman Beranda aplikasi *Isyarat · BISINDO Vision AI* menampilkan ringkasan kinerja SVM Linear dan KNN, stabilitas kelas F1, serta navigasi fitur utama.

![Halaman Belajar dan Kuis BISINDO](screenshots/ss_03_belajar_kuis.png)

**Gambar A.2.** Halaman Belajar & Kuis menampilkan panduan geometri target huruf A–L, hasil pengujian pose dengan skor XAI lima jari, serta kamus 11 abjad statis.

![Halaman Evaluasi dan Arsitektur](screenshots/ss_06_evaluasi.png)

**Gambar A.3.** Halaman Evaluasi & Arsitektur menampilkan kartu metrik Out-of-Fold (SVM Linear 96,39% vs KNN 95,67%), rincian per fold, serta distribusi 554 sampel dataset.

![Halaman Dokumentasi REST API](screenshots/ss_07_api_docs.png)

**Gambar A.4.** Halaman Dokumentasi REST API menampilkan daftar enam endpoint aktif layanan FastAPI beserta konsol pengujian langsung (*Try-It Console*).
