"""Mengirim pengingat otomatis (notifikasi di dalam aplikasi). Aman dijalankan berulang:
satu pengingat yang sama hanya dikirim sekali per hari per orang.

Dijalankan tiap pagi oleh jadwal server (cron). Di komputer sendiri bisa dijalankan manual:
    python manage.py kirim_pengingat
"""
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.urls import reverse
from django.utils import timezone

from core.ekspor import rupiah
from core.models import Kegiatan, Notifikasi, UangMuka
from core.permissions import penerima_izin

HARI_PERINGATAN_UANG_MUKA = 2   # mulai diingatkan 2 hari sebelum batas lapor
HARI_TENGGANG_LPJ = 3           # LPJ diingatkan jika kegiatan sudah selesai lebih dari 3 hari


def _tgl(d):
    return d.strftime("%d-%m-%Y")


def _penanggung_jawab(k):
    """Ketua panitia dan semua bendahara kegiatan (aktif)."""
    orang = [k.ketua]
    orang += [a.pengguna for a in k.panitia.select_related("pengguna").filter(bendahara=True)]
    return [u for u in orang if u and u.is_active]


def kirim_pengingat(hari_ini=None):
    """Mengembalikan jumlah notifikasi yang dikirim."""
    hari_ini = hari_ini or timezone.localdate()
    awal_hari = timezone.make_aware(datetime.combine(hari_ini, time.min))
    terkirim = 0

    def kirim(penerima, pesan, tautan):
        nonlocal terkirim
        sudah = set()
        for u in penerima:
            if u.pk in sudah:
                continue
            sudah.add(u.pk)
            if Notifikasi.objects.filter(pengguna=u, tautan=tautan, pesan__startswith="Pengingat:",
                                         waktu__gte=awal_hari).exists():
                continue
            Notifikasi.objects.create(pengguna=u, pesan=pesan[:300], tautan=tautan)
            terkirim += 1

    # 1. Uang muka sudah diserahkan tetapi belum dilaporkan
    batas = hari_ini + timedelta(days=HARI_PERINGATAN_UANG_MUKA)
    qs = (UangMuka.objects.select_related("kegiatan", "kegiatan__ketua")
          .filter(status=UangMuka.Status.DISERAHKAN, batas_lapor__isnull=False, batas_lapor__lte=batas))
    for u in qs:
        selisih = (u.batas_lapor - hari_ini).days
        if selisih < 0:
            kondisi = f"TERLAMBAT {-selisih} hari (batas {_tgl(u.batas_lapor)})"
        elif selisih == 0:
            kondisi = "batas lapor HARI INI"
        else:
            kondisi = f"batas lapor {_tgl(u.batas_lapor)} ({selisih} hari lagi)"
        pesan = (f"Pengingat: uang muka {u.nomor} atas nama {u.penerima_nama} "
                 f"({rupiah(u.nominal)}) belum dilaporkan, {kondisi}.")
        penerima = _penanggung_jawab(u.kegiatan)
        if selisih < 0:
            penerima += list(penerima_izin("cairkan_dana"))
        kirim(penerima, pesan, reverse("uang_muka_detail", args=[u.pk]))

    # 2. Kegiatan sudah selesai tetapi LPJ belum dibuat/diajukan
    batas_selesai = hari_ini - timedelta(days=HARI_TENGGANG_LPJ)
    qs = (Kegiatan.objects.select_related("ketua")
          .filter(status=Kegiatan.Status.AKTIF, tanggal_selesai__lt=batas_selesai))
    for k in qs:
        lewat = (hari_ini - k.tanggal_selesai).days
        pesan = (f"Pengingat: kegiatan {k.nama} sudah selesai {lewat} hari lalu "
                 f"({_tgl(k.tanggal_selesai)}). Segera susun dan ajukan LPJ.")
        kirim(_penanggung_jawab(k), pesan, reverse("lpj_detail", args=[k.pk]))

    return terkirim


class Command(BaseCommand):
    help = "Kirim pengingat otomatis: batas lapor uang muka dan LPJ yang belum diajukan."

    def handle(self, *args, **opsi):
        n = kirim_pengingat()
        self.stdout.write(f"Pengingat terkirim: {n}")
