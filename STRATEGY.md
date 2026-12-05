# Strategy Note — Draw the Cutest Puppy

Bounty: `u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8` — Draw the Cutest Puppy ($2).
Judge: AI judge, pairwise, highest win rate wins. Weights in order:
(1) cuteness at first glance, (2) craft — composition, colour, detail,
(3) originality, (4) fit to theme. Gate: PNG/JPEG, max 1 MiB, 1024x1024.

## Bedah juri (apa yang menang di lomba gambar pairwise sejenis)

- Pandangan pertama memutuskan hampir segalanya: juri membandingkan dua
  gambar dan memilih yang langsung "aww". Yang menang adalah subjek yang
  memenuhi frame, kontras jelas dengan latar, dan ekspresi terbaca dalam
  <1 detik — bukan gambar yang perlu dipelajari dulu.
- Ciri visual yang konsisten memicu "aww": mata besar bulat berkilau
  (highlight putih besar = mata hidup), kepala besar relatif terhadap badan
  (proporsi anak), telinga floppy, hidung kecil mengkilap, pipi merona,
  mulut kecil/lidah menjulur (ekspresi gembira, bukan netral).
- Craft: komposisi tengah yang bersih, satu subjek, palet hangat lembut
  yang kohesif, latar sederhana yang tidak bersaing dengan subjek.
- Originalitas: detail kecil yang khas (pita, ekor bergoyang, bunga)
  lebih berharga daripada gaya yang aneh — gaya aneh berisiko dibaca
  sebagai "bukan puppy" atau "tidak imut".
- Perangkap yang dihindari: latar ramai, subjek kecil di tengah frame
  kosong, mata tanpa highlight (terlihat mati/kosong), teks di gambar
  (juri menilai gambar, penjelasan tidak dihitung), warna gelap suram.

## Desain yang dipilih

Gaya kartun hangat, prosedural penuh (rasterizer Python stdlib-only,
tanpa foto atau aset luar). Satu anak anjing golden duduk menghadap
kamera, memenuhi ~70% tinggi frame, di atas bukit hijau dengan langit
peach, matahari, awan, dan bunga-bunga kecil.

- Kepala besar (rx 295 px dari 1024), mata bulat besar r=60 px dengan
  highlight putih ganda + bulu mata, hidung hitam mengkilap, moncong krem,
  pipi merona lembut, lidah pink menjulur dari rongga mulut gelap, pita
  merah muda di telinga kiri, ekor cokelat melengkung satu bentuk bezier
  tertutup dengan ujung krem, telinga floppy panjang menjuntai di bawah
  garis rahang dengan inner-ear terang ber-outline jelas, dan satu twist
  khas: cakar depan memegang tulang kecil.
- Latar: gradien peach → krem, matahari dengan halo lembut, 3 awan,
  bukit hijau, bunga dan rumput kecil di foreground — semuanya redup
  dibanding subjek.

## Varian yang dibandingkan (render + inspeksi visual)

- Varian 1 (dipilih): golden + langit peach + lidah + pita. Paling hangat,
  ekspresi paling gembira, kontras fur vs latar paling baik di antara
  ketiga varian (kontras tepi atas kepala vs langit lalu diperkuat lagi
  pada revisi 6 Des: langit didinginkan + rim tipis di tepi kepala).
- Varian 2: krem + bercak mata cokelat + bunga di telinga, langit biru.
  Ditolak: bercak mata membuat wajah terbaca seperti panda, bunga telinga
  melayang tidak menempel, tanpa lidah ekspresi terasa datar.
- Varian 3: cokelat + langit lavender + kupu-kupu. Ditolak: kupu-kupu
  melayang di udara (tidak menempel di hidung), kontras fur gelap vs
  latar lavender lebih lemah dari varian 1.
- Perbaikan setelah varian 1: pita dipindah menempel di telinga (sebelumnya
  menabrak awan).

## Revisi besar (6 Des 2026, audit kode menolak versi PIL)

Audit kode menemukan versi pertama TIDAK AKAN JALAN di grader: program
memakai Pillow, sedangkan grader menjalankan `python3 -P -s /bot/main.py`
di image stok `python:3.13-slim` tanpa Pillow, tanpa pip/apt install,
tanpa network (terverifikasi langsung dari `harness/grader/images.json`
dan `images.ts` di kit). Program ditulis ulang stdlib-only: rasterizer
Python murni (canvas bytearray 2048, fill elips/poligon scanline,
gradient radial, downscale box-average, encoder PNG via zlib+struct).
Semua import kini hanya `math, os, struct, sys, zlib`.

