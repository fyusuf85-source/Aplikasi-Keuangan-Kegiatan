"""Alur kerja RAB: pembuatan versi, pengajuan, pemeriksaan, persetujuan.

Semua aturan status dan pemisahan tugas dijaga di sini (sisi server),
bukan di tampilan.
"""
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from .audit import catat, snapshot
from .models import (
    RAB, Kegiatan, Notifikasi, Peran, Pengguna, RABItem, RiwayatPersetujuan,
)
from .permissions import izin_user, penerima_izin

S = RAB.Status


class AlurError(Exception):
    """Pelanggaran aturan alur; pesannya aman ditampilkan ke pengguna."""


# ------------------------------------------------------------- Ruang lingkup

def kegiatan_qs(user):
    """Kegiatan yang boleh dilihat pengguna. Panitia hanya kegiatan miliknya."""
    qs = Kegiatan.objects.all()
    if user.peran == Peran.PANITIA:
        qs = qs.filter(
            Q(ketua=user) | Q(dibuat_oleh=user) | Q(panitia__pengguna=user)
        ).distinct()
    return qs


def boleh_akses(user, kegiatan):
    return kegiatan_qs(user).filter(pk=kegiatan.pk).exists()


# ---------------------------------------------------------------- Notifikasi

def beri_notifikasi(penerima, pesan, tautan, kecuali=None):
    sudah = set()
    for u in penerima:
        if u is None or u.pk in sudah or (kecuali and u.pk == kecuali.pk):
            continue
        sudah.add(u.pk)
        Notifikasi.objects.create(pengguna=u, pesan=pesan[:300], tautan=tautan)


# ------------------------------------------------------------- Aturan status

# aksi -> (status asal, status tujuan, izin yang diperlukan per status asal,
#          alasan wajib, label tombol, gaya tombol)
ATURAN = {
    "ajukan": {
        "dari": {S.DRAFT: "susun_rab", S.DIREVISI: "susun_rab"},
        "ke": S.DIAJUKAN, "alasan_wajib": False,
        "label": "Ajukan untuk diperiksa", "gaya": "success",
    },
    "mulai_periksa": {
        "dari": {S.DIAJUKAN: "periksa_rab"},
        "ke": S.DIPERIKSA, "alasan_wajib": False,
        "label": "Mulai pemeriksaan", "gaya": "primary",
    },
    "teruskan": {
        "dari": {S.DIPERIKSA: "periksa_rab"},
        "ke": S.MENUNGGU, "alasan_wajib": False,
        "label": "Teruskan ke Pimpinan", "gaya": "success",
    },
    "kembalikan": {
        "dari": {S.DIPERIKSA: "periksa_rab", S.MENUNGGU: "setujui_rab"},
        "ke": S.DIREVISI, "alasan_wajib": True,
        "label": "Kembalikan untuk diperbaiki", "gaya": "warning",
    },
    "setujui": {
        "dari": {S.MENUNGGU: "setujui_rab"},
        "ke": S.DISETUJUI, "alasan_wajib": False,
        "label": "Setujui", "gaya": "success",
    },
    "tolak": {
        "dari": {S.MENUNGGU: "setujui_rab"},
        "ke": S.DITOLAK, "alasan_wajib": True,
        "label": "Tolak", "gaya": "danger",
    },
}

# Pemisahan tugas: siapa yang tidak boleh melakukan aksi pada RAB ini
def _terlarang(aksi, rab, user):
    if aksi in ("mulai_periksa", "teruskan"):
        return user.pk == rab.diajukan_oleh_id
    if aksi == "kembalikan":
        if rab.status == S.DIPERIKSA:
            return user.pk == rab.diajukan_oleh_id
        return user.pk in (rab.diajukan_oleh_id, rab.diperiksa_oleh_id)
    if aksi in ("setujui", "tolak"):
        return user.pk in (rab.diajukan_oleh_id, rab.diperiksa_oleh_id)
    return False


def aksi_tersedia(rab, user):
    """Daftar aksi yang boleh dilakukan pengguna pada RAB ini (untuk tombol)."""
    izin = izin_user(user)
    hasil = []
    for kode, a in ATURAN.items():
        perlu = a["dari"].get(rab.status)
        if perlu is None or perlu not in izin:
            continue
        if kode == "ajukan" and not boleh_akses(user, rab.kegiatan):
            continue
        if _terlarang(kode, rab, user):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"],
                      "wajib": a["alasan_wajib"]})
    return hasil


# ------------------------------------------------------------------- Riwayat

def _riwayat(rab, aksi, user, sebelum, sesudah, alasan=""):
    RiwayatPersetujuan.objects.create(
        jenis_objek="rab", objek_id=rab.pk, kegiatan=rab.kegiatan,
        keterangan_objek=f"RAB v{rab.versi}", aksi=aksi,
        status_sebelum=sebelum, status_sesudah=sesudah, alasan=alasan,
        pengguna=user, nama_pengguna=user.username if user else "",
    )


