"""Pembuat laporan keuangan. Semua angka dihitung ulang dari transaksi oleh server.

Setiap pembuat menerima (pengguna, filter) dan mengembalikan struktur laporan
(lihat ekspor.py). Cakupan data selalu dibatasi pada kegiatan yang boleh diakses pengguna.
"""
import os
from datetime import datetime
from decimal import Decimal

from django.conf import settings

from .alur import kegiatan_qs
from .keuangan import anggaran_kategori, rab_berlaku, rincian_kas
from .models import (
    KasRekening, KategoriBelanja, Pengeluaran, PengeluaranAlokasi, Penerimaan, RAB, RABItem,
    SumberDana,
)
from .permissions import izin_user

PN = Penerimaan.Status
PK = Pengeluaran.Status
NAMA_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
              "September", "Oktober", "November", "Desember"]


def tgl(d):
    return d.strftime("%d-%m-%Y") if d else ""


class FilterLaporan:
    """Filter dari parameter GET; nilai tidak valid diabaikan."""

    def __init__(self, data):
        self.kegiatan = self._int(data.get("kegiatan"))
        self.tahun = self._int(data.get("tahun"))
        self.sumber = self._int(data.get("sumber"))
        self.kategori = self._int(data.get("kategori"))
        self.status = (data.get("status") or "").strip()
        self.dari = self._tgl(data.get("dari"))
        self.sampai = self._tgl(data.get("sampai"))

    @staticmethod
    def _int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _tgl(v):
        try:
            return datetime.strptime(v, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None

    def ringkas(self):
        bag = []
        if self.kegiatan:
            from .models import Kegiatan
            k = Kegiatan.objects.filter(pk=self.kegiatan).first()
            bag.append(f"Kegiatan: {k.kode} {k.nama}" if k else "Kegiatan: -")
        if self.tahun:
            bag.append(f"Tahun anggaran: {self.tahun}")
        if self.dari or self.sampai:
            bag.append(f"Periode: {tgl(self.dari) or 'awal'} s.d. {tgl(self.sampai) or 'sekarang'}")
        if self.sumber:
            s = SumberDana.objects.filter(pk=self.sumber).first()
            bag.append(f"Sumber dana: {s.nama if s else '-'}")
        if self.kategori:
            k = KategoriBelanja.objects.filter(pk=self.kategori).first()
            bag.append(f"Kategori: {k.nama if k else '-'}")
        if self.status:
            bag.append(f"Status: {self.status.replace('_', ' ')}")
        return " | ".join(bag) if bag else "Semua data yang dapat Anda akses"

    def kunci(self):
        return {k: v for k, v in {
            "kegiatan": self.kegiatan, "tahun": self.tahun, "sumber": self.sumber,
            "kategori": self.kategori, "status": self.status,
            "dari": self.dari.isoformat() if self.dari else None,
            "sampai": self.sampai.isoformat() if self.sampai else None}.items() if v}


def _kegiatan(user, f):
    qs = kegiatan_qs(user).select_related("ketua").order_by("kode")
    if f.kegiatan:
        qs = qs.filter(pk=f.kegiatan)
    if f.tahun:
        qs = qs.filter(tahun_anggaran=f.tahun)
    return list(qs)


def _tanggal(qs, f, kolom="tanggal"):
    if f.dari:
        qs = qs.filter(**{f"{kolom}__gte": f.dari})
    if f.sampai:
        qs = qs.filter(**{f"{kolom}__lte": f.sampai})
    return qs


def _penerimaan(keg, f, status=None):
    qs = Penerimaan.objects.filter(kegiatan__in=keg).select_related(
        "kegiatan", "sumber__sumber_dana", "kas")
    if status:
        qs = qs.filter(status__in=status)
    if f.sumber:
        qs = qs.filter(sumber__sumber_dana_id=f.sumber)
    return _tanggal(qs, f)


def _pengeluaran_baris(keg, f, status):
    """Daftar (pengeluaran, nominal_yang_dihitung). Bila filter sumber aktif, nominal = bagian
    pengeluaran yang dibebankan ke sumber tersebut."""
    qs = Pengeluaran.objects.filter(kegiatan__in=keg, status__in=status).select_related(
        "kegiatan", "kategori", "kas").prefetch_related("alokasi__sumber__sumber_dana")
    if f.kategori:
        qs = qs.filter(kategori_id=f.kategori)
    qs = _tanggal(qs, f)
    hasil = []
    for x in qs.order_by("tanggal", "id"):
        if f.sumber:
            n = sum(a.nominal for a in x.alokasi.all() if a.sumber.sumber_dana_id == f.sumber)
            if n:
                hasil.append((x, n))
        else:
            hasil.append((x, x.nominal))
    return hasil


def _status_pilihan(f, daftar, bawaan):
    """Status yang dipakai: pilihan pengguna bila sah, jika tidak bawaan."""
    return [f.status] if f.status in dict(daftar) else list(bawaan)


def _persen(real, ang):
    return round(real * 100 / ang) if ang else None


# ----------------------------------------------------------------- Pembuat

def lap_rab(user, f):
    kolom = [("Kegiatan", "teks"), ("Versi", "angka"), ("Kategori", "teks"), ("Uraian", "teks"),
             ("Volume", "teks"), ("Satuan", "teks"), ("Harga satuan", "rp"), ("Jumlah", "rp")]
    baris, total = [], 0
    status = f.status if f.status in dict(RAB.Status.choices) else RAB.Status.DISETUJUI
    for k in _kegiatan(user, f):
        rab = k.rab_list.filter(status=status).order_by("-versi").first()
        if not rab:
            continue
        items = rab.items.select_related("kategori")
        if f.kategori:
            items = items.filter(kategori_id=f.kategori)
        for it in items:
            vol = Decimal(it.volume).normalize()
            baris.append([f"{k.kode} {k.nama}", rab.versi, it.kategori.nama, it.uraian,
                          f"{vol:f}".replace(".", ","), it.satuan, it.harga_satuan, it.jumlah])
            total += it.jumlah
    return {"judul": "Laporan RAB", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", None, "", "", "", "", None, total] if baris else None,
            "catatan": [f"Menampilkan RAB berstatus {RAB.Status(status).label} (versi terbaru per kegiatan)."]}


def lap_penerimaan(user, f):
    kolom = [("Nomor bukti", "teks"), ("Tanggal", "tgl"), ("Kegiatan", "teks"),
             ("Sumber dana", "teks"), ("Pemberi", "teks"), ("Uraian", "teks"),
             ("Metode", "teks"), ("Kas/rekening", "teks"), ("Nominal", "rp"), ("Status", "teks")]
    status = _status_pilihan(f, PN.choices, [PN.TERVERIFIKASI])
    qs = _penerimaan(_kegiatan(user, f), f, status).order_by("tanggal", "id")
    baris, total = [], 0
    for p in qs:
        baris.append([p.nomor_bukti, p.tanggal, p.kegiatan.kode, p.sumber.sumber_dana.nama,
                      p.pemberi, p.uraian, p.get_metode_display(), p.kas.nama, p.nominal,
                      p.get_status_display()])
        total += p.nominal
    return {"judul": "Laporan Penerimaan", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", None, "", "", "", "", "", "", total, ""] if baris else None,
            "catatan": ["Status yang ditampilkan: " + ", ".join(PN(s).label for s in status) + "."]}


def lap_pengeluaran(user, f):
    kolom = [("Nomor bukti", "teks"), ("Tanggal", "tgl"), ("Kegiatan", "teks"),
             ("Kategori", "teks"), ("Dibayarkan kepada", "teks"), ("Uraian", "teks"),
             ("Sumber dana", "teks"), ("Kas/rekening", "teks"), ("Nominal", "rp"),
             ("Status", "teks")]
    status = _status_pilihan(f, PK.choices, [PK.TERVERIFIKASI])
    baris, total = [], 0
    for x, n in _pengeluaran_baris(_kegiatan(user, f), f, status):
        sumber = "; ".join(
            f"{a.sumber.sumber_dana.nama} ({a.nominal:,})".replace(",", ".")
            for a in x.alokasi.all())
        baris.append([x.nomor_bukti, x.tanggal, x.kegiatan.kode, x.kategori.nama, x.penerima,
                      x.uraian, sumber, x.kas.nama, n, x.get_status_display()])
        total += n
    cat = ["Status yang ditampilkan: " + ", ".join(PK(s).label for s in status) + "."]
    if f.sumber:
        cat.append("Karena filter sumber dana aktif, nominal adalah bagian yang dibebankan ke sumber tersebut.")
    return {"judul": "Laporan Pengeluaran", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", None, "", "", "", "", "", "", total, ""] if baris else None,
            "catatan": cat}


def _anggaran_per_kategori(k, f):
    ang = anggaran_kategori(k)
    if f.kategori:
        ang = {kid: v for kid, v in ang.items() if kid == f.kategori}
    return ang


def _realisasi_per_kategori(keg, f):
    """{(kegiatan_id, kategori_id): (realisasi, proses)} sesuai filter periode/sumber."""
    hasil = {}
    for status, idx in ((PK.TERVERIFIKASI, 0), ((PK.MENUNGGU, PK.MENUNGGU_SETUJU), 1)):
        st = [status] if idx == 0 else list(status)
        for x, n in _pengeluaran_baris(keg, f, st):
            r = list(hasil.get((x.kegiatan_id, x.kategori_id), [0, 0]))
            r[idx] += n
            hasil[(x.kegiatan_id, x.kategori_id)] = r
    return hasil


def lap_realisasi(user, f):
    kolom = [("Kegiatan", "teks"), ("Kategori", "teks"), ("Anggaran RAB", "rp"),
             ("Realisasi", "rp"), ("Dalam proses", "rp"), ("Sisa anggaran", "rp"),
             ("Serapan", "persen")]
    keg = _kegiatan(user, f)
    nama_kat = {k.pk: k.nama for k in KategoriBelanja.objects.all()}
    real = _realisasi_per_kategori(keg, f)
    baris, ta, tr, tp = [], 0, 0, 0
    for k in keg:
        ang = _anggaran_per_kategori(k, f)
        for kid in sorted(set(ang) | {c for (kg, c) in real if kg == k.pk}, key=lambda i: nama_kat[i]):
            a = ang.get(kid, 0)
            r, pr = real.get((k.pk, kid), (0, 0))
            baris.append([f"{k.kode} {k.nama}", nama_kat[kid], a, r, pr, a - r, _persen(r, a)])
            ta, tr, tp = ta + a, tr + r, tp + pr
    return {"judul": "Laporan Realisasi Anggaran", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", "", ta, tr, tp, ta - tr, _persen(tr, ta)] if baris else None,
            "catatan": ["Anggaran = total RAB yang disetujui. Realisasi = pengeluaran terverifikasi "
                        "sesuai filter periode/sumber dana; 'Dalam proses' = belum final."]}


def lap_saldo(user, f):
    kolom = [("Kegiatan", "teks"), ("Status kegiatan", "teks"), ("Anggaran RAB", "rp"),
             ("Penerimaan", "rp"), ("Pengeluaran", "rp"), ("Saldo kegiatan", "rp")]
    keg = _kegiatan(user, f)
    pen, peng = {}, {}
    for p in _penerimaan(keg, f, [PN.TERVERIFIKASI]):
        pen[p.kegiatan_id] = pen.get(p.kegiatan_id, 0) + p.nominal
    for x, n in _pengeluaran_baris(keg, f, [PK.TERVERIFIKASI]):
        peng[x.kegiatan_id] = peng.get(x.kegiatan_id, 0) + n
    baris, t = [], [0, 0, 0, 0]
    for k in keg:
        a = sum(anggaran_kategori(k).values())
        m, e = pen.get(k.pk, 0), peng.get(k.pk, 0)
        baris.append([f"{k.kode} {k.nama}", k.get_status_display(), a, m, e, m - e])
        t = [t[0] + a, t[1] + m, t[2] + e, t[3] + m - e]
    return {"judul": "Laporan Saldo Kegiatan", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", "", *t] if baris else None,
            "catatan": ["Saldo kegiatan = penerimaan terverifikasi dikurangi pengeluaran terverifikasi."]}


def lap_per_sumber(user, f):
    kolom = [("Kegiatan", "teks"), ("Sumber dana", "teks"), ("Penggunaan", "teks"),
             ("Rencana", "rp"), ("Diterima", "rp"), ("Terpakai", "rp"), ("Saldo", "rp")]
    keg = _kegiatan(user, f)
    baris, t = [], [0, 0, 0, 0]
    for k in keg:
        for ks in k.sumber_dana_list.select_related("sumber_dana"):
            if f.sumber and ks.sumber_dana_id != f.sumber:
                continue
            masuk = sum(p.nominal for p in _penerimaan([k], f, [PN.TERVERIFIKASI]) if p.sumber_id == ks.pk)
            qs = _tanggal(PengeluaranAlokasi.objects.filter(
                sumber=ks, pengeluaran__status=PK.TERVERIFIKASI), f, "pengeluaran__tanggal")
            if f.kategori:
                qs = qs.filter(pengeluaran__kategori_id=f.kategori)
            pakai = sum(a.nominal for a in qs)
            baris.append([f"{k.kode} {k.nama}", ks.sumber_dana.nama,
                          "Terbatas" if ks.terbatas else "Bebas", ks.rencana_nominal, masuk,
                          pakai, masuk - pakai])
            t = [t[0] + ks.rencana_nominal, t[1] + masuk, t[2] + pakai, t[3] + masuk - pakai]
    return {"judul": "Laporan per Sumber Dana", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", "", "", *t] if baris else None,
            "catatan": ["Diterima dan terpakai dihitung dari transaksi terverifikasi sesuai periode."]}


def lap_per_kategori(user, f):
    kolom = [("Kategori", "teks"), ("Anggaran RAB", "rp"), ("Realisasi", "rp"),
             ("Dalam proses", "rp"), ("Sisa anggaran", "rp"), ("Serapan", "persen"),
             ("Jumlah transaksi", "angka")]
    keg = _kegiatan(user, f)
    nama = {k.pk: k.nama for k in KategoriBelanja.objects.all()}
    ang, real, proses, jml = {}, {}, {}, {}
    for k in keg:
        for kid, v in _anggaran_per_kategori(k, f).items():
            ang[kid] = ang.get(kid, 0) + v
    for (kg, kid), (r, pr) in _realisasi_per_kategori(keg, f).items():
        real[kid] = real.get(kid, 0) + r
        proses[kid] = proses.get(kid, 0) + pr
    for x, _ in _pengeluaran_baris(keg, f, [PK.TERVERIFIKASI]):
        jml[x.kategori_id] = jml.get(x.kategori_id, 0) + 1
    baris, t = [], [0, 0, 0]
    for kid in sorted(set(ang) | set(real) | set(proses), key=lambda i: nama[i]):
        a, r, pr = ang.get(kid, 0), real.get(kid, 0), proses.get(kid, 0)
        baris.append([nama[kid], a, r, pr, a - r, _persen(r, a), jml.get(kid, 0)])
        t = [t[0] + a, t[1] + r, t[2] + pr]
    return {"judul": "Laporan per Kategori Belanja", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", t[0], t[1], t[2], t[0] - t[1], _persen(t[1], t[0]),
                      sum(jml.values())] if baris else None,
            "catatan": ["Gabungan seluruh kegiatan sesuai filter."]}