Perbaikan visual yang sama-sama diterapkan (audit visual + aturan):
ekor digambar ulang sebagai SATU bentuk bezier tertutup dengan ujung
krem menumpang ujungnya (bukan garis tebal + bola terpisah); lidah
dipendekkan ~15% dengan rongga mulut gelap di belakangnya, shading satu
sisi + highlight; dua benjolan jambul DIHAPUS — kepala lingkaran bersih
(satu helai jambul sempat dicoba, terbaca seperti tunas, lalu dihapus);
pipi dikecilkan ~35%, dinaikkan tepat di bawah mata, saturasi diturunkan,
tanpa halo gelap; telinga dipanjangkan hingga jelas di bawah garis
rahang + inner-ear terang ber-outline; badan dibesarkan ~18% dan
ditumpuk lebih dalam di bawah kepala (jepitan pinggang hilang); cakar
dengan 3 tonjolan jari + bantalan pink (toe-beans) dan garis pemisah
yang tersambung; halo matahari dikecilkan ~50% dan dibuat kuning hangat;
langit didinginkan/digelapkan sedikit + rim tipis lebih gelap di tepi
kepala agar terpisah dari langit; twist khas: tulang kecil di antara
cakar depan. Bug yang ikut ketangkap saat revisi: `thick_line` lama
hanya men-stamp lingkaran di titik sampel sehingga garis 2 titik
(batang tulang, bulu mata, garis jari) tidak tergambar — kini
diinterpolasi sepanjang segmen.

## Verifikasi (angka terukur, 6 Des 2026, setelah revisi)

- Program: `main.py` (Python 3 stdlib-only: math, os, struct, sys, zlib;
  tanpa network, tanpa randomness). Output default `/output/entry.png`;
  argumen: `python3 main.py [varian] [path]`; varian tak dikenal
  (angka di luar 1–3 maupun non-angka) jatuh ke varian 1 tanpa traceback;
  gagal tulis file → pesan jelas + exit 1 (diuji ke /proc dan ke path
  direktori).
- Stdlib-only terbukti: `grep import` hanya 5 modul stdlib; dijalankan
  di venv bersih TANPA PIL (`python3 -m venv --without-pip`,
  `PYTHONHASHSEED=0 python -P -s main.py`) — jalan dan hasilnya
  byte-identik dengan run di host. Docker tidak tersedia di VM, jadi uji
  image `python:3.13-slim` asli tidak dapat dilakukan; venv stdlib-only
  + flag `-P -s` adalah simulasi terdekat yang tersedia.
- Determinisme: 2 run menghasilkan file byte-identik,
  sha256 `8fe515f5474af3770231342122d6e3782bec51256e84eb34b30f6403b48322f5`.
- Ukuran: 30.497 byte (batas 1.048.576) — 2,9% dari batas.
- Dimensi: 1024x1024 px, format PNG, mode RGB (signature + IHDR dicek).
- Runtime: 1,43 dtk dan 1,42 dtk (batas sandbox 60 dtk).
- Varian 2 dan 3 juga dirender tanpa error (30.892 dan 31.404 byte).
- Kit check re-run setelah revisi (`makefun check --kit <kit> --repo entry
  --worktree --json`): `competition_open`, `snapshot`, `license_osi`,
  `entrypoint`, `strategy_note` semua PASS. Satu-satunya fail adalah
  `transcripts_present` (belum ada bundle transcript — dibuat parent saat
  bundle/submit, sengaja tidak dilakukan di tahap build ini). Check repo/
  submit lainnya berstatus `submission` (menunggu repo publik dibuat
  setelah bounty dibuka).
- Inspeksi visual (render baru vs lama, diperiksa penuh + crop ekor,
  cakar/tulang, jambul): semua 10 perbaikan di atas terlihat. Ekor
  kini satu bentuk yang jelas keluar dari siluet badan dengan ujung krem
  menyatu; lidah keluar dari rongga gelap; kepala lingkaran bersih;
  pipi lembut tanpa halo kotor; telinga langsung terbaca sebagai telinga
  puppy; tulang terbaca jelas di antara cakar; matahari kuning hangat
  tanpa noda abu-abu; badan tanpa jepitan pinggang. Kelemahan tersisa
  (jujur): ujung krem ekor masih agak berbentuk "topi" setengah
  lingkaran bila dilihat dari dekat (crop 3x); lidah masih sedikit
  bergaris karena alur tengah + highlight; pita masih bersinggungan
  tipis dengan awan di belakangnya. Ketiganya minor pada ukuran penuh
  dan tidak mengganggu pembacaan subjek.
