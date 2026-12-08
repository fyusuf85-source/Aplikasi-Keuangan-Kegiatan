"""Tutup buku per tahun anggaran: pemeriksaan kesiapan, penutupan, pembukaan kembali, rekap tahunan.

Selama buku suatu tahun ditutup, semua kegiatan pada tahun itu terkunci (lihat Kegiatan.terkunci):
tidak ada penerimaan, pengeluaran, pencairan, uang muka, RAB, LPJ, atau lampiran yang dapat berubah.
Kas/rekening dan transfer antar kas tidak terikat tahun, jadi tidak ikut dikunci.
"""
from django.db import transaction
from django.utils import timezone

from .alur import AlurError, beri_notifikasi
from .audit import catat
from .keuangan import ringkasan_kegiatan
from .models import (
    Kegiatan, Pencairan, Penerimaan, Pengeluaran, TutupBuku, UangMuka,
)
from .permissions import izin_user, penerima_izin

K = Kegiatan.Status


def daftar_tahun():
    """Semua tahun anggaran yang punya kegiatan, ditambah yang pernah ditutup. Terbaru dulu."""
    tahun = set(Kegiatan.objects.values_list("tahun_anggaran", flat=True))
    tahun |= set(TutupBuku.objects.values_list("tahun", flat=True))
    return sorted(tahun, reverse=True)


def status_tahun(tahun):
    return TutupBuku.objects.filter(tahun=tahun).first()


def _contoh(qs, atribut="nomor", batas=4):
    nomor = list(qs.values_list(atribut, flat=True)[: batas + 1])
    teks = ", ".join(nomor[:batas])
    return teks + (", dll." if len(nomor) > batas else "")


def periksa_penutupan(tahun):
    """Mengembalikan {masalah, peringatan, kegiatan}. Penutupan hanya boleh bila masalah kosong."""
    ks = Kegiatan.objects.filter(tahun_anggaran=tahun)
    masalah, peringatan = [], []
    if not ks.exists():
        masalah.append(f"Tidak ada kegiatan pada tahun anggaran {tahun}.")
    for k in ks.filter(status=K.AKTIF).order_by("kode"):
        masalah.append(f"{k.kode} {k.nama}: kegiatan belum selesai.")
    for k in ks.filter(status__in=[K.MENUNGGU_LPJ, K.LPJ_DIPERIKSA]).order_by("kode"):
        masalah.append(f"{k.kode} {k.nama}: LPJ belum disahkan.")

    cek = [
        (Pencairan.objects.filter(kegiatan__tahun_anggaran=tahun,
                                  status__in=[Pencairan.Status.DIAJUKAN, Pencairan.Status.DISETUJUI]),
         "permintaan pencairan dana masih diproses"),
        (UangMuka.objects.filter(kegiatan__tahun_anggaran=tahun,
                                 status__in=[UangMuka.Status.DIAJUKAN, UangMuka.Status.DISETUJUI,
                                             UangMuka.Status.DISERAHKAN, UangMuka.Status.DILAPORKAN]),
         "uang muka belum selesai dipertanggungjawabkan"),
        (Pengeluaran.objects.filter(kegiatan__tahun_anggaran=tahun,
                                    status__in=[Pengeluaran.Status.MENUNGGU, Pengeluaran.Status.MENUNGGU_SETUJU]),
         "pengeluaran masih menunggu persetujuan"),
        (Penerimaan.objects.filter(kegiatan__tahun_anggaran=tahun, status=Penerimaan.Status.MENUNGGU),
         "penerimaan masih menunggu verifikasi"),
    ]
    for qs, teks in cek:
        n = qs.count()
        if n:
            masalah.append(f"{n} {teks} ({_contoh(qs)}).")

    draft = ks.filter(status=K.DRAFT).count()
    if draft:
        peringatan.append(
            f"{draft} kegiatan masih berstatus draft dan akan ikut terkunci apa adanya. "
            "Jika tidak jadi dilaksanakan, tidak perlu diapa-apakan.")
    return {"masalah": masalah, "peringatan": peringatan,
            "kegiatan": list(ks.select_related("ketua").order_by("kode"))}


def rekap_tahun(tahun):
    """Baris rekap per kegiatan + total. Angka: anggaran RAB berlaku, dana diterima, realisasi, saldo dana."""
    baris, tot = [], {"anggaran": 0, "diterima": 0, "realisasi": 0, "saldo": 0}
    for k in Kegiatan.objects.filter(tahun_anggaran=tahun).select_related("ketua").order_by("kode"):
        r = ringkasan_kegiatan(k)
        a, d, real, saldo = r["tot"]["anggaran"], r["diterima"], r["tot"]["realisasi"], r["saldo_dana"]
        baris.append({"k": k, "anggaran": a, "diterima": d, "realisasi": real, "saldo": saldo})
        tot["anggaran"] += a
        tot["diterima"] += d
        tot["realisasi"] += real
        tot["saldo"] += saldo
    return baris, tot


