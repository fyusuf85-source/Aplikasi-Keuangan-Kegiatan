"""Alur uang muka (panjar): Bendahara Kegiatan ajukan -> Ketua Panitia setujui -> bendahara serahkan
(kwitansi ditandatangani penerima) -> belanja dicatat sebagai pengeluaran bertaut -> bendahara laporkan
-> Ketua Panitia setujui laporan -> selesai."""
from datetime import timedelta

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .alur import AlurError, beri_notifikasi, boleh_akses
from .alur_dana import rp
from .alur_pencairan import adalah_bendahara
from .audit import catat, snapshot
from .keuangan import dana_cair, hitung_dipakai, rab_berlaku
from .models import Kegiatan, Pengeluaran, RiwayatPersetujuan, UangMuka
from .permissions import izin_user

S = UangMuka.Status
PS = Pengeluaran.Status

ATURAN = {
    "ajukan": {"dari": (S.DRAFT, S.DIKEMBALIKAN), "izin": "kelola_uang_muka", "wajib": False,
               "label": "Ajukan ke Ketua Panitia", "gaya": "success"},
    "setujui": {"dari": (S.DIAJUKAN,), "izin": "setujui_pengeluaran", "wajib": False,
                "label": "Setujui uang muka", "gaya": "success"},
    "kembalikan": {"dari": (S.DIAJUKAN,), "izin": "setujui_pengeluaran", "wajib": True,
                   "label": "Kembalikan ke Bendahara", "gaya": "warning"},
    "serahkan": {"dari": (S.DISETUJUI,), "izin": "kelola_uang_muka", "wajib": False,
                 "label": "Catat uang sudah diserahkan", "gaya": "success"},
    "laporkan": {"dari": (S.DISERAHKAN,), "izin": "kelola_uang_muka", "wajib": False,
                 "label": "Laporkan pertanggungjawaban", "gaya": "success"},
    "setujui_laporan": {"dari": (S.DILAPORKAN,), "izin": "setujui_pengeluaran", "wajib": False,
                        "label": "Setujui laporan (selesai)", "gaya": "success"},
    "kembalikan_laporan": {"dari": (S.DILAPORKAN,), "izin": "setujui_pengeluaran", "wajib": True,
                           "label": "Kembalikan laporan", "gaya": "warning"},
}
AKSI_KETUA = ("setujui", "kembalikan", "setujui_laporan", "kembalikan_laporan")
AKSI_BENDAHARA = ("ajukan", "serahkan", "laporkan")
STATUS_BERJALAN = (S.DIAJUKAN, S.DISETUJUI, S.DISERAHKAN, S.DILAPORKAN)


def ringkasan_belanja(um):
    """(jumlah transaksi, total terverifikasi, ada_yang_belum_final)"""
    qs = um.pengeluaran_list.all()
    ok = [x for x in qs if x.status == PS.TERVERIFIKASI]
    belum = [x for x in qs if x.status in (PS.DRAFT, PS.MENUNGGU, PS.MENUNGGU_SETUJU, PS.DIKEMBALIKAN)]
    return len(ok), sum(x.nominal for x in ok), len(belum)


def masalah_pengajuan(um):
    k = um.kegiatan
    masalah = []
    if k.status != Kegiatan.Status.AKTIF:
        masalah.append("Uang muka hanya untuk kegiatan yang berstatus Aktif.")
    if not rab_berlaku(k):
        masalah.append("RAB kegiatan belum disetujui Pimpinan.")
    if um.nominal <= 0:
        masalah.append("Nominal harus lebih dari nol.")
    if len((um.penerima_nama or "").strip()) < 3:
        masalah.append("Nama penerima uang muka belum diisi.")
    if len((um.keperluan or "").strip()) < 5:
        masalah.append("Keperluan uang muka belum diisi.")
    dc = dana_cair(k)
    sisa = dc["cair"] - hitung_dipakai(k)
    if um.status in (S.DRAFT, S.DIKEMBALIKAN, S.DIAJUKAN, S.DISETUJUI) and um.nominal > sisa:
        masalah.append(f"Uang muka {rp(um.nominal)} melebihi sisa dana yang sudah dicairkan "
                       f"({rp(max(sisa, 0))}). Ajukan pencairan dana terlebih dahulu.")
    telat = UangMuka.objects.filter(
        penerima_nama__iexact=um.penerima_nama.strip(), status=S.DISERAHKAN,
        batas_lapor__lt=timezone.localdate()).exclude(pk=um.pk)
    if telat.exists():
        masalah.append(f"{um.penerima_nama} masih punya uang muka lewat batas waktu yang belum "
                       f"dilaporkan ({telat.first().nomor}). Selesaikan dulu laporan tersebut.")
    return masalah


def aksi_tersedia(um, user):
    izin = izin_user(user)
    k = um.kegiatan
    if k.terkunci:
        return []
    hasil = []
    for kode, a in ATURAN.items():
        if um.status not in a["dari"] or a["izin"] not in izin:
            continue
        if kode in AKSI_BENDAHARA and not (boleh_akses(user, k) and adalah_bendahara(user, k)):
            continue
        if kode in AKSI_KETUA and (user.pk != k.ketua_id or user.pk in (um.dibuat_oleh_id, um.diajukan_oleh_id)):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"], "wajib": a["wajib"]})
    return hasil


