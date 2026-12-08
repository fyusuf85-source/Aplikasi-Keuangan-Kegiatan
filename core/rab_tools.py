"""Dokumen RAB resmi, perbandingan versi, dan salin RAB dari kegiatan lain."""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .alur import AlurError, boleh_akses, kegiatan_qs
from .audit import catat
from .models import Dokumen, RAB, RABItem, TemplateRAB, TemplateRABItem
from .permissions import izin_user


def lampiran_rab(kegiatan):
    """[(Dokumen, nomor versi RAB)] untuk seluruh lampiran RAB kegiatan."""
    versi = dict(RAB.objects.filter(kegiatan=kegiatan).values_list("pk", "versi"))
    return [(d, versi.get(d.objek_id, "?")) for d in Dokumen.objects.filter(
        kegiatan=kegiatan, jenis=Dokumen.Jenis.LAMPIRAN_RAB).order_by("objek_id", "id")]


def _vol(v):
    """Volume tanpa nol di belakang koma: 2.50 -> 2,5 ; 3.00 -> 3."""
    d = Decimal(str(v)).normalize()
    teks = format(d, "f")
    return teks.replace(".", ",")


def _tgl(dt):
    return timezone.localtime(dt).date() if dt else None


def dokumen_rab(rab):
    k = rab.kegiatan
    items = list(rab.items.select_related("kategori").order_by("kategori__kode", "id"))
    baris, per_kat, per_seksi, no = [], {}, {}, 0
    ada_seksi = any(i.seksi for i in items)
    for i in items:
        no += 1
        sel = [no, i.kategori.nama_akun]
        if ada_seksi:
            sel.append(i.seksi or "-")
        baris.append(sel + [i.uraian, _vol(i.volume), i.satuan, i.harga_satuan, i.jumlah,
                            i.keterangan])
        per_kat[i.kategori.nama_akun] = per_kat.get(i.kategori.nama_akun, 0) + i.jumlah
        nama_seksi = i.seksi or ("(Umum)" if i.otomatis else "(Tanpa seksi)")
        per_seksi[nama_seksi] = per_seksi.get(nama_seksi, 0) + i.jumlah
    kolom = [("No", "teks"), ("Kategori", "teks")]
    total = ["", ""]
    if ada_seksi:
        kolom.append(("Seksi", "teks"))
        total.append("")
    kolom += [("Uraian", "teks"), ("Volume", "teks"), ("Satuan", "teks"),
              ("Harga satuan", "rp"), ("Jumlah", "rp"), ("Keterangan", "teks")]
    total += ["TOTAL RAB", "", "", None, rab.total, ""]
    bagian = [
        {"jenis": "kv", "judul": "1. Identitas Kegiatan", "baris": [
            ("Nomor RAB", rab.nomor), ("Nama kegiatan", k.nama),
            ("Jenis kegiatan", k.jenis.nama if k.jenis_id else "-"),
            ("Bidang/unit", k.unit.nama if k.unit_id else "-"),
            ("Ketua panitia", k.ketua.nama_tampil),
            ("Penanggung jawab", k.penanggung_jawab or "-"),
            ("Waktu", f"{k.tanggal_mulai:%d-%m-%Y} s.d. {k.tanggal_selesai:%d-%m-%Y}"),
            ("Lokasi", k.lokasi or "-"), ("Tahun anggaran", str(k.tahun_anggaran)),
            ("Versi / status", f"Versi {rab.versi} / {rab.get_status_display()}")]},
        {"jenis": "tabel", "judul": "2. Rincian Anggaran Biaya",
         "kolom": kolom, "baris": baris, "total": total},
        {"jenis": "tabel", "judul": "3. Rekapitulasi per Kategori",
         "kolom": [("Kategori", "teks"), ("Jumlah", "rp"), ("Persen", "teks")],
         "baris": [[n, v, (f"{v * 100 / rab.total:.1f}%".replace(".", ",") if rab.total else "-")]
                   for n, v in per_kat.items()],
         "total": ["Total", rab.total, "100%" if rab.total else "-"]},
    ]
    if ada_seksi:
        bagian.append({
            "jenis": "tabel", "judul": "Rekapitulasi per Seksi/Bidang",
            "kolom": [("Seksi/bidang", "teks"), ("Jumlah", "rp"), ("Persen", "teks")],
            "baris": [[n, v, (f"{v * 100 / rab.total:.1f}%".replace(".", ",") if rab.total else "-")]
                      for n, v in sorted(per_seksi.items())],
            "total": ["Total", rab.total, "100%" if rab.total else "-"]})
    ks = list(k.sumber_dana_list.select_related("sumber_dana"))
    if ks:
        rencana = sum(x.rencana_nominal for x in ks)
        bagian.append({
            "jenis": "tabel", "judul": "4. Rencana Sumber Dana",
            "kolom": [("Sumber dana", "teks"), ("Rencana", "rp")],
            "baris": [[x.sumber_dana.nama, x.rencana_nominal] for x in ks],
            "total": ["Total rencana pendanaan", rencana]})
        selisih = rencana - rab.total
        bagian.append({"jenis": "teks", "judul": "Kesesuaian dengan RAB", "isi": (
            "Rencana pendanaan sama dengan total RAB." if selisih == 0 else
            f"Rencana pendanaan {'kurang' if selisih < 0 else 'lebih'} "
            f"Rp{abs(selisih):,}".replace(",", ".") + " dari total RAB.")})
    if rab.catatan:
        bagian.append({"jenis": "teks", "judul": "Catatan", "isi": rab.catatan})
    lampiran = lampiran_rab(k)
    if lampiran:
        bagian.append({
            "jenis": "tabel", "judul": "Lampiran",
            "kolom": [("Versi", "teks"), ("Berkas", "teks"), ("Keterangan", "teks")],
            "baris": [[f"v{versi}", d.nama_asli, d.nomor_terkait or "-"]
                      for d, versi in lampiran]})
    bendahara = k.panitia.filter(bendahara=True).select_related("pengguna").first()
    ttd = [
        {"peran": "Ketua Panitia", "nama": k.ketua.nama_tampil, "tanggal": _tgl(rab.diajukan_pada)},
        {"peran": "Bendahara Kegiatan",
         "nama": bendahara.pengguna.nama_tampil if bendahara else "", "tanggal": None},
        {"peran": "Diperiksa Bagian Keuangan",
         "nama": rab.diperiksa_oleh.nama_tampil if rab.diperiksa_oleh_id else "", "tanggal": None},
        {"peran": "Disetujui Pimpinan",
         "nama": rab.disetujui_oleh.nama_tampil if rab.disetujui_oleh_id else "",
         "tanggal": _tgl(rab.disetujui_pada)},
    ]
    peringatan = ""
    if rab.status != RAB.Status.DISETUJUI:
        peringatan = f"DRAFT - belum disetujui (status: {rab.get_status_display()})"
    return {"judul": "Rencana Anggaran Biaya (RAB)", "subjudul": f"{rab.nomor} - {k.nama}",
            "peringatan": peringatan, "bagian": bagian, "ttd": ttd, "judul_ttd": "Pengesahan"}