def _beritahu(tahun, pesan, pelaku):
    from django.urls import reverse
    penerima = list(penerima_izin("lihat_tutup_buku")) + list(penerima_izin("tutup_buku"))
    beri_notifikasi(penerima, pesan, reverse("tutup_buku_detail", args=[tahun]), kecuali=pelaku)


def tutup_buku(tahun, user, catatan="", request=None):
    if "tutup_buku" not in izin_user(user):
        raise AlurError("Anda tidak berwenang menutup buku.")
    with transaction.atomic():
        tb, _ = TutupBuku.objects.select_for_update().get_or_create(tahun=tahun, defaults={"aktif": False})
        if tb.aktif:
            raise AlurError(f"Buku tahun {tahun} sudah ditutup.")
        hasil = periksa_penutupan(tahun)
        if hasil["masalah"]:
            raise AlurError("Buku belum bisa ditutup: masih ada yang belum selesai. Periksa daftar di halaman ini.")
        tb.aktif = True
        tb.catatan = (catatan or "")[:250]
        tb.ditutup_oleh = user
        tb.ditutup_pada = timezone.now()
        tb.save()
        catat(request, "tutup_buku", "TutupBuku", tb.pk, None, None,
              keterangan=f"Tahun anggaran {tahun} ditutup", user=user)
    _beritahu(tahun, f"Buku tahun anggaran {tahun} telah ditutup oleh {user.nama_tampil}.", user)
    return tb


def buka_kembali(tahun, user, alasan, request=None):
    if "tutup_buku" not in izin_user(user):
        raise AlurError("Anda tidak berwenang membuka kembali buku.")
    alasan = (alasan or "").strip()
    if not alasan:
        raise AlurError("Alasan membuka kembali buku wajib diisi.")
    with transaction.atomic():
        tb = TutupBuku.objects.select_for_update().filter(tahun=tahun).first()
        if tb is None or not tb.aktif:
            raise AlurError(f"Buku tahun {tahun} tidak sedang ditutup.")
        tb.aktif = False
        tb.dibuka_oleh = user
        tb.dibuka_pada = timezone.now()
        tb.alasan_buka = alasan[:250]
        tb.jumlah_buka += 1
        tb.save()
        catat(request, "buka_buku", "TutupBuku", tb.pk, None, None,
              keterangan=f"Tahun anggaran {tahun} dibuka kembali: {alasan[:200]}", user=user)
    _beritahu(tahun, f"Buku tahun anggaran {tahun} DIBUKA KEMBALI oleh {user.nama_tampil}: {alasan[:150]}", user)
    return tb


def dokumen_rekap(tahun):
    """Dokumen PDF rekap tahunan (format ke_pdf_dokumen)."""
    baris, tot = rekap_tahun(tahun)
    tb = status_tahun(tahun)
    ditutup = bool(tb and tb.aktif)
    bagian = [
        {"jenis": "kv", "judul": "1. Ringkasan", "baris": [
            ("Tahun anggaran", str(tahun)),
            ("Jumlah kegiatan", str(len(baris))),
            ("Status buku", "DITUTUP" if ditutup else "Belum ditutup"),
            ("Ditutup oleh", (tb.ditutup_oleh.nama_tampil if tb and tb.ditutup_oleh_id else "-")),
            ("Tanggal penutupan",
             timezone.localtime(tb.ditutup_pada).strftime("%d-%m-%Y") if ditutup and tb.ditutup_pada else "-"),
        ]},
        {"jenis": "tabel", "judul": "2. Rekapitulasi per Kegiatan",
         "kolom": [("Kode", "teks"), ("Kegiatan", "teks"), ("Status", "teks"), ("Anggaran RAB", "rp"),
                   ("Dana diterima", "rp"), ("Realisasi", "rp"), ("Saldo dana", "rp")],
         "baris": [[b["k"].kode, b["k"].nama, b["k"].get_status_display(), b["anggaran"],
                    b["diterima"], b["realisasi"], b["saldo"]] for b in baris],
         "total": ["", "TOTAL", "", tot["anggaran"], tot["diterima"], tot["realisasi"], tot["saldo"]]},
    ]
    if tb and tb.catatan:
        bagian.append({"jenis": "teks", "judul": "Catatan penutupan", "isi": tb.catatan})
    ttd = [{"peran": "Dibuat oleh Bagian Keuangan", "nama": "", "tanggal": None},
           {"peran": "Pimpinan", "nama": tb.ditutup_oleh.nama_tampil if ditutup and tb.ditutup_oleh_id else "",
            "tanggal": timezone.localtime(tb.ditutup_pada).date() if ditutup and tb.ditutup_pada else None}]
    return {"judul": "Rekapitulasi Keuangan Tahun Anggaran", "subjudul": f"Tahun anggaran {tahun}",
            "peringatan": "" if ditutup else "BELUM DITUTUP - angka dapat berubah",
            "bagian": bagian, "ttd": ttd, "judul_ttd": "Pengesahan"}
