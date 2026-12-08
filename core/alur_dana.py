"""Aturan pendanaan kegiatan, penerimaan dana, transfer antar kas, dan rekonsiliasi."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .alur import AlurError, beri_notifikasi, boleh_akses
from .audit import catat, snapshot
from .berkas import hapus_dokumen
from .keuangan import saldo_kas, saldo_sumber
from .models import (
    Dokumen, Kegiatan, KasRekening, KegiatanSumberDana, Penerimaan, Rekonsiliasi,
    RiwayatPersetujuan, SumberDana, TransferInternal,
)
from .permissions import izin_user, penerima_izin

P = Penerimaan.Status


def rp(n):
    return "Rp" + f"{n:,}".replace(",", ".")


# ------------------------------------------------- Sumber dana per kegiatan

def _periksa_kelola_kegiatan(user, kegiatan):
    if "kelola_kegiatan" not in izin_user(user):
        raise AlurError("Anda tidak berwenang mengelola pendanaan kegiatan.")
    if not boleh_akses(user, kegiatan):
        raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
    if kegiatan.terkunci:
        raise AlurError("Kegiatan sudah selesai dan terkunci.")


def pasang_sumber(kegiatan, user, sumber_dana, rencana_nominal, request=None):
    _periksa_kelola_kegiatan(user, kegiatan)
    if not sumber_dana.aktif:
        raise AlurError("Sumber dana tidak aktif.")
    if rencana_nominal < 0:
        raise AlurError("Rencana nominal tidak boleh negatif.")
    with transaction.atomic():
        if KegiatanSumberDana.objects.filter(kegiatan=kegiatan, sumber_dana=sumber_dana).exists():
            raise AlurError("Sumber dana ini sudah dipasang pada kegiatan.")
        ks = KegiatanSumberDana.objects.create(
            kegiatan=kegiatan, sumber_dana=sumber_dana, rencana_nominal=rencana_nominal,
            jenis_penggunaan=sumber_dana.jenis_penggunaan)
        ks.kategori_diizinkan.set(sumber_dana.kategori_diizinkan.all())
        catat(request, "pasang_sumber_dana", "Sumber dana kegiatan", ks.pk, None,
              snapshot(ks), keterangan=str(ks), user=user)
    return ks


def ubah_rencana(ks_pk, user, rencana_nominal, request=None):
    with transaction.atomic():
        ks = KegiatanSumberDana.objects.select_for_update().select_related(
            "kegiatan", "sumber_dana").get(pk=ks_pk)
        _periksa_kelola_kegiatan(user, ks.kegiatan)
        if rencana_nominal < 0:
            raise AlurError("Rencana nominal tidak boleh negatif.")
        sebelum = snapshot(ks)
        ks.rencana_nominal = rencana_nominal
        ks.save()
        catat(request, "ubah_rencana_sumber", "Sumber dana kegiatan", ks.pk, sebelum,
              snapshot(ks), keterangan=str(ks), user=user)
    return ks


def lepas_sumber(ks_pk, user, request=None):
    with transaction.atomic():
        ks = KegiatanSumberDana.objects.select_for_update().select_related(
            "kegiatan", "sumber_dana").get(pk=ks_pk)
        _periksa_kelola_kegiatan(user, ks.kegiatan)
        if ks.penerimaan_list.exists() or ks.alokasi_pengeluaran.exists():
            raise AlurError(
                "Sumber dana ini sudah memiliki catatan penerimaan atau pengeluaran "
                "sehingga tidak dapat dilepas.")
        sebelum, nama = snapshot(ks), str(ks)
        ks.delete()
        catat(request, "lepas_sumber_dana", "Sumber dana kegiatan", ks_pk, sebelum, None,
              keterangan=nama, user=user)


# ----------------------------------------------------------------- Penerimaan

ATURAN = {
    "ajukan": {"dari": (P.DRAFT, P.DIKEMBALIKAN), "izin": "catat_penerimaan",
               "ke": P.MENUNGGU, "wajib": False,
               "label": "Ajukan untuk diverifikasi", "gaya": "success"},
    "verifikasi": {"dari": (P.MENUNGGU,), "izin": "verifikasi_transaksi",
                   "ke": P.TERVERIFIKASI, "wajib": False,
                   "label": "Verifikasi", "gaya": "success"},
    "kembalikan": {"dari": (P.MENUNGGU,), "izin": "verifikasi_transaksi",
                   "ke": P.DIKEMBALIKAN, "wajib": True,
                   "label": "Kembalikan untuk diperbaiki", "gaya": "warning"},
    "batalkan": {"dari": (P.TERVERIFIKASI,), "izin": "verifikasi_transaksi",
                 "ke": P.DIBATALKAN, "wajib": True,
                 "label": "Batalkan transaksi", "gaya": "danger"},
    "hapus": {"dari": (P.DRAFT,), "izin": "catat_penerimaan",
              "ke": None, "wajib": False,
              "label": "Hapus draft", "gaya": "outline-danger"},
}


def jumlah_bukti(p):
    return Dokumen.objects.filter(objek_jenis="penerimaan", objek_id=p.pk).count()


def aksi_tersedia(p, user):
    izin = izin_user(user)
    hasil = []
    for kode, a in ATURAN.items():
        if p.status not in a["dari"] or a["izin"] not in izin:
            continue
        if kode in ("verifikasi", "kembalikan") and user.pk == p.dibuat_oleh_id:
            continue
        if kode in ("ajukan", "hapus") and not boleh_akses(user, p.kegiatan):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"], "wajib": a["wajib"]})
    return hasil


def _riwayat(p, aksi, user, sebelum, sesudah, alasan=""):
    RiwayatPersetujuan.objects.create(
        jenis_objek="penerimaan", objek_id=p.pk or 0, kegiatan=p.kegiatan,
        keterangan_objek=p.nomor_bukti, aksi=aksi, status_sebelum=sebelum,
        status_sesudah=sesudah, alasan=alasan, pengguna=user,
        nama_pengguna=user.username)


def jalankan_aksi_penerimaan(pk, aksi, user, alasan="", request=None):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        p = (Penerimaan.objects.select_for_update()
             .select_related("kegiatan", "sumber", "sumber__sumber_dana", "kas").get(pk=pk))
        if p.status not in a["dari"]:
            raise AlurError("Status transaksi sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if a["izin"] not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if aksi in ("ajukan", "hapus") and not boleh_akses(user, p.kegiatan):
            raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
        if p.kegiatan.terkunci:
            raise AlurError("Kegiatan sudah selesai dan terkunci.")
        if aksi in ("verifikasi", "kembalikan") and user.pk == p.dibuat_oleh_id:
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat memverifikasi transaksi yang Anda input sendiri.")
        if a["wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum = snapshot(p)
        status_lama = p.status
        now = timezone.now()

        if aksi == "hapus":
            nomor = p.nomor_bukti
            for d in Dokumen.objects.filter(objek_jenis="penerimaan", objek_id=p.pk):
                hapus_dokumen(d)
            _riwayat(p, "hapus", user, status_lama, "", "Draft dihapus")
            p.delete()
            catat(request, "penerimaan_hapus", "Penerimaan", pk, sebelum, None,
                  keterangan=f"Draft {nomor} dihapus", user=user)
            return None

        if aksi == "ajukan":
            if jumlah_bukti(p) < 1:
                raise AlurError("Lampirkan minimal satu bukti penerimaan sebelum mengajukan.")
            p.diajukan_pada = now
        elif aksi == "verifikasi":
            if not p.kas.aktif:
                raise AlurError("Kas/rekening tujuan sedang nonaktif. Minta Administrator mengaktifkannya.")
            p.diverifikasi_oleh, p.diverifikasi_pada = user, now
        elif aksi == "kembalikan":
            p.alasan = alasan
        elif aksi == "batalkan":
            if saldo_sumber(p.sumber) - p.nominal < 0:
                raise AlurError(
                    "Tidak dapat dibatalkan: dana dari sumber ini sudah terpakai sehingga saldo "
                    "sumber dana akan menjadi negatif.")
            if saldo_kas(p.kas) - p.nominal < 0:
                raise AlurError(
                    f"Tidak dapat dibatalkan: saldo {p.kas.nama} tidak cukup (dana sudah dipindahkan "
                    "atau dipakai). Koreksi dulu transaksi yang memakai dana tersebut.")
            p.dibatalkan_oleh, p.dibatalkan_pada, p.alasan_batal = user, now, alasan

        p.status = a["ke"]
        p.save()
        _riwayat(p, aksi, user, status_lama, p.status, alasan)
        catat(request, f"penerimaan_{aksi}", "Penerimaan", p.pk, sebelum, snapshot(p),
              keterangan=(f"{p.nomor_bukti} - {alasan}" if alasan else p.nomor_bukti), user=user)

        tautan = reverse("penerimaan_detail", args=[p.pk])
        nama = f"Penerimaan {p.nomor_bukti} ({rp(p.nominal)}) - {p.kegiatan.nama}"
        if aksi == "ajukan":
            beri_notifikasi(penerima_izin("verifikasi_transaksi"),
                            f"{nama}: menunggu verifikasi.", tautan, user)
        else:
            teks = {"verifikasi": "diverifikasi.", "kembalikan": "dikembalikan untuk diperbaiki.",
                    "batalkan": "DIBATALKAN."}[aksi]
            beri_notifikasi([p.dibuat_oleh, p.kegiatan.ketua], f"{nama}: {teks}", tautan, user)
    return p


# ------------------------------------------------------------- Transfer antar kas

def buat_transfer(user, tanggal, dari_kas, ke_kas, nominal, keterangan, request=None):
    if "kelola_kas" not in izin_user(user):
        raise AlurError("Anda tidak berwenang memindahkan dana antar kas/rekening.")
    if dari_kas.pk == ke_kas.pk:
        raise AlurError("Kas asal dan kas tujuan tidak boleh sama.")
    if nominal <= 0:
        raise AlurError("Nominal harus lebih dari nol.")
    if tanggal > timezone.localdate():
        raise AlurError("Tanggal tidak boleh di masa depan.")
    with transaction.atomic():
        kunci = list(KasRekening.objects.select_for_update()
                     .filter(pk__in=[dari_kas.pk, ke_kas.pk]))
        peta = {k.pk: k for k in kunci}
        dari, ke = peta[dari_kas.pk], peta[ke_kas.pk]
        if not (dari.aktif and ke.aktif):
            raise AlurError("Kas/rekening yang dipilih harus aktif.")
        if saldo_kas(dari) < nominal:
            raise AlurError(
                f"Saldo {dari.nama} tidak cukup (saldo saat ini {rp(saldo_kas(dari))}).")
        t = TransferInternal.objects.create(
            tanggal=tanggal, dari_kas=dari, ke_kas=ke, nominal=nominal,
            keterangan=keterangan, dibuat_oleh=user)
        catat(request, "transfer_kas", "Transfer internal", t.pk, None, snapshot(t),
              keterangan=f"{t.nomor}: {dari.nama} → {ke.nama} {rp(nominal)}", user=user)
    return t


def batalkan_transfer(pk, user, alasan, request=None):
    alasan = (alasan or "").strip()
    if "kelola_kas" not in izin_user(user):
        raise AlurError("Anda tidak berwenang membatalkan transfer.")
    if len(alasan) < 3:
        raise AlurError("Alasan pembatalan wajib diisi.")
    with transaction.atomic():
        t = (TransferInternal.objects.select_for_update()
             .select_related("dari_kas", "ke_kas").get(pk=pk))
        if t.status != TransferInternal.Status.AKTIF:
            raise AlurError("Transfer ini sudah dibatalkan.")
        if saldo_kas(t.ke_kas) - t.nominal < 0:
            raise AlurError(
                f"Tidak dapat dibatalkan: saldo {t.ke_kas.nama} akan menjadi negatif "
                "karena dananya sudah dipakai.")
        sebelum = snapshot(t)
        t.status = TransferInternal.Status.DIBATALKAN
        t.dibatalkan_oleh, t.dibatalkan_pada, t.alasan_batal = user, timezone.now(), alasan
        t.save()
        catat(request, "transfer_batal", "Transfer internal", t.pk, sebelum, snapshot(t),
              keterangan=f"{t.nomor} - {alasan}", user=user)
    return t


# --------------------------------------------------------------- Rekonsiliasi

def catat_rekonsiliasi(kas, user, saldo_nyata, catatan="", request=None):
    if "kelola_kas" not in izin_user(user):
        raise AlurError("Anda tidak berwenang melakukan rekonsiliasi.")
    if saldo_nyata < 0:
        raise AlurError("Saldo nyata tidak boleh negatif.")
    with transaction.atomic():
        sistem = saldo_kas(kas)
        r = Rekonsiliasi.objects.create(
            kas=kas, tanggal=timezone.localdate(), saldo_sistem=sistem,
            saldo_nyata=saldo_nyata, selisih=saldo_nyata - sistem,
            catatan=(catatan or "").strip(), pengguna=user)
        catat(request, "rekonsiliasi", "Rekonsiliasi", r.pk, None, snapshot(r),
              keterangan=f"{kas.nama}: selisih {rp(r.selisih)}", user=user)
    return r
