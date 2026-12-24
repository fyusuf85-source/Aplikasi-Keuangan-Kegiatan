"""Perhitungan saldo. Semua angka diturunkan dari transaksi (tidak diketik manual).

Tahap 4 akan menambahkan pengeluaran pada fungsi-fungsi di bawah ini.
"""
from django.db.models import Sum
from django.utils import timezone

from .models import (
    LPJ, LPJSisaDana, Pengeluaran, PengeluaranAlokasi, Penerimaan, RAB, RABItem,
    TransferInternal,
)


def _jumlah(qs, kolom="nominal"):
    return qs.aggregate(s=Sum(kolom))["s"] or 0


# ------------------------------------------------------------ Sumber dana

def ringkas_sumber(ks):
    """Ringkasan satu sumber dana pada satu kegiatan."""
    pen = Penerimaan.objects.filter(sumber=ks)
    diterima = _jumlah(pen.filter(status=Penerimaan.Status.TERVERIFIKASI))
    menunggu = _jumlah(pen.filter(status=Penerimaan.Status.MENUNGGU))
    terpakai = _jumlah(PengeluaranAlokasi.objects.filter(
        sumber=ks, pengeluaran__status=Pengeluaran.Status.TERVERIFIKASI))
    disalurkan = _jumlah(LPJSisaDana.objects.filter(sumber=ks, lpj__status=LPJ.Status.DISAHKAN))
    return {
        "rencana": ks.rencana_nominal,
        "diterima": diterima,
        "menunggu": menunggu,
        "terpakai": terpakai,
        "disalurkan": disalurkan,   # sisa dana yang sudah ditindaklanjuti lewat LPJ
        "saldo": diterima - terpakai - disalurkan,
        "kurang": max(ks.rencana_nominal - diterima, 0),
    }


def saldo_sumber(ks):
    return ringkas_sumber(ks)["saldo"]


# --------------------------------------------------------------- Kas/rekening

def rincian_kas(kas, sebelum_tanggal=None, sampai_tanggal=None):
    """Rincian saldo kas. Rentang tanggal opsional (untuk saldo awal periode mutasi)."""
    pen = Penerimaan.objects.filter(kas=kas, status=Penerimaan.Status.TERVERIFIKASI)
    masuk = TransferInternal.objects.filter(ke_kas=kas, status=TransferInternal.Status.AKTIF)
    keluar = TransferInternal.objects.filter(dari_kas=kas, status=TransferInternal.Status.AKTIF)
    if sebelum_tanggal:
        pen = pen.filter(tanggal__lt=sebelum_tanggal)
        masuk = masuk.filter(tanggal__lt=sebelum_tanggal)
        keluar = keluar.filter(tanggal__lt=sebelum_tanggal)
    if sampai_tanggal:
        pen = pen.filter(tanggal__lte=sampai_tanggal)
        masuk = masuk.filter(tanggal__lte=sampai_tanggal)
        keluar = keluar.filter(tanggal__lte=sampai_tanggal)
    kel = Pengeluaran.objects.filter(kas=kas, status=Pengeluaran.Status.TERVERIFIKASI)
    if sebelum_tanggal:
        kel = kel.filter(tanggal__lt=sebelum_tanggal)
    if sampai_tanggal:
        kel = kel.filter(tanggal__lte=sampai_tanggal)
    sisa = LPJSisaDana.objects.filter(kas=kas, lpj__status=LPJ.Status.DISAHKAN)
    if sebelum_tanggal:
        sisa = sisa.filter(lpj__disahkan_pada__date__lt=sebelum_tanggal)
    if sampai_tanggal:
        sisa = sisa.filter(lpj__disahkan_pada__date__lte=sampai_tanggal)
    hasil = {
        "awal": kas.saldo_awal,
        "penerimaan": _jumlah(pen),
        # termasuk dana sisa yang keluar dari kas lewat tindak lanjut LPJ
        "pengeluaran": _jumlah(kel) + _jumlah(sisa),
        "transfer_masuk": _jumlah(masuk),
        "transfer_keluar": _jumlah(keluar),
    }
    hasil["saldo"] = (hasil["awal"] + hasil["penerimaan"] - hasil["pengeluaran"]
                      + hasil["transfer_masuk"] - hasil["transfer_keluar"])
    return hasil