def lap_kas(user, f):
    kolom = [("Kas/rekening", "teks"), ("Jenis", "teks"), ("Saldo awal periode", "rp"),
             ("Penerimaan", "rp"), ("Pengeluaran", "rp"), ("Transfer masuk", "rp"),
             ("Transfer keluar", "rp"), ("Saldo akhir", "rp")]
    baris, t = [], [0] * 6
    for kas in KasRekening.objects.filter(aktif=True):
        akhir = rincian_kas(kas, sampai_tanggal=f.sampai)
        awal = rincian_kas(kas, sebelum_tanggal=f.dari)["saldo"] if f.dari else kas.saldo_awal
        if f.dari:
            sblm = rincian_kas(kas, sebelum_tanggal=f.dari)
            alir = {k: akhir[k] - sblm[k] for k in
                    ("penerimaan", "pengeluaran", "transfer_masuk", "transfer_keluar")}
        else:
            alir = {k: akhir[k] for k in
                    ("penerimaan", "pengeluaran", "transfer_masuk", "transfer_keluar")}
        saldo = awal + alir["penerimaan"] - alir["pengeluaran"] + alir["transfer_masuk"] - alir["transfer_keluar"]
        baris.append([kas.nama, kas.get_jenis_display(), awal, alir["penerimaan"],
                      alir["pengeluaran"], alir["transfer_masuk"], alir["transfer_keluar"], saldo])
        t = [t[0] + awal, t[1] + alir["penerimaan"], t[2] + alir["pengeluaran"],
             t[3] + alir["transfer_masuk"], t[4] + alir["transfer_keluar"], t[5] + saldo]
    return {"judul": "Laporan Kas dan Rekening", "kolom": kolom, "baris": baris,
            "total": ["TOTAL", "", *t] if baris else None,
            "catatan": ["Laporan kas mencakup seluruh kas/rekening (tidak dibatasi kegiatan). "
                        "Pemindahan antar kas tidak dihitung sebagai penerimaan atau pengeluaran kegiatan."]}


