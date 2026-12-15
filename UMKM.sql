CREATE TABLE IF NOT EXISTS pengguna (
    id_pengguna SERIAL PRIMARY KEY,
    nama_pengguna VARCHAR(100) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    no_hp VARCHAR(20),
    role VARCHAR(20) NOT NULL,
    status_aktif VARCHAR(20) NOT NULL
);

SELECT * FROM pengguna;

DROP TABLE IF EXISTS pengguna;

CREATE TABLE IF NOT EXISTS pengguna (
    id_pengguna SERIAL PRIMARY KEY,
    nama_pengguna VARCHAR(100) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    no_hp VARCHAR(20),
    role VARCHAR(20) NOT NULL DEFAULT 'pengguna',
    status_aktif BOOLEAN NOT NULL DEFAULT TRUE,

    CONSTRAINT chk_role
        CHECK (role IN ('admin', 'pengguna'))
);
CREATE TABLE IF NOT EXISTS umkm (
    id_umkm SERIAL PRIMARY KEY,
    id_pengguna INTEGER NOT NULL,
    nama_umkm VARCHAR(100) NOT NULL,
    nama_pemilik VARCHAR(100) NOT NULL,
    jenis_usaha VARCHAR(100),
    alamat TEXT,
    no_hp VARCHAR(20),
    email VARCHAR(150),

    CONSTRAINT fk_umkm_pengguna
        FOREIGN KEY (id_pengguna)
        REFERENCES pengguna(id_pengguna)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS kategori (
    id_kategori SERIAL PRIMARY KEY,
    id_umkm INTEGER NOT NULL,
    nama_kategori VARCHAR(100) NOT NULL,
    jenis_kategori VARCHAR(20) NOT NULL,
    keterangan TEXT,

    CONSTRAINT fk_kategori_umkm
        FOREIGN KEY (id_umkm)
        REFERENCES umkm(id_umkm)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT chk_jenis_kategori
        CHECK (jenis_kategori IN ('pemasukan', 'pengeluaran'))
);

CREATE TABLE IF NOT EXISTS transaksi (
    id_transaksi SERIAL PRIMARY KEY,
    id_umkm INTEGER NOT NULL,
    tanggal TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    jenis_transaksi VARCHAR(20) NOT NULL,
    total NUMERIC(15,2) NOT NULL,
    metode_pembayaran VARCHAR(50),
    bukti_transaksi VARCHAR(255),
    keterangan TEXT,

    CONSTRAINT fk_transaksi_umkm
        FOREIGN KEY (id_umkm)
        REFERENCES umkm(id_umkm)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT chk_jenis_transaksi
        CHECK (jenis_transaksi IN ('pemasukan', 'pengeluaran')),

    CONSTRAINT chk_total_transaksi
        CHECK (total >= 0)
);

CREATE TABLE IF NOT EXISTS pemasukan (
    id_pemasukan SERIAL PRIMARY KEY,
    id_transaksi INTEGER NOT NULL UNIQUE,
    id_kategori INTEGER NOT NULL,
    penjualan NUMERIC(15,2) DEFAULT 0,
    omzet NUMERIC(15,2) NOT NULL,
    laba_kotor NUMERIC(15,2) DEFAULT 0,
    laba_bersih NUMERIC(15,2) DEFAULT 0,

    CONSTRAINT fk_pemasukan_transaksi
        FOREIGN KEY (id_transaksi)
        REFERENCES transaksi(id_transaksi)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_pemasukan_kategori
        FOREIGN KEY (id_kategori)
        REFERENCES kategori(id_kategori)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT chk_pemasukan_nominal
        CHECK (
            penjualan >= 0 AND
            omzet >= 0 AND
            laba_kotor >= 0 AND
            laba_bersih >= 0
        )
);

CREATE TABLE IF NOT EXISTS pengeluaran (
    id_pengeluaran SERIAL PRIMARY KEY,
    id_transaksi INTEGER NOT NULL UNIQUE,
    id_kategori INTEGER NOT NULL,
    nama_pengeluaran VARCHAR(150) NOT NULL,
    harga_modal NUMERIC(15,2) NOT NULL,
    total_pengeluaran NUMERIC(15,2) NOT NULL,
    status_pembayaran VARCHAR(30) NOT NULL,

    CONSTRAINT fk_pengeluaran_transaksi
        FOREIGN KEY (id_transaksi)
        REFERENCES transaksi(id_transaksi)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_pengeluaran_kategori
        FOREIGN KEY (id_kategori)
        REFERENCES kategori(id_kategori)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT chk_pengeluaran_nominal
        CHECK (
            harga_modal >= 0 AND
            total_pengeluaran >= 0
        )
);