def saldo_kas(kas):
    return rincian_kas(kas)["saldo"]


def kas_punya_transaksi(kas):
    """True bila kas sudah dipakai transaksi (saldo awal lalu tidak boleh diubah)."""
    return (Penerimaan.objects.filter(kas=kas).exclude(status=Penerimaan.Status.DRAFT).exists()
            or Pengeluaran.objects.filter(kas=kas).exclude(status=Pengeluaran.Status.DRAFT).exists()
            or LPJSisaDana.objects.filter(kas=kas).exists()
            or TransferInternal.objects.filter(dari_kas=kas).exists()
            or TransferInternal.objects.filter(ke_kas=kas).exists())


def mutasi_kas(kas, dari=None, sampai=None):
    """Daftar mutasi kas beserta saldo berjalan. Mengembalikan (saldo_awal_periode, baris)."""
    awal = rincian_kas(kas, sebelum_tanggal=dari)["saldo"] if dari else kas.saldo_awal

    def saring(qs):
        if dari:
            qs = qs.filter(tanggal__gte=dari)
        if sampai:
            qs = qs.filter(tanggal__lte=sampai)
        return qs

    baris = []
    for p in saring(Penerimaan.objects.filter(
            kas=kas, status=Penerimaan.Status.TERVERIFIKASI).select_related("kegiatan")):
        baris.append({"tanggal": p.tanggal, "urut": 1, "id": p.pk, "nomor": p.nomor_bukti,
                      "uraian": f"Penerimaan {p.kegiatan.kode}: {p.uraian}",
                      "masuk": p.nominal, "keluar": 0, "penerimaan_pk": p.pk})
    for x in saring(Pengeluaran.objects.filter(
            kas=kas, status=Pengeluaran.Status.TERVERIFIKASI).select_related("kegiatan")):
        baris.append({"tanggal": x.tanggal, "urut": 1, "id": x.pk, "nomor": x.nomor_bukti,
                      "uraian": f"Pengeluaran {x.kegiatan.kode}: {x.uraian}",
                      "masuk": 0, "keluar": x.nominal, "penerimaan_pk": None,
                      "pengeluaran_pk": x.pk})
    for s in LPJSisaDana.objects.filter(
            kas=kas, lpj__status=LPJ.Status.DISAHKAN).select_related("lpj__kegiatan"):
        tgl_sah = timezone.localtime(s.lpj.disahkan_pada).date()
        if (dari and tgl_sah < dari) or (sampai and tgl_sah > sampai):
            continue
        baris.append({"tanggal": tgl_sah, "urut": 1, "id": s.pk, "nomor": f"LPJ-{s.lpj.kegiatan.kode}",
                      "uraian": f"Sisa dana {s.lpj.kegiatan.kode}: {s.get_tindak_lanjut_display()}",
                      "masuk": 0, "keluar": s.nominal, "penerimaan_pk": None,
                      "pengeluaran_pk": None, "lpj_kegiatan_pk": s.lpj.kegiatan_id})
    for t in saring(TransferInternal.objects.filter(
            ke_kas=kas, status=TransferInternal.Status.AKTIF).select_related("dari_kas")):
        baris.append({"tanggal": t.tanggal, "urut": 2, "id": t.pk, "nomor": t.nomor,
                      "uraian": f"Transfer dari {t.dari_kas.nama}: {t.keterangan}",
                      "masuk": t.nominal, "keluar": 0, "penerimaan_pk": None})
    for t in saring(TransferInternal.objects.filter(
            dari_kas=kas, status=TransferInternal.Status.AKTIF).select_related("ke_kas")):
        baris.append({"tanggal": t.tanggal, "urut": 3, "id": t.pk, "nomor": t.nomor,
                      "uraian": f"Transfer ke {t.ke_kas.nama}: {t.keterangan}",
                      "masuk": 0, "keluar": t.nominal, "penerimaan_pk": None})
    baris.sort(key=lambda b: (b["tanggal"], b["urut"], b["id"]))
    saldo = awal
    for b in baris:
        saldo += b["masuk"] - b["keluar"]
        b["saldo"] = saldo
    return awal, baris


