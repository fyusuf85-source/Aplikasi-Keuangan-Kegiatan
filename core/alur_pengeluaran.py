"""Aturan pengeluaran kegiatan: alokasi sumber dana, kontrol anggaran, verifikasi, persetujuan."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .alur import AlurError, beri_notifikasi, boleh_akses
from .alur_dana import rp
from .alur_pencairan import adalah_bendahara
from .audit import catat, snapshot
from .berkas import hapus_dokumen
from .keuangan import (
    AMBANG_BATAS, AMBANG_WASPADA, anggaran_kategori, dana_cair, hitung_dipakai, rab_berlaku, saldo_kas, saldo_sumber,
)
from .models import (
    Dokumen, Pengeluaran, PengeluaranAlokasi, RiwayatPersetujuan,
)
from .permissions import izin_user, penerima_izin

S = Pengeluaran.Status

ATURAN = {
    "ajukan": {"dari": (S.DRAFT, S.DIKEMBALIKAN), "izin": "catat_pengeluaran",
               "wajib": False, "label": "Ajukan ke Ketua Panitia", "gaya": "success"},
    "verifikasi": {"dari": (S.MENUNGGU,), "izin": "setujui_pengeluaran",
                   "wajib": False, "label": "Setujui (Ketua Panitia)", "gaya": "success"},
    "setujui": {"dari": (S.MENUNGGU_SETUJU,), "izin": "setujui_alokasi",
                "wajib": False, "label": "Setujui (melebihi anggaran/dana)", "gaya": "success"},
    "kembalikan": {"dari": (S.MENUNGGU,), "izin": "setujui_pengeluaran",
                   "wajib": True, "label": "Kembalikan untuk diperbaiki", "gaya": "warning"},
    "tolak": {"dari": (S.MENUNGGU_SETUJU,), "izin": "setujui_alokasi",
              "wajib": True, "label": "Tolak / kembalikan", "gaya": "warning"},
    "batalkan": {"dari": (S.TERVERIFIKASI,), "izin": "verifikasi_transaksi",
                 "wajib": True, "label": "Batalkan transaksi", "gaya": "danger"},
    "hapus": {"dari": (S.DRAFT,), "izin": "catat_pengeluaran",
              "wajib": False, "label": "Hapus draft", "gaya": "outline-danger"},
}


def jumlah_bukti(p):
    return Dokumen.objects.filter(objek_jenis="pengeluaran", objek_id=p.pk).count()


# ------------------------------------------------------------------ Pemeriksaan

def periksa_alokasi(kegiatan, kategori, nominal, alokasi):
    """alokasi: {KegiatanSumberDana: nominal}. Melempar AlurError bila tidak sah."""
    alokasi = {ks: n for ks, n in alokasi.items() if n}
    if not alokasi:
        raise AlurError("Pilih sumber dana dan isi nominal yang dibebankan.")
    if sum(alokasi.values()) != nominal:
        raise AlurError(
            f"Jumlah pembagian sumber dana ({rp(sum(alokasi.values()))}) harus sama dengan "
            f"nominal pengeluaran ({rp(nominal)}).")
    for ks, n in alokasi.items():
        if ks.kegiatan_id != kegiatan.pk:
            raise AlurError("Sumber dana bukan milik kegiatan ini.")
        if n <= 0:
            raise AlurError("Nominal pembagian harus lebih dari nol.")
        if ks.terbatas and not ks.kategori_diizinkan.filter(pk=kategori.pk).exists():
            raise AlurError(
                f"Dana {ks.sumber_dana.nama} hanya boleh dipakai untuk kategori tertentu; "
                f"kategori {kategori.nama} tidak diizinkan.")
    return alokasi


def periksa_alokasi_tersimpan(p):
    alokasi = {a.sumber: a.nominal for a in p.alokasi.select_related(
        "sumber", "sumber__sumber_dana")}
    return periksa_alokasi(p.kegiatan, p.kategori, p.nominal, alokasi)


def hitung_kontrol(p):
    """Mengembalikan (lebih_anggaran, lebih_dana, catatan) untuk pengeluaran p."""
    catatan = []
    ang = anggaran_kategori(p.kegiatan).get(p.kategori_id, 0)
    sudah = sum(Pengeluaran.objects.filter(
        kegiatan=p.kegiatan, kategori=p.kategori, status=S.TERVERIFIKASI,
    ).exclude(pk=p.pk).values_list("nominal", flat=True))
    lebih_anggaran = sudah + p.nominal > ang
    if lebih_anggaran:
        catatan.append(
            f"Melebihi anggaran RAB kategori {p.kategori.nama}: anggaran {rp(ang)}, "
            f"realisasi setelah transaksi ini {rp(sudah + p.nominal)}.")
    lebih_dana = False
    for a in p.alokasi.select_related("sumber", "sumber__sumber_dana"):
        saldo = saldo_sumber(a.sumber)
        if a.nominal > saldo:
            lebih_dana = True
            catatan.append(
                f"Melebihi saldo {a.sumber.sumber_dana.nama}: saldo {rp(saldo)}, "
                f"dibebankan {rp(a.nominal)}.")
    return lebih_anggaran, lebih_dana, " ".join(catatan)[:300]


# ------------------------------------------------------------------------ Alur

def aksi_tersedia(p, user):
    izin = izin_user(user)
    hasil = []
    for kode, a in ATURAN.items():
        if p.status not in a["dari"] or a["izin"] not in izin:
            continue
        if kode in ("verifikasi", "kembalikan") and (
                user.pk == p.dibuat_oleh_id or user.pk != p.kegiatan.ketua_id):
            continue
        if kode in ("setujui", "tolak") and user.pk in (p.dibuat_oleh_id, p.diverifikasi_oleh_id):
            continue
        if kode in ("ajukan", "hapus") and not (
                boleh_akses(user, p.kegiatan) and adalah_bendahara(user, p.kegiatan)):
            continue
        hasil.append({"kode": kode, "label": a["label"], "gaya": a["gaya"], "wajib": a["wajib"]})
    return hasil


def _riwayat(p, aksi, user, sebelum, sesudah, alasan=""):
    RiwayatPersetujuan.objects.create(
        jenis_objek="pengeluaran", objek_id=p.pk or 0, kegiatan=p.kegiatan,
        keterangan_objek=p.nomor_bukti, aksi=aksi, status_sebelum=sebelum,
        status_sesudah=sesudah, alasan=alasan, pengguna=user, nama_pengguna=user.username)


def jalankan_aksi_pengeluaran(pk, aksi, user, alasan="", request=None):
    alasan = (alasan or "").strip()
    a = ATURAN.get(aksi)
    if a is None:
        raise AlurError("Aksi tidak dikenal.")
    with transaction.atomic():
        p = (Pengeluaran.objects.select_for_update()
             .select_related("kegiatan", "kategori", "kas").get(pk=pk))
        if p.status not in a["dari"]:
            raise AlurError("Status transaksi sudah berubah. Muat ulang halaman, lalu coba lagi.")
        if a["izin"] not in izin_user(user):
            raise AlurError("Anda tidak berwenang melakukan tindakan ini.")
        if aksi in ("ajukan", "hapus") and not boleh_akses(user, p.kegiatan):
            raise AlurError("Anda tidak terdaftar pada kegiatan ini.")
        if aksi in ("ajukan", "hapus") and not adalah_bendahara(user, p.kegiatan):
            raise AlurError("Pengeluaran hanya dapat diajukan oleh Bendahara Kegiatan.")
        if aksi in ("verifikasi", "kembalikan") and user.pk != p.kegiatan.ketua_id:
            raise AlurError("Pengeluaran kegiatan disetujui oleh Ketua Panitia kegiatan ini.")
        if p.kegiatan.terkunci:
            raise AlurError("Kegiatan sudah selesai dan terkunci.")
        if aksi in ("verifikasi", "kembalikan") and user.pk == p.dibuat_oleh_id:
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat menyetujui pengeluaran yang Anda input sendiri.")
        if aksi in ("setujui", "tolak") and user.pk in (p.dibuat_oleh_id, p.diverifikasi_oleh_id):
            raise AlurError("Demi pemisahan tugas, Anda tidak dapat menyetujui transaksi yang Anda input atau verifikasi sendiri.")
        if a["wajib"] and len(alasan) < 3:
            raise AlurError("Alasan wajib diisi.")

        sebelum, status_lama, now = snapshot(p), p.status, timezone.now()

        if aksi == "hapus":
            nomor = p.nomor_bukti
            for d in Dokumen.objects.filter(objek_jenis="pengeluaran", objek_id=p.pk):
                hapus_dokumen(d)
            _riwayat(p, "hapus", user, status_lama, "", "Draft dihapus")
            p.delete()
            catat(request, "pengeluaran_hapus", "Pengeluaran", pk, sebelum, None,
                  keterangan=f"Draft {nomor} dihapus", user=user)
            return None

        baru = None
        if aksi == "ajukan":
            if not rab_berlaku(p.kegiatan):
                raise AlurError("RAB kegiatan belum disetujui Pimpinan. Pengeluaran baru boleh diajukan setelah RAB disetujui.")
            if jumlah_bukti(p) < 1:
                raise AlurError("Lampirkan minimal satu bukti pengeluaran (nota/kuitansi) sebelum mengajukan.")
            if p.uang_muka_id:
                if p.uang_muka.kegiatan_id != p.kegiatan_id or p.uang_muka.status != "diserahkan":
                    raise AlurError("Uang muka yang dipilih harus berasal dari kegiatan ini dan berstatus "
                                    "sudah diserahkan (belum dilaporkan).")
            dc = dana_cair(p.kegiatan)
            sisa_sesudah = dc["cair"] - hitung_dipakai(p.kegiatan, tambahan=p)
            if sisa_sesudah < 0:
                raise AlurError(
                    f"Dana yang sudah dicairkan tidak cukup. Dana cair {rp(dc['cair'])}, sudah dipakai/"
                    f"diajukan {rp(dc['dipakai'])}, sisa {rp(max(dc['sisa'], 0))}, sedangkan pengeluaran ini "
                    f"{rp(p.nominal)}"
                    + (" (di luar uang muka)" if p.uang_muka_id else "")
                    + ". Ajukan pencairan dana berikutnya melalui Bendahara Kegiatan.")
            periksa_alokasi_tersimpan(p)
            p.diajukan_pada = now
            p.lebih_anggaran = p.lebih_dana = False
            p.catatan_kontrol = ""
            baru = S.MENUNGGU
        elif aksi in ("verifikasi", "setujui"):
            if not p.kas.aktif:
                raise AlurError("Kas/rekening sumber pembayaran nonaktif. Minta Administrator mengaktifkannya.")
            if saldo_kas(p.kas) < p.nominal:
                raise AlurError(
                    f"Saldo {p.kas.nama} tidak cukup ({rp(saldo_kas(p.kas))}) untuk membayar "
                    f"{rp(p.nominal)}. Pindahkan dana antar kas terlebih dahulu.")
            periksa_alokasi_tersimpan(p)
            if aksi == "verifikasi":
                p.lebih_anggaran, p.lebih_dana, p.catatan_kontrol = hitung_kontrol(p)
                p.diverifikasi_oleh, p.diverifikasi_pada = user, now
                baru = S.MENUNGGU_SETUJU if p.perlu_persetujuan else S.TERVERIFIKASI
            else:
                p.disetujui_oleh, p.disetujui_pada = user, now
                baru = S.TERVERIFIKASI
        elif aksi in ("kembalikan", "tolak"):
            p.alasan = alasan
            p.lebih_anggaran = p.lebih_dana = False
            p.diverifikasi_oleh = p.diverifikasi_pada = None
            baru = S.DIKEMBALIKAN
        elif aksi == "batalkan":
            p.dibatalkan_oleh, p.dibatalkan_pada, p.alasan_batal = user, now, alasan
            baru = S.DIBATALKAN

        p.status = baru
        p.save()
        _riwayat(p, aksi, user, status_lama, p.status, alasan or (
            p.catatan_kontrol if p.status == S.MENUNGGU_SETUJU else ""))
        catat(request, f"pengeluaran_{aksi}", "Pengeluaran", p.pk, sebelum, snapshot(p),
              keterangan=(f"{p.nomor_bukti} - {alasan}" if alasan else p.nomor_bukti), user=user)

        tautan = reverse("pengeluaran_detail", args=[p.pk])
        nama = f"Pengeluaran {p.nomor_bukti} ({rp(p.nominal)}) - {p.kegiatan.nama}"
        if p.status == S.MENUNGGU:
            beri_notifikasi([p.kegiatan.ketua], f"{nama}: menunggu persetujuan Ketua Panitia.", tautan, user)
        elif p.status == S.MENUNGGU_SETUJU:
            beri_notifikasi(penerima_izin("setujui_alokasi"),
                            f"{nama}: memerlukan persetujuan Pimpinan. {p.catatan_kontrol}",
                            tautan, user)
        else:
            teks = {"verifikasi": "diverifikasi.", "setujui": "disetujui Pimpinan.",
                    "kembalikan": "dikembalikan untuk diperbaiki.",
                    "tolak": "ditolak Pimpinan dan dikembalikan.",
                    "batalkan": "DIBATALKAN."}[aksi]
            beri_notifikasi([p.dibuat_oleh, p.kegiatan.ketua], f"{nama}: {teks}", tautan, user)
            if p.status == S.TERVERIFIKASI:
                _notif_ambang(p, user)
    return p


def _notif_ambang(p, user):
    """Kirim peringatan bila pengeluaran ini membuat kategori menembus 80% atau 100% anggaran."""
    ang = anggaran_kategori(p.kegiatan).get(p.kategori_id, 0)
    if ang <= 0:
        return
    sebelum = sum(Pengeluaran.objects.filter(
        kegiatan=p.kegiatan, kategori=p.kategori, status=S.TERVERIFIKASI,
    ).exclude(pk=p.pk).values_list("nominal", flat=True))
    setelah = sebelum + p.nominal
    if sebelum * 100 < AMBANG_BATAS * ang <= setelah * 100:
        kata = "melampaui" if setelah > ang else "mencapai"
        teks = f"{kata} 100% anggaran"
    elif sebelum * 100 < AMBANG_WASPADA * ang <= setelah * 100:
        teks = f"mencapai {AMBANG_WASPADA}% anggaran"
    else:
        return
    penerima = ([p.kegiatan.ketua, p.dibuat_oleh] + list(penerima_izin("verifikasi_transaksi"))
                + list(penerima_izin("setujui_alokasi")))
    beri_notifikasi(
        penerima,
        f"PERINGATAN ANGGARAN {p.kegiatan.kode}: kategori {p.kategori.nama} {teks} "
        f"({round(setelah * 100 / ang)}%).",
        reverse("kontrol_kegiatan", args=[p.kegiatan_id]))


def simpan_alokasi(p, alokasi):
    """Mengganti seluruh pembagian sumber dana pengeluaran (alokasi sudah diperiksa)."""
    p.alokasi.all().delete()
    for ks, n in alokasi.items():
        PengeluaranAlokasi.objects.create(pengeluaran=p, sumber=ks, nominal=n)