def lap_perubahan(user, f):
    kolom = [("Kegiatan", "teks"), ("Versi RAB", "angka"), ("Status", "teks"),
             ("Total RAB", "rp"), ("Selisih dari versi sebelumnya", "rp"),
             ("Dibuat", "tgl"), ("Disetujui", "tgl"), ("Catatan", "teks")]
    baris = []
    for k in _kegiatan(user, f):
        versi = list(k.rab_list.order_by("versi"))
        sebelum = None
        for r in versi:
            dibuat = r.dibuat.date()
            masuk = ((not f.dari or dibuat >= f.dari) and (not f.sampai or dibuat <= f.sampai)
                     and (not f.status or r.status == f.status))
            if masuk:
                baris.append([f"{k.kode} {k.nama}", r.versi, r.get_status_display(), r.total,
                              (r.total - sebelum) if sebelum is not None else None, dibuat,
                              r.disetujui_pada.date() if r.disetujui_pada else None, r.catatan])
            sebelum = r.total
    return {"judul": "Laporan Perubahan Anggaran", "kolom": kolom, "baris": baris, "total": None,
            "catatan": ["Setiap revisi RAB tersimpan sebagai versi baru; selisih dihitung terhadap versi sebelumnya."]}


JENIS = {
    "rab": {"judul": "Laporan RAB", "fn": lap_rab, "izin": None,
            "ket": "Rincian RAB per kegiatan.", "filter": "kegiatan, tahun, kategori, status RAB"},
    "penerimaan": {"judul": "Laporan Penerimaan", "fn": lap_penerimaan, "izin": None,
                   "ket": "Daftar penerimaan dana.", "filter": "kegiatan, tahun, periode, sumber dana, status"},
    "pengeluaran": {"judul": "Laporan Pengeluaran", "fn": lap_pengeluaran, "izin": None,
                    "ket": "Daftar pengeluaran dan pembebanan sumber dana.",
                    "filter": "kegiatan, tahun, periode, sumber dana, kategori, status"},
    "realisasi": {"judul": "Laporan Realisasi Anggaran", "fn": lap_realisasi, "izin": None,
                  "ket": "RAB dibandingkan realisasi per kategori.",
                  "filter": "kegiatan, tahun, periode, sumber dana, kategori"},
    "saldo": {"judul": "Laporan Saldo Kegiatan", "fn": lap_saldo, "izin": None,
              "ket": "Penerimaan, pengeluaran, dan saldo tiap kegiatan.",
              "filter": "kegiatan, tahun, periode, sumber dana"},
    "sumber": {"judul": "Laporan per Sumber Dana", "fn": lap_per_sumber, "izin": None,
               "ket": "Rencana, diterima, terpakai, dan saldo tiap sumber dana.",
               "filter": "kegiatan, tahun, periode, sumber dana, kategori"},
    "kategori": {"judul": "Laporan per Kategori Belanja", "fn": lap_per_kategori, "izin": None,
                 "ket": "Anggaran dan realisasi per kategori, seluruh kegiatan.",
                 "filter": "kegiatan, tahun, periode, sumber dana, kategori"},
    "kas": {"judul": "Laporan Kas dan Rekening", "fn": lap_kas, "izin": ("lihat_kas", "kelola_kas"),
            "ket": "Saldo awal, mutasi, dan saldo akhir tiap kas/rekening.", "filter": "periode"},
    "perubahan": {"judul": "Laporan Perubahan Anggaran", "fn": lap_perubahan, "izin": None,
                  "ket": "Riwayat revisi RAB dan selisih antar versi.",
                  "filter": "kegiatan, tahun, periode, status RAB"},
}