# ------------------------------------------------- Anggaran (RAB) vs realisasi

def rab_berlaku(kegiatan):
    return kegiatan.rab_list.filter(status=RAB.Status.DISETUJUI).first()


def anggaran_kategori(kegiatan):
    """{kategori_id: jumlah RAB yang disetujui} untuk kegiatan."""
    rab = rab_berlaku(kegiatan)
    hasil = {}
    if rab:
        for it in RABItem.objects.filter(rab=rab):
            hasil[it.kategori_id] = hasil.get(it.kategori_id, 0) + it.jumlah
    return hasil


def realisasi_kegiatan(kegiatan):
    """Baris per kategori: anggaran RAB, realisasi (terverifikasi), proses (belum final)."""
    from .models import KategoriBelanja
    ang = anggaran_kategori(kegiatan)
    st = Pengeluaran.Status
    real, proses = {}, {}
    for kid, status, n in Pengeluaran.objects.filter(kegiatan=kegiatan).exclude(
            status__in=[st.DRAFT, st.DIKEMBALIKAN, st.DIBATALKAN]).values_list(
            "kategori_id", "status", "nominal"):
        tujuan = real if status == st.TERVERIFIKASI else proses
        tujuan[kid] = tujuan.get(kid, 0) + n
    baris, tot = [], {"anggaran": 0, "realisasi": 0, "proses": 0}
    for kat in KategoriBelanja.objects.filter(
            pk__in=set(ang) | set(real) | set(proses)).order_by("kode"):
        a, r, pr = ang.get(kat.pk, 0), real.get(kat.pk, 0), proses.get(kat.pk, 0)
        baris.append({"kategori": kat, "anggaran": a, "realisasi": r, "proses": pr,
                      "sisa": a - r, "persen": round(r * 100 / a) if a else None})
        tot["anggaran"] += a
        tot["realisasi"] += r
        tot["proses"] += pr
    tot["sisa"] = tot["anggaran"] - tot["realisasi"]
    tot["persen"] = round(tot["realisasi"] * 100 / tot["anggaran"]) if tot["anggaran"] else None
    return baris, tot


# ------------------------------------------------------ Pengendalian anggaran

AMBANG_WASPADA = 80   # persen anggaran terserap -> peringatan kuning
AMBANG_BATAS = 100    # persen anggaran terserap -> peringatan merah


def level_serapan(realisasi, anggaran):
    """None (aman), 'warning' (>= 80%), 'danger' (>= 100% atau tanpa anggaran)."""
    if anggaran <= 0:
        return "danger" if realisasi > 0 else None
    if realisasi * 100 >= AMBANG_BATAS * anggaran:
        return "danger"
    if realisasi * 100 >= AMBANG_WASPADA * anggaran:
        return "warning"
    return None


def peringatan_kegiatan(kegiatan, rekap=None, tot=None):
    """Daftar peringatan anggaran/dana kegiatan: [{level, teks}] (merah lebih dulu)."""
    if rekap is None:
        rekap, tot = realisasi_kegiatan(kegiatan)
    hasil = []
    for b in rekap:
        lv = level_serapan(b["realisasi"], b["anggaran"])
        if b["anggaran"] <= 0 and (b["realisasi"] > 0 or b["proses"] > 0):
            hasil.append({"level": "danger", "teks":
                          f"Kategori {b['kategori'].nama} tidak ada di RAB tetapi sudah ada pengeluaran."})
        elif lv == "danger":
            kata = "melampaui" if b["realisasi"] > b["anggaran"] else "mencapai"
            hasil.append({"level": "danger", "teks":
                          f"Kategori {b['kategori'].nama} {kata} 100% anggaran ({b['persen']}%)."})
        elif lv == "warning":
            hasil.append({"level": "warning", "teks":
                          f"Kategori {b['kategori'].nama} sudah {b['persen']}% dari anggaran "
                          f"(batas peringatan {AMBANG_WASPADA}%)."})
    if tot["anggaran"] > 0:
        lv = level_serapan(tot["realisasi"], tot["anggaran"])
        if lv:
            hasil.append({"level": lv, "teks":
                          f"Total anggaran kegiatan terserap {tot['persen']}%."})
    for ks in kegiatan.sumber_dana_list.select_related("sumber_dana"):
        r = ringkas_sumber(ks)
        if r["saldo"] < 0:
            hasil.append({"level": "danger", "teks":
                          f"Saldo {ks.sumber_dana.nama} negatif ({r['saldo']:,}).".replace(",", ".")})
    hasil.sort(key=lambda h: 0 if h["level"] == "danger" else 1)
    return hasil