def _tautan(rab):
    return reverse("rab_detail", args=[rab.pk])


# ------------------------------------------------------------ Buat versi RAB

def buat_rab(kegiatan, user, request=None):
    """Membuat RAB versi 1 (kosong) atau versi baru hasil salinan versi terakhir."""
    if "susun_rab" not in izin_user(user):
        raise AlurError("Anda tidak berwenang menyusun RAB.")
    if not boleh_akses(user, kegiatan):
        raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
    with transaction.atomic():
        kegiatan = Kegiatan.objects.select_for_update().get(pk=kegiatan.pk)
        if kegiatan.terkunci:
            raise AlurError("Kegiatan sudah selesai dan terkunci.")
        if kegiatan.rab_list.filter(status__in=RAB.STATUS_BERJALAN).exists():
            raise AlurError(
                "Masih ada RAB yang sedang disusun atau diproses. "
                "Selesaikan dulu sebelum membuat versi baru.")
        terakhir = kegiatan.rab_list.order_by("-versi").first()
        rab = RAB.objects.create(
            kegiatan=kegiatan, versi=(terakhir.versi + 1) if terakhir else 1,
            status=S.DRAFT, dibuat_oleh=user,
            persen_tak_terduga=terakhir.persen_tak_terduga if terakhir else 0)
        if terakhir:
            RABItem.objects.bulk_create([
                RABItem(rab=rab, kategori_id=i.kategori_id, uraian=i.uraian,
                        volume=i.volume, satuan=i.satuan, seksi=i.seksi,
                        harga_satuan=i.harga_satuan, keterangan=i.keterangan, jumlah=i.jumlah)
                for i in terakhir.items.filter(otomatis=False)
            ])
            rab.hitung_ulang()
        _riwayat(rab, "buat", user, "", S.DRAFT,
                 f"Disalin dari versi {terakhir.versi}" if terakhir else "")
        catat(request, "buat_versi", "RAB", rab.pk, None, snapshot(rab),
              keterangan=str(rab), user=user)
    return rab


# ------------------------------------------------------------ Jalankan aksi

