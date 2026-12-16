import os
from io import BytesIO
from xml.sax.saxutils import escape
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", "ganti-secret-key-ini")

DB_CONFIG = {
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
    "dbname": os.getenv("PGDATABASE", "umkm_keuangan"),
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.getenv("PGPASSWORD", "Fauzan1110"),
}

def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def init_db():
    conn = get_db()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS admin (
                        id SERIAL PRIMARY KEY,
                        username VARCHAR(50) UNIQUE NOT NULL,
                        password VARCHAR(255) NOT NULL,
                        nama VARCHAR(100) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS pengguna (
                        id SERIAL PRIMARY KEY,
                        nama VARCHAR(100) NOT NULL,
                        username VARCHAR(50) UNIQUE NOT NULL,
                        email VARCHAR(100) UNIQUE NOT NULL,
                        password VARCHAR(255) NOT NULL,
                        nama_usaha VARCHAR(100) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS kategori (
                        id SERIAL PRIMARY KEY,
                        nama VARCHAR(80) NOT NULL,
                        jenis VARCHAR(15) NOT NULL CHECK (jenis IN ('Pemasukan', 'Pengeluaran')),
                        UNIQUE (nama, jenis)
                    )
                """)
                cur.execute("""
                    INSERT INTO kategori (nama, jenis) VALUES
                    ('Penjualan', 'Pemasukan'), ('Modal', 'Pemasukan'),
                    ('Pendapatan Lain', 'Pemasukan'), ('Bahan Baku', 'Pengeluaran'),
                    ('Operasional', 'Pengeluaran'), ('Gaji', 'Pengeluaran'),
                    ('Transportasi', 'Pengeluaran')
                    ON CONFLICT (nama, jenis) DO NOTHING
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS transaksi (
                        id SERIAL PRIMARY KEY,
                        pengguna_id INTEGER REFERENCES pengguna(id) ON DELETE CASCADE,
                        tanggal DATE NOT NULL,
                        jenis VARCHAR(15) NOT NULL
                            CHECK (jenis IN ('Pemasukan', 'Pengeluaran')),
                        kategori VARCHAR(80) NOT NULL,
                        keterangan TEXT,
                        jumlah NUMERIC(14,2) NOT NULL CHECK (jumlah > 0),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                # Untuk tabel transaksi versi lama yang belum punya kolom pengguna_id.
                cur.execute("""
                    ALTER TABLE transaksi
                    ADD COLUMN IF NOT EXISTS pengguna_id INTEGER
                    REFERENCES pengguna(id) ON DELETE CASCADE
                """)
                cur.execute("CREATE INDEX IF NOT EXISTS idx_transaksi_pengguna ON transaksi(pengguna_id)")
                admin_user = os.getenv("ADMIN_USERNAME", "admin")
                admin_pass = os.getenv("ADMIN_PASSWORD", "admin1234")
                if admin_pass:
                    cur.execute("""
                        INSERT INTO admin (username, password, nama)
                        VALUES (%s, %s, 'Administrator')
                        ON CONFLICT (username) DO NOTHING
                    """, (admin_user, generate_password_hash(admin_pass)))
    finally:
        conn.close()

def rupiah(value):
    try:
        return "Rp " + f"{float(value):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "Rp 0"

app.jinja_env.filters["rupiah"] = rupiah

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Silakan login terlebih dahulu.", "error")
                return redirect(url_for("login"))
            if session.get("role") != role:
                flash("Kamu tidak memiliki akses ke halaman tersebut.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator

def current_user_id():
    return session.get("user_id") if session.get("role") == "pengguna" else None

def tanggal_valid(teks):
    try:
        date.fromisoformat(teks or "")
        return True
    except ValueError:
        return False

def get_categories():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nama, jenis FROM kategori ORDER BY jenis, nama")
            return cur.fetchall()
    finally:
        conn.close()

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        account = None
        role = None
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id, username, password, nama FROM admin WHERE username=%s", (username,))
                account = cur.fetchone()
                if account and check_password_hash(account["password"], password):
                    role = "admin"
                else:
                    cur.execute("""
                        SELECT id, username, password, nama, nama_usaha
                        FROM pengguna WHERE username=%s OR email=%s
                    """, (username, username))
                    account = cur.fetchone()
                    if account and check_password_hash(account["password"], password):
                        role = "pengguna"
                    else:
                        account = None
        finally:
            conn.close()
        if account:
            session.clear()
            session["user_id"] = account["id"]
            session["username"] = account["username"]
            session["nama"] = account["nama"]
            session["role"] = role
            if role == "pengguna":
                session["nama_usaha"] = account["nama_usaha"]
            flash("Login berhasil. Selamat datang!", "success")
            return redirect(url_for("dashboard"))
        flash("Username/email atau password salah.", "error")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        nama_usaha = request.form.get("nama_usaha", "").strip()
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi", "")
        if not all([nama, username, email, nama_usaha, password]):
            flash("Semua kolom wajib diisi.", "error")
        elif len(password) < 8:
            flash("Password minimal 8 karakter.", "error")
        elif password != konfirmasi:
            flash("Konfirmasi password tidak sama.", "error")
        else:
            conn = get_db()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO pengguna (nama, username, email, password, nama_usaha)
                            VALUES (%s, %s, %s, %s, %s)
                        """, (nama, username, email, generate_password_hash(password), nama_usaha))
                flash("Registrasi berhasil. Silakan login.", "success")
                return redirect(url_for("login"))
            except psycopg2.errors.UniqueViolation:
                flash("Username atau email sudah digunakan.", "error")
            finally:
                conn.close()
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Kamu berhasil logout.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    # Admin melihat semua transaksi, pengguna hanya miliknya sendiri.
    if session["role"] == "admin":
        filter_sql, params = "", ()
        judul = "Dashboard Admin"
    else:
        filter_sql, params = "WHERE pengguna_id=%s", (session["user_id"],)
        judul = "Dashboard Keuangan"

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT COALESCE(SUM(jumlah) FILTER (WHERE jenis='Pemasukan'),0) AS pemasukan,
                       COALESCE(SUM(jumlah) FILTER (WHERE jenis='Pengeluaran'),0) AS pengeluaran,
                       COUNT(*) AS jumlah_transaksi
                FROM transaksi {filter_sql}
            """, params)
            ringkasan = cur.fetchone()
            ringkasan["laba"] = ringkasan["pemasukan"] - ringkasan["pengeluaran"]

            cur.execute(f"SELECT * FROM transaksi {filter_sql} ORDER BY tanggal DESC, id DESC LIMIT 8", params)
            transaksi = cur.fetchall()

            jumlah_pengguna = None
            if session["role"] == "admin":
                cur.execute("SELECT COUNT(*) AS jumlah_pengguna FROM pengguna")
                jumlah_pengguna = cur.fetchone()["jumlah_pengguna"]
    finally:
        conn.close()
    return render_template("dashboard.html", ringkasan=ringkasan, transaksi=transaksi,
                           jumlah_pengguna=jumlah_pengguna, judul=judul)

# Data untuk grafik di dashboard (dibaca oleh static/grafik.js)
@app.route("/api/grafik")
@login_required
def api_grafik():
    # Sama seperti dashboard: admin lihat semua, pengguna hanya miliknya.
    if session["role"] == "admin":
        filter_sql, params = "", ()
    else:
        filter_sql, params = "WHERE pengguna_id=%s", (session["user_id"],)

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT tanggal, jenis, kategori, jumlah FROM transaksi {filter_sql}", params)
            rows = cur.fetchall()
    finally:
        conn.close()

    return jsonify([
        {
            "tanggal": t["tanggal"].isoformat(),   # contoh: 2026-12-14
            "jenis": t["jenis"],                   # Pemasukan / Pengeluaran
            "kategori": t["kategori"],
            "jumlah": float(t["jumlah"]),
        }
        for t in rows
    ])

@app.route("/pengguna")
@role_required("admin")
def daftar_pengguna():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT p.id, p.nama, p.username, p.email, p.nama_usaha, p.created_at,
                       COUNT(t.id) AS jumlah_transaksi
                FROM pengguna p LEFT JOIN transaksi t ON t.pengguna_id=p.id
                GROUP BY p.id ORDER BY p.id DESC
            """)
            pengguna = cur.fetchall()
    finally:
        conn.close()
    return render_template("pengguna.html", pengguna=pengguna)

@app.route("/transaksi")
@role_required("pengguna")
def daftar_transaksi():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM transaksi WHERE pengguna_id=%s ORDER BY tanggal DESC, id DESC",
                        (session["user_id"],))
            rows = cur.fetchall()
    finally:
        conn.close()
    return render_template("transaksi.html", transaksi=rows)

@app.route("/transaksi/tambah", methods=["GET", "POST"])
@role_required("pengguna")
def tambah_transaksi():
    if request.method == "POST":
        tanggal = request.form.get("tanggal")
        jenis = request.form.get("jenis")
        kategori = request.form.get("kategori", "").strip()
        keterangan = request.form.get("keterangan", "").strip()
        try:
            jumlah = Decimal(request.form.get("jumlah", "0"))
            if jumlah <= 0:
                raise ValueError
        except (InvalidOperation, ValueError):
            flash("Jumlah harus berupa angka lebih dari 0.", "error")
            return render_template("form_transaksi.html", item=request.form, mode="Tambah", categories=get_categories())
        if jenis not in ("Pemasukan", "Pengeluaran") or not tanggal_valid(tanggal) or not kategori:
            flash("Lengkapi tanggal, jenis, dan kategori.", "error")
            return render_template("form_transaksi.html", item=request.form, mode="Tambah", categories=get_categories())
        conn = get_db()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO transaksi (pengguna_id, tanggal, jenis, kategori, keterangan, jumlah)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (session["user_id"], tanggal, jenis, kategori, keterangan, jumlah))
        finally:
            conn.close()
        flash("Transaksi berhasil ditambahkan.", "success")
        return redirect(url_for("daftar_transaksi"))
    return render_template("form_transaksi.html", item={"tanggal": date.today().isoformat()}, mode="Tambah", categories=get_categories())

@app.route("/transaksi/<int:id>/edit", methods=["GET", "POST"])
@role_required("pengguna")
def edit_transaksi(id):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM transaksi WHERE id=%s AND pengguna_id=%s", (id, session["user_id"]))
            item = cur.fetchone()
    finally:
        conn.close()
    if not item:
        flash("Transaksi tidak ditemukan.", "error")
        return redirect(url_for("daftar_transaksi"))
    if request.method == "POST":
        try:
            jumlah = Decimal(request.form.get("jumlah", "0"))
            if jumlah <= 0:
                raise ValueError
        except (InvalidOperation, ValueError):
            flash("Jumlah harus berupa angka lebih dari 0.", "error")
            return render_template("form_transaksi.html", item=request.form, mode="Edit", categories=get_categories())
        jenis = request.form.get("jenis")
        tanggal = request.form.get("tanggal")
        kategori = request.form.get("kategori", "").strip()
        if jenis not in ("Pemasukan", "Pengeluaran") or not tanggal_valid(tanggal) or not kategori:
            flash("Lengkapi semua data wajib.", "error")
            return render_template("form_transaksi.html", item=request.form, mode="Edit", categories=get_categories())
        conn = get_db()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE transaksi SET tanggal=%s, jenis=%s, kategori=%s, keterangan=%s, jumlah=%s
                        WHERE id=%s AND pengguna_id=%s
                    """, (tanggal, jenis, kategori, request.form.get("keterangan", "").strip(),
                          jumlah, id, session["user_id"]))
        finally:
            conn.close()
        flash("Transaksi berhasil diperbarui.", "success")
        return redirect(url_for("daftar_transaksi"))
    return render_template("form_transaksi.html", item=item, mode="Edit", categories=get_categories())

@app.post("/transaksi/<int:id>/hapus")
@role_required("pengguna")
def hapus_transaksi(id):
    conn = get_db()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM transaksi WHERE id=%s AND pengguna_id=%s", (id, session["user_id"]))
    finally:
        conn.close()
    flash("Transaksi berhasil dihapus.", "success")
    return redirect(url_for("daftar_transaksi"))

# Rekap per bulan, dipakai halaman laporan, PDF, dan Excel
def data_laporan(pengguna_id):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT TO_CHAR(DATE_TRUNC('month', tanggal), 'Mon YYYY') AS bulan,
                       DATE_TRUNC('month', tanggal) AS urut,
                       COALESCE(SUM(jumlah) FILTER (WHERE jenis='Pemasukan'),0) AS pemasukan,
                       COALESCE(SUM(jumlah) FILTER (WHERE jenis='Pengeluaran'),0) AS pengeluaran
                FROM transaksi WHERE pengguna_id=%s
                GROUP BY DATE_TRUNC('month', tanggal) ORDER BY urut DESC
            """, (pengguna_id,))
            return cur.fetchall()
    finally:
        conn.close()

@app.route("/laporan")
@role_required("pengguna")
def laporan():
    return render_template("laporan.html", laporan=data_laporan(session["user_id"]))

@app.route("/laporan/pdf")
@role_required("pengguna")
def laporan_pdf():
    rows = data_laporan(session["user_id"])
    style = getSampleStyleSheet()

    # Isi tabel: judul kolom, data per bulan, lalu total
    tabel = [["Bulan", "Pemasukan", "Pengeluaran", "Laba / Rugi"]]
    for r in rows:
        tabel.append([r["bulan"], rupiah(r["pemasukan"]), rupiah(r["pengeluaran"]),
                      rupiah(r["pemasukan"] - r["pengeluaran"])])
    masuk = sum(r["pemasukan"] for r in rows)
    keluar = sum(r["pengeluaran"] for r in rows)
    tabel.append(["TOTAL", rupiah(masuk), rupiah(keluar), rupiah(masuk - keluar)])

    t = Table(tabel, colWidths=[110, 135, 135, 135], repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))

    file = BytesIO()   # PDF dibuat di memori, tidak disimpan di server
    SimpleDocTemplate(file, pagesize=A4, leftMargin=40, rightMargin=40).build([
        Paragraph("Laporan Keuangan Bulanan", style["Title"]),
        Paragraph(escape(session.get("nama_usaha", "")), style["Heading2"]),
        Paragraph("Dicetak: " + date.today().strftime("%d/%m/%Y"), style["Normal"]),
        Spacer(1, 16),
        t,
    ])
    file.seek(0)
    return send_file(file, mimetype="application/pdf", as_attachment=True,
                     download_name=f"laporan-{date.today()}.pdf")

@app.route("/laporan/excel")
@role_required("pengguna")
def laporan_excel():
    rows = data_laporan(session["user_id"])
    wb = Workbook()
    ws = wb.active
    ws.title = "Laporan"
    ws.append(["Bulan", "Pemasukan", "Pengeluaran", "Laba / Rugi"])

    for i, r in enumerate(rows, start=2):   # baris 1 = judul kolom
        ws.append([r["bulan"], r["pemasukan"], r["pengeluaran"], f"=B{i}-C{i}"])
    if rows:
        n = len(rows) + 1
        ws.append(["TOTAL", f"=SUM(B2:B{n})", f"=SUM(C2:C{n})", f"=SUM(D2:D{n})"])
        for sel in ws[ws.max_row]:
            sel.font = Font(bold=True)

    for sel in ws[1]:
        sel.font = Font(bold=True)
    for baris in ws.iter_rows(min_row=2, min_col=2):
        for sel in baris:
            sel.number_format = '"Rp" #,##0;-"Rp" #,##0'
    for kolom in "ABCD":
        ws.column_dimensions[kolom].width = 20

    file = BytesIO()
    wb.save(file)
    file.seek(0)
    return send_file(file, as_attachment=True, download_name=f"laporan-{date.today()}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/pengguna/<int:id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_pengguna(id):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nama, username, email, nama_usaha FROM pengguna WHERE id=%s", (id,))
            item = cur.fetchone()
    finally:
        conn.close()
    if not item:
        flash("Pengguna tidak ditemukan.", "error")
        return redirect(url_for("daftar_pengguna"))
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        nama_usaha = request.form.get("nama_usaha", "").strip()
        password = request.form.get("password", "")
        if not all([nama, username, email, nama_usaha]):
            flash("Nama, username, email, dan nama usaha wajib diisi.", "error")
        elif password and len(password) < 8:
            flash("Password baru minimal 8 karakter.", "error")
        else:
            conn = get_db()
            try:
                with conn:
                    with conn.cursor() as cur:
                        if password:
                            cur.execute("""UPDATE pengguna SET nama=%s, username=%s, email=%s,
                                nama_usaha=%s, password=%s WHERE id=%s""",
                                (nama, username, email, nama_usaha, generate_password_hash(password), id))
                        else:
                            cur.execute("""UPDATE pengguna SET nama=%s, username=%s, email=%s,
                                nama_usaha=%s WHERE id=%s""", (nama, username, email, nama_usaha, id))
                flash("Data pengguna berhasil diperbarui.", "success")
                return redirect(url_for("daftar_pengguna"))
            except psycopg2.errors.UniqueViolation:
                flash("Username atau email sudah digunakan akun lain.", "error")
            finally:
                conn.close()
        item = {"id": id, "nama": nama, "username": username, "email": email, "nama_usaha": nama_usaha}
    return render_template("form_pengguna.html", item=item)

@app.post("/pengguna/<int:id>/hapus")
@role_required("admin")
def hapus_pengguna(id):
    conn = get_db()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM pengguna WHERE id=%s", (id,))
                deleted = cur.rowcount
    finally:
        conn.close()
    flash("Pengguna dan transaksi terkait berhasil dihapus." if deleted else "Pengguna tidak ditemukan.",
          "success" if deleted else "error")
    return redirect(url_for("daftar_pengguna"))

@app.route("/kategori", methods=["GET", "POST"])
@role_required("admin")
def kelola_kategori():
    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        jenis = request.form.get("jenis", "")
        if not nama or jenis not in ("Pemasukan", "Pengeluaran"):
            flash("Nama dan jenis kategori wajib diisi.", "error")
        else:
            conn = get_db()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO kategori (nama, jenis) VALUES (%s, %s)", (nama, jenis))
                flash("Kategori berhasil ditambahkan.", "success")
                return redirect(url_for("kelola_kategori"))
            except psycopg2.errors.UniqueViolation:
                flash("Kategori dengan nama dan jenis tersebut sudah ada.", "error")
            finally:
                conn.close()
    return render_template("kategori.html", categories=get_categories())

@app.post("/kategori/<int:id>/hapus")
@role_required("admin")
def hapus_kategori(id):
    conn = get_db()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM kategori WHERE id=%s", (id,))
                deleted = cur.rowcount
    finally:
        conn.close()
    flash("Kategori berhasil dihapus." if deleted else "Kategori tidak ditemukan.",
          "success" if deleted else "error")
    return redirect(url_for("kelola_kategori"))

if __name__ == "__main__":
    try:
        init_db()
        print("Database siap digunakan.")
    except Exception as e:
        print("\nGagal terhubung ke PostgreSQL:", e)
        print("Periksa konfigurasi file .env")
        raise
    app.run(debug=True)