"""Alur LPJ: Panitia susun -> Keuangan periksa -> Pimpinan sahkan; tindak lanjut sisa dana."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .alur import AlurError, beri_notifikasi, boleh_akses
from .alur_dana import rp
from .audit import catat, snapshot
from .berkas import simpan_dokumen
from .keuangan import rab_berlaku, ringkas_sumber, saldo_kas
from .models import (
    Dokumen, KasRekening, Kegiatan, LPJ, LPJSisaDana, Penerimaan, Pengeluaran,
    RiwayatPersetujuan,
)
from .permissions import izin_user, penerima_izin

S = LPJ.Status
K = Kegiatan.Status

ATURAN = {
    "ajukan": {"dari": (S.DRAFT, S.DIKEMBALIKAN), "izin": "susun_lpj", "wajib": False,
               "label": "Ajukan LPJ", "gaya": "success"},
    "periksa": {"dari": (S.DIAJUKAN,), "izin": "periksa_lpj", "wajib": False,
                "label": "Periksa & teruskan ke Pimpinan", "gaya": "success"},
    "kembalikan": {"dari": (S.DIAJUKAN,), "izin": "periksa_lpj", "wajib": True,
                   "label": "Kembalikan ke panitia", "gaya": "warning"},
    "tolak": {"dari": (S.DIPERIKSA,), "izin": "sahkan_lpj", "wajib": True,
              "label": "Kembalikan ke panitia", "gaya": "warning"},
    "sahkan": {"dari": (S.DIPERIKSA,), "izin": "sahkan_lpj", "wajib": False,
               "label": "Sahkan LPJ", "gaya": "success"},
}


def buat_lpj(kegiatan, user):
    if "susun_lpj" not in izin_user(user):
        raise AlurError("Anda tidak berwenang menyusun LPJ.")
    if not boleh_akses(user, kegiatan):
        raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
    ada = LPJ.objects.filter(kegiatan=kegiatan).first()
    if ada:
        return ada
    if kegiatan.status != K.AKTIF:
        raise AlurError("LPJ hanya dapat disusun untuk kegiatan yang berstatus Aktif "
                        "(RAB sudah disetujui).")
    if not rab_berlaku(kegiatan):
        raise AlurError("RAB kegiatan belum disetujui.")
    lpj = LPJ.objects.create(kegiatan=kegiatan, dibuat_oleh=user)
    catat(None, "tambah", "LPJ", lpj.pk, None, snapshot(lpj), keterangan=kegiatan.kode, user=user)
    return lpj


def masalah_kesiapan(lpj):
    """Daftar hal yang harus dibereskan sebelum LPJ boleh diajukan/disahkan."""
    k = lpj.kegiatan
    masalah = []
    if len(lpj.ringkasan_pelaksanaan.strip()) < 10:
        masalah.append("Ringkasan pelaksanaan kegiatan belum diisi.")
    pn, pk = Penerimaan.Status, Pengeluaran.Status
    n_pen = Penerimaan.objects.filter(
        kegiatan=k, status__in=[pn.DRAFT, pn.MENUNGGU, pn.DIKEMBALIKAN]).count()
    n_peng = Pengeluaran.objects.filter(
        kegiatan=k, status__in=[pk.DRAFT, pk.MENUNGGU, pk.MENUNGGU_SETUJU, pk.DIKEMBALIKAN]).count()
    if n_pen or n_peng:
        masalah.append(f"Masih ada transaksi yang belum final ({n_pen} penerimaan, {n_peng} "
                       "pengeluaran). Selesaikan atau hapus draft terlebih dahulu.")
    from .models import Pencairan
    n_cair = Pencairan.objects.filter(
        kegiatan=k, status__in=[Pencairan.Status.DIAJUKAN, Pencairan.Status.DISETUJUI]).count()
    if n_cair:
        masalah.append(f"Masih ada {n_cair} permintaan pencairan dana yang belum selesai diproses.")
    from .models import UangMuka
    n_um = UangMuka.objects.filter(
        kegiatan=k, status__in=[UangMuka.Status.DIAJUKAN, UangMuka.Status.DISETUJUI,
                                UangMuka.Status.DISERAHKAN, UangMuka.Status.DILAPORKAN]).count()
    if n_um:
        masalah.append(f"Masih ada {n_um} uang muka yang belum selesai dipertanggungjawabkan.")
    sisa = list(lpj.sisa_list.select_related("sumber__sumber_dana", "kas", "kegiatan_tujuan"))
    per_kas = {}
    for ks in k.sumber_dana_list.select_related("sumber_dana"):
        saldo = ringkas_sumber(ks)["saldo"]
        baris = [s for s in sisa if s.sumber_id == ks.pk]
        total = sum(s.nominal for s in baris)
        nama = ks.sumber_dana.nama
        if saldo < 0:
            masalah.append(f"Saldo {nama} negatif ({rp(saldo)}); periksa pengeluaran yang dibebankan.")
        elif total != saldo:
            masalah.append(f"Tindak lanjut sisa dana {nama} harus sama dengan sisa dana "
                           f"{rp(saldo)} (saat ini {rp(total)}).")
    for s in sisa:
        if not s.kas.aktif:
            masalah.append(f"Kas/rekening {s.kas.nama} nonaktif.")
        per_kas[s.kas_id] = per_kas.get(s.kas_id, 0) + s.nominal
        if s.tindak_lanjut == LPJSisaDana.Tindak.BAWA:
            t = s.kegiatan_tujuan
            if t is None or t.pk == k.pk:
                masalah.append("Pilih kegiatan tujuan (kegiatan lain) untuk dana yang dibawa.")
            elif t.status != K.AKTIF:
                masalah.append(f"Kegiatan tujuan {t.kode} tidak berstatus Aktif.")
            elif not t.sumber_dana_list.filter(sumber_dana=s.sumber.sumber_dana).exists():
                masalah.append(f"Kegiatan tujuan {t.kode} belum memasang sumber dana "
                               f"{s.sumber.sumber_dana.nama}.")
        elif s.tindak_lanjut == LPJSisaDana.Tindak.LAINNYA and not s.keterangan.strip():
            masalah.append("Tindakan lain wajib diberi keterangan.")
    for kas in KasRekening.objects.filter(pk__in=per_kas):
        if saldo_kas(kas) < per_kas[kas.pk]:
            masalah.append(f"Saldo {kas.nama} ({rp(saldo_kas(kas))}) tidak cukup untuk "
                           f"tindak lanjut sisa dana {rp(per_kas[kas.pk])}.")
    return masalah


def aksi_tersedia(lpj, user):
    izin = izin_user(user)
    hasil = []
    for kode, a in ATURAN.items():
        if lpj.status not in a["dari"] or a["izin"] not in izin:
            continue
        if kode in ("periksa", "kembalikan") and user.pk in (lpj.dibuat_oleh_id, lpj.diajukan_oleh_id):
            continue
        if kode in ("sahkan", "tolak") and user.pk in (
                lpj.dibuat_oleh_id, lpj.diajukan_oleh_id, lpj.diperiksa_oleh_id):
            continue
        if kode == "ajukan" and not boleh_akses(user, lpj.kegiatan):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"], "wajib": a["wajib"]})
    return hasil


def simpan_sisa(lpj, baris):
    """Mengganti seluruh tindak lanjut sisa dana (baris = list of dict)."""
    lpj.sisa_list.all().delete()
    for b in baris:
        LPJSisaDana.objects.create(lpj=lpj, **b)


def jalankan_aksi_lpj(pk, aksi, user, alasan="", request=None):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        lpj = LPJ.objects.select_for_update().select_related(
            "kegiatan", "kegiatan__ketua", "dibuat_oleh").get(pk=pk)
        k = lpj.kegiatan
        if lpj.status not in a["dari"]:
            raise AlurError("Status LPJ sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if a["izin"] not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if aksi == "ajukan" and not boleh_akses(user, k):
            raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
        if aksi in ("periksa", "kembalikan") and user.pk in (lpj.dibuat_oleh_id, lpj.diajukan_oleh_id):
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat memeriksa LPJ yang Anda susun/ajukan sendiri.")
        if aksi in ("sahkan", "tolak") and user.pk in (
                lpj.dibuat_oleh_id, lpj.diajukan_oleh_id, lpj.diperiksa_oleh_id):
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat mengesahkan LPJ yang Anda susun, ajukan, atau periksa.")
        if a["wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum, lama, now = snapshot(lpj), lpj.status, timezone.now()
        if aksi in ("ajukan", "sahkan"):
            masalah = masalah_kesiapan(lpj)
            if masalah:
                raise AlurError(" ".join(f"({i}) {m}" for i, m in enumerate(masalah, 1)))

        if aksi == "ajukan":
            lpj.status, lpj.diajukan_oleh, lpj.diajukan_pada = S.DIAJUKAN, user, now
            lpj.alasan = ""
            k.status = K.MENUNGGU_LPJ
        elif aksi == "periksa":
            lpj.status, lpj.diperiksa_oleh, lpj.diperiksa_pada = S.DIPERIKSA, user, now
            k.status = K.LPJ_DIPERIKSA
        elif aksi in ("kembalikan", "tolak"):
            lpj.status, lpj.alasan = S.DIKEMBALIKAN, alasan
            lpj.diperiksa_oleh = lpj.diperiksa_pada = None
            k.status = K.AKTIF
        elif aksi == "sahkan":
            lpj.status, lpj.disahkan_oleh, lpj.disahkan_pada = S.DISAHKAN, user, now
            k.status = K.SELESAI
            _terapkan_sisa(lpj, user, now)
        lpj.save()
        k.save(update_fields=["status", "diubah"])
        RiwayatPersetujuan.objects.create(
            jenis_objek="lpj", objek_id=lpj.pk, kegiatan=k, keterangan_objek=f"LPJ {k.kode}",
            aksi=aksi, status_sebelum=lama, status_sesudah=lpj.status, alasan=alasan,
            pengguna=user, nama_pengguna=user.username)
        catat(request, f"lpj_{aksi}", "LPJ", lpj.pk, sebelum, snapshot(lpj),
              keterangan=(f"{k.kode} - {alasan}" if alasan else k.kode), user=user)
        if aksi == "sahkan":
            _arsipkan_pdf(lpj, user)

        tautan = reverse("lpj_detail", args=[k.pk])
        nama = f"LPJ {k.kode} ({k.nama})"
        if aksi == "ajukan":
            beri_notifikasi(penerima_izin("periksa_lpj"), f"{nama}: menunggu pemeriksaan.", tautan, user)
        elif aksi == "periksa":
            beri_notifikasi(penerima_izin("sahkan_lpj"), f"{nama}: menunggu pengesahan.", tautan, user)
        elif aksi in ("kembalikan", "tolak"):
            beri_notifikasi([lpj.dibuat_oleh, k.ketua], f"{nama}: dikembalikan. {alasan}", tautan, user)
        else:
            beri_notifikasi([lpj.dibuat_oleh, k.ketua, lpj.diperiksa_oleh],
                            f"{nama}: DISAHKAN. Kegiatan selesai dan diarsipkan.", tautan, user)
    return lpj


def _terapkan_sisa(lpj, user, now):
    """Saat disahkan: dana yang dibawa menjadi penerimaan terverifikasi di kegiatan tujuan."""
    k = lpj.kegiatan
    for s in lpj.sisa_list.select_related("sumber__sumber_dana", "kas", "kegiatan_tujuan"):
        if s.tindak_lanjut != LPJSisaDana.Tindak.BAWA:
            continue
        tujuan = s.kegiatan_tujuan
        ks_t = tujuan.sumber_dana_list.get(sumber_dana=s.sumber.sumber_dana)
        metode = (Penerimaan.Metode.TUNAI if s.kas.jenis == KasRekening.Jenis.TUNAI
                  else Penerimaan.Metode.TRANSFER)
        p = Penerimaan.objects.create(
            kegiatan=tujuan, sumber=ks_t, pemberi=f"Sisa dana {k.kode}",
            tanggal=timezone.localdate(), uraian=f"Sisa dana kegiatan {k.nama} (LPJ disahkan)"[:250],
            nominal=s.nominal, metode=metode, kas=s.kas, status=Penerimaan.Status.TERVERIFIKASI,
            dibuat_oleh=user, diajukan_pada=now, diverifikasi_oleh=lpj.diperiksa_oleh,
            diverifikasi_pada=now)
        s.penerimaan_tujuan = p
        s.save(update_fields=["penerimaan_tujuan"])
        RiwayatPersetujuan.objects.create(
            jenis_objek="penerimaan", objek_id=p.pk, kegiatan=tujuan,
            keterangan_objek=p.nomor_bukti, aksi="sisa_dana", status_sebelum="",
            status_sesudah=p.status, alasan=f"Dibawa dari {k.kode} lewat LPJ yang disahkan",
            pengguna=user, nama_pengguna=user.username)
        beri_notifikasi([tujuan.ketua], f"Sisa dana {rp(s.nominal)} dari {k.kode} masuk sebagai "
                        f"penerimaan {p.nomor_bukti}.", reverse("penerimaan_detail", args=[p.pk]), user)


def _arsipkan_pdf(lpj, user):
    """Menyimpan salinan PDF LPJ yang disahkan sebagai dokumen arsip."""
    from .ekspor import ke_pdf_dokumen
    from .laporan import ambil_kop
    from .lpj import dokumen_lpj
    k = lpj.kegiatan
    isi = ke_pdf_dokumen(dokumen_lpj(k, lpj), ambil_kop(), user.nama_tampil,
                         timezone.localtime().replace(tzinfo=None))
    simpan_dokumen(k, Dokumen.Jenis.LPJ, "lpj", lpj.pk, f"LPJ-{k.kode}", user,
                   [(f"LPJ {k.kode} (disahkan).pdf", isi, "application/pdf", ".pdf")])