def buat_uang_muka(kegiatan, user, penerima_nama, penerima_keterangan, nominal, keperluan):
    if "kelola_uang_muka" not in izin_user(user):
        raise AlurError("Anda tidak berwenang membuat uang muka.")
    if not adalah_bendahara(user, kegiatan):
        raise AlurError("Hanya Bendahara Kegiatan yang boleh membuat uang muka.")
    if kegiatan.terkunci:
        raise AlurError("Kegiatan sudah selesai dan terkunci.")
    um = UangMuka.objects.create(
        kegiatan=kegiatan, penerima_nama=penerima_nama.strip(),
        penerima_keterangan=(penerima_keterangan or "").strip(), nominal=nominal,
        keperluan=keperluan, dibuat_oleh=user)
    catat(None, "tambah", "UangMuka", um.pk, None, snapshot(um), keterangan=um.nomor, user=user)
    return um


def jalankan_aksi_uang_muka(pk, aksi, user, alasan="", request=None, tanggal=None,
                            konfirmasi=False, catatan=""):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        um = UangMuka.objects.select_for_update().select_related("kegiatan", "kegiatan__ketua").get(pk=pk)
        k = um.kegiatan
        if um.status not in a["dari"]:
            raise AlurError("Status uang muka sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if a["izin"] not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if k.terkunci:
            raise AlurError("Kegiatan sudah selesai dan terkunci.")
        if aksi in AKSI_BENDAHARA and not (boleh_akses(user, k) and adalah_bendahara(user, k)):
            raise AlurError("Tindakan ini hanya untuk Bendahara Kegiatan.")
        if aksi in AKSI_KETUA:
            if user.pk != k.ketua_id:
                raise AlurError("Hanya Ketua Panitia kegiatan ini yang dapat menyetujui.")
            if user.pk in (um.dibuat_oleh_id, um.diajukan_oleh_id):
                raise AlurError("Demi pemisahan tugas, Anda tidak dapat menyetujui yang Anda ajukan sendiri.")
        if a["wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum, lama, now = snapshot(um), um.status, timezone.now()
        hari_ini = timezone.localdate()
        if aksi in ("ajukan", "setujui", "serahkan"):
            masalah = masalah_pengajuan(um)
            if masalah:
                raise AlurError(" ".join(f"({i}) {m}" for i, m in enumerate(masalah, 1)))

        if aksi == "ajukan":
            um.status, um.diajukan_oleh, um.diajukan_pada, um.alasan = S.DIAJUKAN, user, now, ""
        elif aksi == "setujui":
            um.status, um.disetujui_oleh, um.disetujui_pada = S.DISETUJUI, user, now
        elif aksi == "kembalikan":
            um.status, um.alasan = S.DIKEMBALIKAN, alasan
            um.diajukan_oleh = um.diajukan_pada = um.disetujui_oleh = um.disetujui_pada = None
        elif aksi == "serahkan":
            um.status, um.diserahkan_pada = S.DISERAHKAN, now
            um.tanggal_serah = tanggal or hari_ini
            um.batas_lapor = um.tanggal_serah + timedelta(days=UangMuka.HARI_BATAS_LAPOR)
        elif aksi == "laporkan":
            n_ok, total, n_belum = ringkasan_belanja(um)
            if n_belum:
                raise AlurError(f"Masih ada {n_belum} pengeluaran bertaut uang muka ini yang belum "
                                "disetujui Ketua. Selesaikan atau hapus draft terlebih dahulu.")
            selisih = um.nominal - total
            if selisih != 0 and not konfirmasi:
                raise AlurError(
                    (f"Ada sisa uang muka {rp(selisih)}. Centang konfirmasi bahwa sisa sudah "
                     "dikembalikan kepada Bendahara Kegiatan.") if selisih > 0 else
                    (f"Belanja melebihi uang muka sebesar {rp(-selisih)}. Centang konfirmasi bahwa "
                     "kekurangan sudah dibayarkan kepada penerima."))
            um.realisasi = total
            um.sisa_dikembalikan = max(selisih, 0)
            um.kekurangan_dibayar = max(-selisih, 0)
            um.tanggal_penyelesaian = tanggal or hari_ini
            um.catatan_laporan = (catatan or "").strip()[:250]
            um.status, um.dilaporkan_pada = S.DILAPORKAN, now
        elif aksi == "setujui_laporan":
            um.status, um.selesai_oleh, um.selesai_pada = S.SELESAI, user, now
        elif aksi == "kembalikan_laporan":
            um.status, um.alasan = S.DISERAHKAN, alasan
            um.dilaporkan_pada = None
        um.save()
        RiwayatPersetujuan.objects.create(
            jenis_objek="uang_muka", objek_id=um.pk, kegiatan=k, keterangan_objek=um.nomor,
            aksi=aksi, status_sebelum=lama, status_sesudah=um.status, alasan=alasan,
            pengguna=user, nama_pengguna=user.username)
        catat(request, f"uang_muka_{aksi}", "UangMuka", um.pk, sebelum, snapshot(um),
              keterangan=f"{um.nomor} {rp(um.nominal)}" + (f" - {alasan}" if alasan else ""), user=user)

        tautan = reverse("uang_muka_detail", args=[um.pk])
        nama = f"Uang muka {um.nomor} ({um.penerima_nama}, {rp(um.nominal)})"
        if aksi == "ajukan":
            beri_notifikasi([k.ketua], f"{nama}: menunggu persetujuan Ketua.", tautan, user)
        elif aksi in ("kembalikan", "kembalikan_laporan"):
            beri_notifikasi([um.dibuat_oleh], f"{nama}: dikembalikan. {alasan}", tautan, user)
        elif aksi == "setujui":
            beri_notifikasi([um.dibuat_oleh], f"{nama}: disetujui, silakan serahkan dan cetak kwitansi.", tautan, user)
        elif aksi == "laporkan":
            beri_notifikasi([k.ketua], f"{nama}: laporan pertanggungjawaban menunggu persetujuan.", tautan, user)
        elif aksi == "setujui_laporan":
            beri_notifikasi([um.dibuat_oleh], f"{nama}: laporan disetujui, SELESAI.", tautan, user)
    return um