def jalankan_aksi(rab_pk, aksi, user, alasan="", request=None):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        rab = (RAB.objects.select_for_update().select_related("kegiatan")
               .get(pk=rab_pk))
        izin_perlu = a["dari"].get(rab.status)
        if izin_perlu is None:
            raise AlurError(
                "Status RAB sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if izin_perlu not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if aksi == "ajukan" and not boleh_akses(user, rab.kegiatan):
            raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
        if _terlarang(aksi, rab, user):
            raise AlurError(
                "Demi pemisahan tugas, Anda tidak dapat memproses RAB yang "
                "Anda ajukan atau periksa sendiri.")
        if a["alasan_wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum = snapshot(rab)
        status_lama = rab.status
        now = timezone.now()

        if aksi == "ajukan":
            if rab.kegiatan.terkunci:
                raise AlurError("Kegiatan sudah selesai dan terkunci.")
            rab.hitung_ulang()
            if not rab.items.exists() or rab.total <= 0:
                raise AlurError(
                    "RAB belum berisi rincian. Isi minimal satu item dengan nilai lebih dari nol.")
            rab.diajukan_oleh = user
            rab.diajukan_pada = now
            rab.diperiksa_oleh = None
        elif aksi == "mulai_periksa":
            rab.diperiksa_oleh = user
        elif aksi == "setujui":
            rab.disetujui_oleh = user
            rab.disetujui_pada = now

        rab.status = a["ke"]
        rab.save()

        if aksi == "setujui":
            lama = list(RAB.objects.filter(kegiatan=rab.kegiatan, status=S.DISETUJUI)
                        .exclude(pk=rab.pk))
            for r in lama:
                r.status = S.DIGANTIKAN
                r.save(update_fields=["status", "diubah"])
                _riwayat(r, "digantikan", user, S.DISETUJUI, S.DIGANTIKAN,
                         f"Digantikan oleh versi {rab.versi}")
            if rab.kegiatan.status == Kegiatan.Status.DRAFT:
                rab.kegiatan.status = Kegiatan.Status.AKTIF
                rab.kegiatan.save(update_fields=["status", "diubah"])

        _riwayat(rab, aksi, user, status_lama, rab.status, alasan)
        catat(request, f"rab_{aksi}", "RAB", rab.pk, sebelum, snapshot(rab),
              keterangan=(f"{rab} - {alasan}" if alasan else str(rab))[:300], user=user)

        _kirim_notifikasi(aksi, rab, user)
    return rab


def _kirim_notifikasi(aksi, rab, user):
    k = rab.kegiatan
    nama = f"RAB {k.kode} (v{rab.versi}) - {k.nama}"
    tautan = _tautan(rab)
    pengaju = [rab.diajukan_oleh, k.ketua, rab.dibuat_oleh]
    if aksi == "ajukan":
        beri_notifikasi(penerima_izin("periksa_rab"),
                        f"{nama}: diajukan, menunggu pemeriksaan.", tautan, user)
    elif aksi == "mulai_periksa":
        beri_notifikasi(pengaju, f"{nama}: sedang diperiksa Bagian Keuangan.", tautan, user)
    elif aksi == "teruskan":
        beri_notifikasi(penerima_izin("setujui_rab"),
                        f"{nama}: sudah diperiksa, menunggu persetujuan Anda.", tautan, user)
    elif aksi == "kembalikan":
        beri_notifikasi(pengaju, f"{nama}: dikembalikan untuk diperbaiki.", tautan, user)
    elif aksi == "setujui":
        beri_notifikasi(pengaju, f"{nama}: DISETUJUI.", tautan, user)
    elif aksi == "tolak":
        beri_notifikasi(pengaju, f"{nama}: DITOLAK.", tautan, user)


# --------------------------------------------------------------- Tugas pengguna

def tugas_pengguna(user):
    """Pekerjaan yang menunggu tindakan pengguna (untuk dashboard).

    Setiap item: dict(judul, sub, url, ket, status)."""
    from .models import LPJ, Pencairan, Penerimaan, Pengeluaran, UangMuka

    izin = izin_user(user)
    hasil = []

    def tambah_rab(r, ket):
        hasil.append({"judul": f"{r.kegiatan.kode} · RAB v{r.versi}", "sub": r.kegiatan.nama,
                      "url": reverse("rab_detail", args=[r.pk]), "ket": ket,
                      "status": r.status})

    def tambah_penerimaan(p, ket):
        hasil.append({"judul": f"{p.nomor_bukti} · Penerimaan", "sub": p.kegiatan.nama,
                      "url": reverse("penerimaan_detail", args=[p.pk]), "ket": ket,
                      "status": p.status})

    def tambah_pengeluaran(x, ket):
        hasil.append({"judul": f"{x.nomor_bukti} · Pengeluaran", "sub": x.kegiatan.nama,
                      "url": reverse("pengeluaran_detail", args=[x.pk]), "ket": ket,
                      "status": x.status})

    dasar = RAB.objects.select_related("kegiatan")
    if "periksa_rab" in izin:
        for r in dasar.filter(status__in=[S.DIAJUKAN, S.DIPERIKSA]).exclude(diajukan_oleh=user):
            tambah_rab(r, "Menunggu pemeriksaan Anda" if r.status == S.DIAJUKAN
                       else "Sedang Anda periksa")
    if "setujui_rab" in izin:
        qs = dasar.filter(status=S.MENUNGGU).exclude(diajukan_oleh=user).exclude(diperiksa_oleh=user)
        for r in qs:
            tambah_rab(r, "Menunggu persetujuan Anda")
    if "susun_rab" in izin:
        qs = dasar.filter(status__in=[S.DRAFT, S.DIREVISI], kegiatan__in=kegiatan_qs(user))
        for r in qs:
            tambah_rab(r, "Perlu diperbaiki dan diajukan ulang" if r.status == S.DIREVISI
                       else "Masih draft")

    pen = Penerimaan.objects.select_related("kegiatan")
    if "verifikasi_transaksi" in izin:
        for p in pen.filter(status=Penerimaan.Status.MENUNGGU).exclude(dibuat_oleh=user):
            tambah_penerimaan(p, "Menunggu verifikasi Anda")
    if "catat_penerimaan" in izin:
        qs = pen.filter(status__in=[Penerimaan.Status.DRAFT, Penerimaan.Status.DIKEMBALIKAN],
                        kegiatan__in=kegiatan_qs(user))
        for p in qs:
            tambah_penerimaan(p, "Dikembalikan, perlu diperbaiki"
                              if p.status == Penerimaan.Status.DIKEMBALIKAN else "Masih draft")

    kel = Pengeluaran.objects.select_related("kegiatan")
    K = Pengeluaran.Status
    if "setujui_pengeluaran" in izin:
        for x in kel.filter(status=K.MENUNGGU, kegiatan__ketua=user).exclude(dibuat_oleh=user):
            tambah_pengeluaran(x, "Menunggu persetujuan Anda sebagai Ketua Panitia")
    if "setujui_alokasi" in izin:
        for x in kel.filter(status=K.MENUNGGU_SETUJU).exclude(dibuat_oleh=user).exclude(
                diverifikasi_oleh=user):
            tambah_pengeluaran(x, "Melebihi anggaran/dana, menunggu persetujuan Anda")
    if "catat_pengeluaran" in izin:
        for x in kel.filter(status__in=[K.DRAFT, K.DIKEMBALIKAN], kegiatan__in=kegiatan_qs(user)):
            tambah_pengeluaran(x, "Dikembalikan, perlu diperbaiki"
                               if x.status == K.DIKEMBALIKAN else "Masih draft")

    def tambah_pencairan(c, ket):
        hasil.append({"judul": f"{c.nomor} · Pencairan", "sub": c.kegiatan.nama,
                      "url": reverse("pencairan_detail", args=[c.pk]), "ket": ket,
                      "status": c.status})

    pc = Pencairan.objects.select_related("kegiatan")
    if "setujui_pencairan" in izin:
        for c in pc.filter(status=Pencairan.Status.DIAJUKAN, kegiatan__ketua=user):
            tambah_pencairan(c, "Menunggu persetujuan Anda sebagai Ketua Panitia")
    if "cairkan_dana" in izin:
        for c in pc.filter(status=Pencairan.Status.DISETUJUI):
            tambah_pencairan(c, "Disetujui Ketua, menunggu Anda mencairkan")
    if "ajukan_pencairan" in izin:
        for c in pc.filter(status__in=[Pencairan.Status.DRAFT, Pencairan.Status.DIKEMBALIKAN],
                           dibuat_oleh=user):
            tambah_pencairan(c, "Dikembalikan, perlu diperbaiki"
                             if c.status == Pencairan.Status.DIKEMBALIKAN else "Masih draft")

    def tambah_um(x, ket):
        hasil.append({"judul": f"{x.nomor} · Uang muka", "sub": f"{x.kegiatan.nama} · {x.penerima_nama}",
                      "url": reverse("uang_muka_detail", args=[x.pk]), "ket": ket, "status": x.status})

    um = UangMuka.objects.select_related("kegiatan")
    if "setujui_pengeluaran" in izin:
        for x in um.filter(status=UangMuka.Status.DIAJUKAN, kegiatan__ketua=user):
            tambah_um(x, "Menunggu persetujuan Anda sebagai Ketua Panitia")
        for x in um.filter(status=UangMuka.Status.DILAPORKAN, kegiatan__ketua=user):
            tambah_um(x, "Laporan pertanggungjawaban menunggu persetujuan Anda")
    if "kelola_uang_muka" in izin:
        qs = um.filter(kegiatan__in=kegiatan_qs(user),
                       status__in=[UangMuka.Status.DISETUJUI, UangMuka.Status.DISERAHKAN,
                                   UangMuka.Status.DRAFT, UangMuka.Status.DIKEMBALIKAN],
                       dibuat_oleh=user)
        for x in qs:
            if x.status == UangMuka.Status.DISETUJUI:
                tambah_um(x, "Disetujui, silakan serahkan uang dan cetak kwitansi")
            elif x.status == UangMuka.Status.DISERAHKAN:
                tambah_um(x, "TERLAMBAT melapor sejak " + x.batas_lapor.strftime("%d-%m-%Y")
                          if x.terlambat else "Menunggu laporan pertanggungjawaban")
            else:
                tambah_um(x, "Dikembalikan, perlu diperbaiki" if x.status == UangMuka.Status.DIKEMBALIKAN
                          else "Masih draft")

    def tambah_lpj(x, ket):
        hasil.append({"judul": f"LPJ {x.kegiatan.kode}", "sub": x.kegiatan.nama,
                      "url": reverse("lpj_detail", args=[x.kegiatan_id]), "ket": ket,
                      "status": x.status})

    lp = LPJ.objects.select_related("kegiatan")
    if "periksa_lpj" in izin:
        for x in lp.filter(status=LPJ.Status.DIAJUKAN).exclude(dibuat_oleh=user).exclude(
                diajukan_oleh=user):
            tambah_lpj(x, "Menunggu pemeriksaan Anda")
    if "sahkan_lpj" in izin:
        for x in lp.filter(status=LPJ.Status.DIPERIKSA).exclude(dibuat_oleh=user).exclude(
                diajukan_oleh=user).exclude(diperiksa_oleh=user):
            tambah_lpj(x, "Menunggu pengesahan Anda")
    if "susun_lpj" in izin:
        for x in lp.filter(status__in=[LPJ.Status.DRAFT, LPJ.Status.DIKEMBALIKAN],
                           kegiatan__in=kegiatan_qs(user)):
            tambah_lpj(x, "LPJ dikembalikan, perlu diperbaiki"
                       if x.status == LPJ.Status.DIKEMBALIKAN else "LPJ masih draft")
    return hasil