def ringkasan_kegiatan(kegiatan):
    """Angka-angka pengendalian satu kegiatan untuk halaman kontrol."""
    rekap, tot = realisasi_kegiatan(kegiatan)
    sumber = []
    for ks in kegiatan.sumber_dana_list.select_related("sumber_dana"):
        r = ringkas_sumber(ks)
        r["nama"] = ks.sumber_dana.nama
        sumber.append(r)
    rab = rab_berlaku(kegiatan)
    return {
        "rab": rab, "rekap": rekap, "tot": tot, "sumber": sumber,
        "rencana": sum(s["rencana"] for s in sumber),
        "diterima": sum(s["diterima"] for s in sumber),
        "saldo_dana": sum(s["saldo"] for s in sumber),
        "peringatan": peringatan_kegiatan(kegiatan, rekap, tot),
    }


def kontrol_semua(kegiatan_qs):
    """Serapan anggaran semua kegiatan aktif berRAB, tertinggi lebih dulu."""
    kegiatan = list(kegiatan_qs)
    ids = [k.pk for k in kegiatan]
    if not ids:
        return []
    # Ambil versi berlaku dan jumlah transaksi sekaligus untuk seluruh kegiatan.
    rab_per_kegiatan = {}
    for kid, rid in RAB.objects.filter(
            kegiatan_id__in=ids, status=RAB.Status.DISETUJUI
    ).order_by("kegiatan_id", "-versi").values_list("kegiatan_id", "pk"):
        rab_per_kegiatan.setdefault(kid, rid)
    anggaran = dict(RABItem.objects.filter(rab_id__in=rab_per_kegiatan.values())
                    .values("rab_id").annotate(s=Sum("jumlah")).values_list("rab_id", "s"))
    realisasi = dict(Pengeluaran.objects.filter(
        kegiatan_id__in=ids, status=Pengeluaran.Status.TERVERIFIKASI
    ).values("kegiatan_id").annotate(s=Sum("nominal")).values_list("kegiatan_id", "s"))
    hasil = []
    for k in kegiatan:
        ang = anggaran.get(rab_per_kegiatan.get(k.pk), 0) or 0
        if ang <= 0:
            continue
        real = realisasi.get(k.pk, 0) or 0
        hasil.append({"k": k, "anggaran": ang, "realisasi": real,
                      "persen": round(real * 100 / ang), "level": level_serapan(real, ang)})
    hasil.sort(key=lambda x: -x["persen"])
    return hasil