# ------------------------------------------------------------------ Bandingkan

def _kunci(i):
    return (i.kategori_id, " ".join(i.uraian.lower().split()))


def bandingkan(lama, baru):
    """Membandingkan dua RAB. Baris: {status, kategori, uraian, lama:{...}|None, baru:{...}|None, selisih}."""
    def peta(rab):
        d = {}
        for i in rab.items.select_related("kategori").order_by("kategori__kode", "id"):
            d.setdefault(_kunci(i), []).append(i)
        return d
    pl, pb = peta(lama), peta(baru)
    baris = []

    def rinci(i):
        return {"volume": i.volume, "satuan": i.satuan, "harga": i.harga_satuan, "jumlah": i.jumlah}
    for kunci in list(pb) + [x for x in pl if x not in pb]:
        a, b = pl.get(kunci, []), pb.get(kunci, [])
        for n in range(max(len(a), len(b))):
            x = a[n] if n < len(a) else None
            y = b[n] if n < len(b) else None
            ref = y or x
            if x is None:
                st = "baru"
            elif y is None:
                st = "dihapus"
            elif (x.volume, x.satuan, x.harga_satuan) != (y.volume, y.satuan, y.harga_satuan):
                st = "berubah"
            else:
                st = "tetap"
            baris.append({
                "status": st, "kategori": ref.kategori.nama, "uraian": ref.uraian,
                "lama": rinci(x) if x else None, "baru": rinci(y) if y else None,
                "selisih": (y.jumlah if y else 0) - (x.jumlah if x else 0)})
    urutan = {"berubah": 0, "baru": 1, "dihapus": 2, "tetap": 3}
    baris.sort(key=lambda r: urutan[r["status"]])
    ringkas = {s: sum(1 for r in baris if r["status"] == s) for s in urutan}
    return {"baris": baris, "ringkas": ringkas, "total_lama": lama.total,
            "total_baru": baru.total, "selisih": baru.total - lama.total}


# ------------------------------------------------------------------------ Salin

def rab_sumber_salinan(user, kegiatan):
    """RAB terbaru (selain yang digantikan/ditolak) dari kegiatan lain yang boleh dilihat user."""
    hasil = []
    for k in kegiatan_qs(user).exclude(pk=kegiatan.pk).order_by("-tahun_anggaran", "-id"):
        r = k.rab_list.exclude(status__in=[RAB.Status.DITOLAK]).order_by("-versi").first()
        if r and r.items.exists():
            hasil.append(r)
    return hasil


