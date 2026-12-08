"""Alur pencairan dana bertahap: Bendahara Kegiatan ajukan -> Ketua Panitia setujui
-> Bagian Keuangan (bendahara pesantren) cairkan."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .alur import AlurError, beri_notifikasi, boleh_akses
from .alur_dana import rp
from .audit import catat, snapshot
from .keuangan import rab_berlaku, ringkas_sumber
from .models import KasRekening, Kegiatan, KegiatanPanitia, Pencairan, RiwayatPersetujuan
from .permissions import izin_user, penerima_izin

S = Pencairan.Status

ATURAN = {
    "ajukan": {"dari": (S.DRAFT, S.DIKEMBALIKAN), "izin": "ajukan_pencairan", "wajib": False,
               "label": "Ajukan ke Ketua Panitia", "gaya": "success"},
    "setujui": {"dari": (S.DIAJUKAN,), "izin": "setujui_pencairan", "wajib": False,
                "label": "Setujui, teruskan ke Bagian Keuangan", "gaya": "success"},
    "kembalikan_ketua": {"dari": (S.DIAJUKAN,), "izin": "setujui_pencairan", "wajib": True,
                         "label": "Kembalikan ke Bendahara", "gaya": "warning"},
    "cairkan": {"dari": (S.DISETUJUI,), "izin": "cairkan_dana", "wajib": False,
                "label": "Cairkan dana", "gaya": "success"},
    "kembalikan_keuangan": {"dari": (S.DISETUJUI,), "izin": "cairkan_dana", "wajib": True,
                            "label": "Kembalikan ke Bendahara", "gaya": "warning"},
}


def adalah_bendahara(user, kegiatan):
    return KegiatanPanitia.objects.filter(kegiatan=kegiatan, pengguna=user, bendahara=True).exists()


def boleh_ajukan_di(user, kegiatan):
    """Hanya anggota panitia yang ditunjuk sebagai Bendahara Kegiatan."""
    return adalah_bendahara(user, kegiatan)


def total_aktif(kegiatan, kecuali_pk=None):
    """Total pencairan yang sudah cair + sedang diproses (diajukan/disetujui)."""
    from django.db.models import Sum
    qs = Pencairan.objects.filter(
        kegiatan=kegiatan, status__in=[S.DIAJUKAN, S.DISETUJUI, S.DICAIRKAN])
    if kecuali_pk:
        qs = qs.exclude(pk=kecuali_pk)
    return qs.aggregate(t=Sum("nominal"))["t"] or 0


def masalah_pengajuan(c):
    """Daftar alasan permintaan pencairan belum boleh diajukan."""
    k = c.kegiatan
    masalah = []
    if k.status != Kegiatan.Status.AKTIF:
        masalah.append("Pencairan hanya untuk kegiatan yang berstatus Aktif.")
    rab = rab_berlaku(k)
    if not rab:
        masalah.append("RAB kegiatan belum disetujui Pimpinan.")
        return masalah
    if c.nominal <= 0:
        masalah.append("Nominal harus lebih dari nol.")
    if len((c.keperluan or "").strip()) < 5:
        masalah.append("Keperluan/rencana penggunaan dana belum diisi.")
    sudah = total_aktif(k, c.pk)
    if sudah + c.nominal > rab.total:
        masalah.append(
            f"Total pencairan ({rp(sudah + c.nominal)}) melebihi RAB yang berlaku ({rp(rab.total)}). "
            f"Sisa yang boleh dicairkan: {rp(max(rab.total - sudah, 0))}.")
    diterima = sum(ringkas_sumber(ks)["diterima"] for ks in k.sumber_dana_list.all())
    if sudah + c.nominal > diterima:
        masalah.append(
            f"Total pencairan ({rp(sudah + c.nominal)}) melebihi dana yang sudah diterima dan "
            f"diverifikasi ({rp(diterima)}). Catat dan verifikasi penerimaan terlebih dahulu.")
    return masalah


def aksi_tersedia(c, user):
    izin = izin_user(user)
    k = c.kegiatan
    hasil = []
    if k.terkunci:
        return hasil
    for kode, a in ATURAN.items():
        if c.status not in a["dari"] or a["izin"] not in izin:
            continue
        if kode == "ajukan" and not boleh_ajukan_di(user, k):
            continue
        if kode in ("setujui", "kembalikan_ketua") and (user.pk != k.ketua_id or user.pk == c.diajukan_oleh_id):
            continue
        if kode in ("cairkan", "kembalikan_keuangan") and user.pk in (
                c.dibuat_oleh_id, c.diajukan_oleh_id, c.disetujui_oleh_id):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"], "wajib": a["wajib"]})
    return hasil


def buat_pencairan(kegiatan, user, nominal, keperluan, tanggal_dibutuhkan):
    if "ajukan_pencairan" not in izin_user(user):
        raise AlurError("Anda tidak berwenang membuat permintaan pencairan.")
    if not boleh_ajukan_di(user, kegiatan):
        raise AlurError("Hanya Bendahara Kegiatan yang boleh membuat permintaan pencairan.")
    if kegiatan.terkunci:
        raise AlurError("Kegiatan sudah selesai dan terkunci.")
    c = Pencairan.objects.create(
        kegiatan=kegiatan, nominal=nominal, keperluan=keperluan,
        tanggal_dibutuhkan=tanggal_dibutuhkan, dibuat_oleh=user)
    catat(None, "tambah", "Pencairan", c.pk, None, snapshot(c), keterangan=c.nomor, user=user)
    return c


def jalankan_aksi_pencairan(pk, aksi, user, alasan="", request=None, kas=None, tanggal_cair=None,
                            catatan=""):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        c = Pencairan.objects.select_for_update().select_related(
            "kegiatan", "kegiatan__ketua", "dibuat_oleh").get(pk=pk)
        k = c.kegiatan
        if c.status not in a["dari"]:
            raise AlurError("Status permintaan sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if a["izin"] not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if k.terkunci:
            raise AlurError("Kegiatan sudah selesai dan terkunci.")
        if aksi == "ajukan":
            if not boleh_ajukan_di(user, k):
                raise AlurError("Hanya Bendahara Kegiatan yang boleh mengajukan pencairan.")
        if aksi in ("setujui", "kembalikan_ketua"):
            if user.pk != k.ketua_id:
                raise AlurError("Hanya Ketua Panitia kegiatan ini yang dapat menyetujui pencairan.")
            if user.pk == c.diajukan_oleh_id:
                raise AlurError("Demi pemisahan tugas, Anda tidak dapat menyetujui permintaan yang Anda ajukan sendiri.")
        if aksi in ("cairkan", "kembalikan_keuangan") and user.pk in (
                c.dibuat_oleh_id, c.diajukan_oleh_id, c.disetujui_oleh_id):
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat memproses permintaan yang Anda buat atau setujui.")
        if a["wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum, lama, now = snapshot(c), c.status, timezone.now()
        if aksi in ("ajukan", "setujui", "cairkan"):
            masalah = masalah_pengajuan(c)
            if masalah:
                raise AlurError(" ".join(f"({i}) {m}" for i, m in enumerate(masalah, 1)))

        if aksi == "ajukan":
            c.status, c.diajukan_oleh, c.diajukan_pada, c.alasan = S.DIAJUKAN, user, now, ""
        elif aksi == "setujui":
            c.status, c.disetujui_oleh, c.disetujui_pada = S.DISETUJUI, user, now
        elif aksi.startswith("kembalikan"):
            c.status, c.alasan = S.DIKEMBALIKAN, alasan
            c.diajukan_oleh = c.diajukan_pada = c.disetujui_oleh = c.disetujui_pada = None
        elif aksi == "cairkan":
            if not isinstance(kas, KasRekening) or not kas.aktif:
                raise AlurError("Pilih kas/rekening sumber pencairan yang aktif.")
            c.status, c.dicairkan_oleh, c.dicairkan_pada = S.DICAIRKAN, user, now
            c.kas, c.tanggal_cair = kas, tanggal_cair or timezone.localdate()
            c.catatan_cair = (catatan or "").strip()[:250]
        c.save()
        RiwayatPersetujuan.objects.create(
            jenis_objek="pencairan", objek_id=c.pk, kegiatan=k, keterangan_objek=c.nomor,
            aksi=aksi, status_sebelum=lama, status_sesudah=c.status, alasan=alasan,
            pengguna=user, nama_pengguna=user.username)
        catat(request, f"pencairan_{aksi}", "Pencairan", c.pk, sebelum, snapshot(c),
              keterangan=f"{c.nomor} {rp(c.nominal)}" + (f" - {alasan}" if alasan else ""), user=user)

        tautan = reverse("pencairan_detail", args=[c.pk])
        nama = f"Pencairan {c.nomor} ({k.nama}, {rp(c.nominal)})"
        if aksi == "ajukan":
            beri_notifikasi([k.ketua], f"{nama}: menunggu persetujuan Ketua.", tautan, user)
        elif aksi == "setujui":
            beri_notifikasi(penerima_izin("cairkan_dana"), f"{nama}: disetujui Ketua, menunggu pencairan.", tautan, user)
            beri_notifikasi([c.dibuat_oleh], f"{nama}: disetujui Ketua, diteruskan ke Bagian Keuangan.", tautan, user)
        elif aksi.startswith("kembalikan"):
            beri_notifikasi([c.dibuat_oleh], f"{nama}: dikembalikan. {alasan}", tautan, user)
        else:
            beri_notifikasi([c.dibuat_oleh, k.ketua], f"{nama}: DICAIRKAN.", tautan, user)
    return c