def arus_bulanan(kegiatan_qs, jumlah_bulan=6, tahun=None):
    """Penerimaan vs pengeluaran terverifikasi per bulan untuk beberapa bulan terakhir."""
    from django.db.models.functions import TruncMonth
    from django.utils import timezone
    from datetime import date
    if tahun:
        bulan = [(tahun, m) for m in range(1, 13)]
    else:
        hari_ini = timezone.localdate()
        bulan = []
        y, m = hari_ini.year, hari_ini.month
        for _ in range(jumlah_bulan):
            bulan.append((y, m))
            m -= 1
            if m == 0:
                y, m = y - 1, 12
        bulan.reverse()
    awal = date(bulan[0][0], bulan[0][1], 1)

    def per_bulan(model, status):
        d = {}
        for row in model.objects.filter(kegiatan__in=kegiatan_qs, status=status,
                                        tanggal__gte=awal).annotate(b=TruncMonth("tanggal")
                                        ).values("b").annotate(s=Sum("nominal")):
            d[(row["b"].year, row["b"].month)] = row["s"]
        return d
    masuk = per_bulan(Penerimaan, Penerimaan.Status.TERVERIFIKASI)
    keluar = per_bulan(Pengeluaran, Pengeluaran.Status.TERVERIFIKASI)
    nama = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
    return {"label": [f"{nama[m - 1]} {y}" for y, m in bulan],
            "penerimaan": [masuk.get(b, 0) for b in bulan],
            "pengeluaran": [keluar.get(b, 0) for b in bulan]}


def pengeluaran_per_kategori(kegiatan_qs, batas=6):
    """Komposisi pengeluaran terverifikasi per kategori belanja (untuk grafik donat).

    Kategori di luar `batas` teratas digabung menjadi "Lainnya"."""
    baris = (Pengeluaran.objects
             .filter(kegiatan__in=kegiatan_qs, status=Pengeluaran.Status.TERVERIFIKASI)
             .values("kategori__nama")
             .annotate(s=Sum("nominal"))
             .order_by("-s"))
    label, nilai = [], []
    for b in baris:
        label.append(b["kategori__nama"] or "Tanpa kategori")
        nilai.append(b["s"] or 0)
    if len(label) > batas:
        label = label[:batas] + ["Lainnya"]
        nilai = nilai[:batas] + [sum(nilai[batas:])]
    return {"label": label, "nilai": nilai}


def hitung_dipakai(kegiatan, tambahan=None):
    """Dana cair yang sudah terpakai: belanja langsung + uang muka yang masih/telah diserahkan.

    Belanja yang dibayar dari uang muka tidak dihitung dua kali: yang dihitung adalah yang lebih besar
    antara nominal uang muka dan total belanjanya (selesai: total belanja, sisa kembali ke bendahara).
    `tambahan` = pengeluaran (belum diajukan) yang ingin diperiksa seolah-olah sudah aktif."""
    from .models import Pengeluaran, UangMuka
    pg, um = Pengeluaran.Status, UangMuka.Status
    baris = list(Pengeluaran.objects.filter(
        kegiatan=kegiatan, status__in=[pg.MENUNGGU, pg.MENUNGGU_SETUJU, pg.TERVERIFIKASI]
    ).values_list("uang_muka_id", "nominal"))
    if tambahan is not None:
        baris.append((tambahan.uang_muka_id, tambahan.nominal))
    langsung = sum(n for u, n in baris if u is None)
    per_um = {}
    for u, n in baris:
        if u is not None:
            per_um[u] = per_um.get(u, 0) + n
    total = langsung
    dihitung = set()
    for x in UangMuka.objects.filter(kegiatan=kegiatan, status__in=[um.DISERAHKAN, um.DILAPORKAN, um.SELESAI]):
        dihitung.add(x.pk)
        belanja = per_um.get(x.pk, 0)
        total += belanja if x.status == um.SELESAI else max(x.nominal, belanja)
    total += sum(n for u, n in per_um.items() if u not in dihitung)
    return total


def dana_cair(kegiatan):
    """Dana yang sudah dicairkan ke bendahara kegiatan vs yang sudah dipakai (belanja + uang muka)."""
    from .models import Pencairan
    pc = Pencairan.Status
    cair = Pencairan.objects.filter(kegiatan=kegiatan, status=pc.DICAIRKAN).aggregate(
        t=Sum("nominal"))["t"] or 0
    proses = Pencairan.objects.filter(kegiatan=kegiatan, status__in=[pc.DIAJUKAN, pc.DISETUJUI]).aggregate(
        t=Sum("nominal"))["t"] or 0
    dipakai = hitung_dipakai(kegiatan)
    return {"cair": cair, "proses": proses, "dipakai": dipakai, "sisa": cair - dipakai}