def jenis_tersedia(user):
    izin = izin_user(user)
    return {k: v for k, v in JENIS.items() if not v["izin"] or izin & set(v["izin"])}


def status_pilihan_untuk(kode):
    if kode in ("penerimaan",):
        return Penerimaan.Status.choices
    if kode in ("pengeluaran",):
        return Pengeluaran.Status.choices
    if kode in ("rab", "perubahan"):
        return RAB.Status.choices
    return []


def buat_laporan(kode, user, f):
    lap = JENIS[kode]["fn"](user, f)
    lap["kode"] = kode
    return lap


def ambil_kop():
    """Kop surat dari Pengaturan Kop (Data Master); cadangan: kop teks bawaan."""
    from .models import PengaturanKop
    baris, logo = None, None
    kop = PengaturanKop.objects.first()
    if kop:
        baris = [b for b in (kop.baris_1, kop.baris_2, kop.baris_3, kop.baris_4) if b.strip()]
        if kop.logo:
            try:
                if os.path.exists(kop.logo.path):
                    logo = kop.logo.path
            except (ValueError, NotImplementedError):
                logo = None
    if not baris:
        baris = list(getattr(settings, "KOP_BARIS", None) or
                     ["PESANTREN IMAM SYAFI'I", "Laporan Keuangan Kegiatan"])
    if logo is None:
        for nama in ("logo.png", "logo.jpg", "logo.jpeg"):
            p = os.path.join(settings.MEDIA_ROOT, "kop", nama)
            if os.path.exists(p):
                logo = p
                break
    return {"baris": baris, "logo": logo}
