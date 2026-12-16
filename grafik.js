// ============================================================
// BAGIAN 1: SUMBER DATA (diambil dari Flask, lihat route /api/grafik)
// ============================================================
// Format satu transaksi dari server:
// { "tanggal": "2026-12-14", "jenis": "Pemasukan", "kategori": "Makanan", "jumlah": 50000 }

const ALAMAT_API = '/api/grafik';
const SALDO_AWAL = 0;   // saldo kas sebelum transaksi pertama

async function ambilData() {
    const respon = await fetch(ALAMAT_API);
    if (!respon.ok) throw new Error('Server error ' + respon.status);
    const data = await respon.json();
  // di database: 'Pemasukan' / 'Pengeluaran' -> di grafik: 'masuk' / 'keluar'
    return data.map((t) => ({ ...t, jenis: t.jenis === 'Pemasukan' ? 'masuk' : 'keluar' }));
}

// ============================================================
// BAGIAN 2: OLAH DATA
// ============================================================
const NAMA_BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const rupiah = (angka) => 'Rp ' + angka.toLocaleString('id-ID');

// '2026-12-14' -> '2026-12'
const kunciBulan = (tanggal) => tanggal.slice(0, 7);

// Daftar N bulan terakhir, termasuk bulan ini
function daftarBulan(jumlahBulan) {
  const hariIni = new Date();
  const hasil = [];
  for (let mundur = jumlahBulan - 1; mundur >= 0; mundur--) {
    const d = new Date(hariIni.getFullYear(), hariIni.getMonth() - mundur, 1);
    hasil.push({
      kunci: d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0'),
      label: NAMA_BULAN[d.getMonth()] + ' ' + String(d.getFullYear()).slice(2),
    });
  }
  return hasil;
}

function olahData(transaksi, jumlahBulan) {
  const bulan = daftarBulan(jumlahBulan);
  const awal = bulan[0].kunci;
  const akhir = bulan[bulan.length - 1].kunci;

  // Filter 1 bulan -> per minggu, selain itu -> per bulan
  const titik = jumlahBulan === 1
    ? [1, 2, 3, 4].map((m) => ({ kunci: m, label: 'Minggu ' + m, masuk: 0, keluar: 0 }))
    : bulan.map((b) => ({ ...b, masuk: 0, keluar: 0 }));

  const dipilih = transaksi.filter((t) => kunciBulan(t.tanggal) >= awal && kunciBulan(t.tanggal) <= akhir);

  const kategoriKeluar = {};
  const kategoriMasuk = {};

  dipilih.forEach((t) => {
    // tanggal 29-31 digabung ke Minggu 4
    const kunci = jumlahBulan === 1
      ? Math.min(4, Math.ceil(Number(t.tanggal.slice(8, 10)) / 7))
      : kunciBulan(t.tanggal);
    const jumlah = Number(t.jumlah);
    titik.find((x) => x.kunci === kunci)[t.jenis] += jumlah;

    const wadah = t.jenis === 'masuk' ? kategoriMasuk : kategoriKeluar;
    wadah[t.kategori] = (wadah[t.kategori] || 0) + jumlah;
  });

  // Saldo = saldo awal + semua transaksi sebelum periode + berjalan per titik
  let saldo = transaksi
    .filter((t) => kunciBulan(t.tanggal) < awal)
    .reduce((s, t) => s + (t.jenis === 'masuk' ? 1 : -1) * Number(t.jumlah), SALDO_AWAL);
  titik.forEach((x) => {
    saldo += x.masuk - x.keluar;
    x.saldo = saldo;
  });

  const periode = bulan[0].label + ' - ' + bulan[bulan.length - 1].label;
  return { titik, kategoriMasuk, kategoriKeluar, periode, jumlahData: dipilih.length };
}

// ============================================================
// BAGIAN 3: GAMBAR GRAFIK
// ============================================================
const WARNA = ['#2563eb', '#f59e0b', '#16a34a', '#dc2626', '#6b7280', '#7c3aed', '#0891b2', '#db2777'];
const grafik = {};
let semuaTransaksi = [];

function buatGrafik(id, type, labels, datasets, opsiTambahan = {}) {
  if (grafik[id]) grafik[id].destroy();
  grafik[id] = new Chart(document.getElementById(id), {
    type,
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { tooltip: { callbacks: { label: (c) => (c.dataset.label || c.label) + ': ' + rupiah(c.raw) } } },
      ...opsiTambahan,
    },
  });
}

const sumbuJuta = { ticks: { callback: (v) => (v / 1000000).toLocaleString('id-ID') + ' jt' } };

function tampilkan(jumlahBulan) {
  const { titik, kategoriMasuk, kategoriKeluar, periode, jumlahData } = olahData(semuaTransaksi, jumlahBulan);
  const labels = titik.map((t) => t.label);

  document.getElementById('gf-periode').textContent =
    'Periode: ' + periode + (jumlahData ? '' : ' (belum ada transaksi)');

  buatGrafik('g1', 'bar', labels, [
    { label: 'Pemasukan',   data: titik.map((t) => t.masuk),  backgroundColor: '#16a34a' },
    { label: 'Pengeluaran', data: titik.map((t) => t.keluar), backgroundColor: '#dc2626' },
  ], { scales: { y: sumbuJuta } });

  buatGrafik('g2', 'line', labels, [
    { label: 'Laba Bersih', data: titik.map((t) => t.masuk - t.keluar), borderColor: '#2563eb', backgroundColor: '#2563eb' },
  ], { scales: { y: { ...sumbuJuta, beginAtZero: true } } });

  buatGrafik('g3', 'line', labels, [
    { label: 'Saldo Kas', data: titik.map((t) => t.saldo), borderColor: '#7c3aed', backgroundColor: '#7c3aed33', fill: true },
  ], { scales: { y: { ...sumbuJuta, beginAtZero: true } } });

  buatGrafik('g4', 'doughnut', Object.keys(kategoriKeluar), [
    { data: Object.values(kategoriKeluar), backgroundColor: WARNA },
  ]);

  buatGrafik('g5', 'bar', Object.keys(kategoriMasuk), [
    { label: 'Pemasukan', data: Object.values(kategoriMasuk), backgroundColor: '#0891b2' },
  ], { indexAxis: 'y', scales: { x: sumbuJuta } });
}

// ============================================================
// BAGIAN 4: TOMBOL FILTER & MULAI
// ============================================================
const semuaTombol = document.querySelectorAll('.gf-filter button');

semuaTombol.forEach((tombol) => {
  tombol.addEventListener('click', () => {
    semuaTombol.forEach((t) => t.classList.remove('aktif'));
    tombol.classList.add('aktif');
    tampilkan(Number(tombol.dataset.bulan));
  });
});

async function mulai() {
  try {
    semuaTransaksi = await ambilData();
    const aktif = document.querySelector('.gf-filter button.aktif');
    tampilkan(Number(aktif.dataset.bulan));
  } catch (error) {
    document.getElementById('gf-periode').textContent = 'Gagal ambil data: ' + error.message;
  }
}

mulai();