def salin_dari(rab_tujuan, rab_sumber, user, request=None):
    """Menambahkan seluruh item RAB sumber ke RAB tujuan (draft). Mengembalikan jumlah item."""
    if "susun_rab" not in izin_user(user):
        raise AlurError("Anda tidak berwenang menyusun RAB.")
    if not boleh_akses(user, rab_tujuan.kegiatan) or not boleh_akses(user, rab_sumber.kegiatan):
        raise AlurError("Anda tidak berhak mengakses salah satu kegiatan.")
    if rab_sumber.pk == rab_tujuan.pk:
        raise AlurError("RAB sumber dan tujuan tidak boleh sama.")
    with transaction.atomic():
        tujuan = RAB.objects.select_for_update().get(pk=rab_tujuan.pk)
        if not tujuan.bisa_diedit or tujuan.kegiatan.terkunci:
            raise AlurError("RAB tujuan sedang diproses atau sudah final.")
        item = list(rab_sumber.items.filter(otomatis=False))
        if not item:
            raise AlurError("RAB sumber tidak memiliki rincian.")
        RABItem.objects.bulk_create([
            RABItem(rab=tujuan, kategori_id=i.kategori_id, uraian=i.uraian, volume=i.volume,
                    satuan=i.satuan, harga_satuan=i.harga_satuan, keterangan=i.keterangan, seksi=i.seksi,
                    jumlah=i.jumlah) for i in item])
        tujuan.hitung_ulang()
        catat(request, "salin_rab", "RAB", tujuan.pk, None, None,
              keterangan=f"{len(item)} item disalin dari {rab_sumber.nomor}", user=user)
    return len(item)


# ------------------------------------------------------------- Template RAB

def simpan_sebagai_template(rab, nama, deskripsi, jenis, user, request=None):
    """Menyimpan rincian sebuah RAB (tanpa baris dana tak terduga otomatis) sebagai template."""
    if "susun_rab" not in izin_user(user):
        raise AlurError("Anda tidak berwenang membuat template RAB.")
    if not boleh_akses(user, rab.kegiatan):
        raise AlurError("Anda tidak berhak mengakses kegiatan ini.")
    nama = (nama or "").strip()
    if not nama:
        raise AlurError("Nama template wajib diisi.")
    if TemplateRAB.objects.filter(nama__iexact=nama).exists():
        raise AlurError("Nama template sudah dipakai. Gunakan nama lain.")
    item = list(rab.items.filter(otomatis=False))
    if not item:
        raise AlurError("RAB ini belum memiliki rincian.")
    with transaction.atomic():
        t = TemplateRAB.objects.create(
            nama=nama[:120], jenis=jenis, deskripsi=(deskripsi or "")[:250],
            persen_tak_terduga=rab.persen_tak_terduga or 0, dibuat_oleh=user, sumber=rab.nomor[:80])
        TemplateRABItem.objects.bulk_create([
            TemplateRABItem(template=t, kategori_id=i.kategori_id, seksi=i.seksi, uraian=i.uraian,
                            volume=i.volume, satuan=i.satuan, harga_satuan=i.harga_satuan,
                            keterangan=i.keterangan, jumlah=i.jumlah) for i in item])
        catat(request, "buat_template_rab", "TemplateRAB", t.pk, None, None,
              keterangan=f"{t.nama} ({len(item)} item dari {rab.nomor})", user=user)
    return t


def terapkan_template(rab_tujuan, template, user, request=None):
    """Menambahkan seluruh item template ke RAB tujuan (draft/direvisi). Mengembalikan jumlah item."""
    if "susun_rab" not in izin_user(user):
        raise AlurError("Anda tidak berwenang menyusun RAB.")
    if not boleh_akses(user, rab_tujuan.kegiatan):
        raise AlurError("Anda tidak berhak mengakses kegiatan ini.")
    with transaction.atomic():
        tujuan = RAB.objects.select_for_update().get(pk=rab_tujuan.pk)
        if not tujuan.bisa_diedit or tujuan.kegiatan.terkunci:
            raise AlurError("RAB tujuan sedang diproses atau sudah final.")
        item = list(template.items.all())
        if not item:
            raise AlurError("Template ini tidak memiliki rincian.")
        RABItem.objects.bulk_create([
            RABItem(rab=tujuan, kategori_id=i.kategori_id, uraian=i.uraian, volume=i.volume,
                    satuan=i.satuan, harga_satuan=i.harga_satuan, keterangan=i.keterangan,
                    seksi=i.seksi, jumlah=i.jumlah) for i in item])
        if Decimal(str(tujuan.persen_tak_terduga or 0)) == 0 and template.persen_tak_terduga:
            tujuan.persen_tak_terduga = template.persen_tak_terduga
            tujuan.save(update_fields=["persen_tak_terduga"])
        tujuan.hitung_ulang()
        catat(request, "pakai_template_rab", "RAB", tujuan.pk, None, None,
              keterangan=f"{len(item)} item dari template {template.nama}", user=user)
    return len(item)


def boleh_hapus_template(user, template):
    return template.dibuat_oleh_id == user.pk or "kelola_master" in izin_user(user)
