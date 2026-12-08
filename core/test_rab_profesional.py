from decimal import Decimal

from django.urls import reverse

from .alur import AlurError, buat_rab
from .models import AuditLog, RAB, RABItem
from .rab_tools import bandingkan, dokumen_rab, rab_sumber_salinan, salin_dari
from .test_kegiatan_rab import Dasar


class KeteranganDanDokumenTest(Dasar):
    def setUp(self):
        super().setUp()
        self.rab = self.rab_siap()
        i = self.rab.items.first()
        i.keterangan = "2 hari x 50 orang"
        i.save()

    def test_versi_baru_menyalin_keterangan(self):
        self.proses_sampai_disetujui(self.rab)
        v2 = buat_rab(self.rab.kegiatan, self.panitia)
        self.assertTrue(v2.items.filter(keterangan="2 hari x 50 orang").exists())

    def test_dokumen_rab_isi_dan_draft(self):
        dok = dokumen_rab(self.rab)
        self.assertIn("DRAFT", dok["peringatan"])
        judul = [b["judul"] for b in dok["bagian"]]
        self.assertIn("2. Rincian Anggaran Biaya", judul)
        rincian = dok["bagian"][1]
        self.assertEqual(rincian["total"][6], 125_000)
        self.assertEqual(len(rincian["baris"]), 2)
        self.assertTrue(all(len(r) == len(rincian["kolom"]) for r in rincian["baris"]))
        self.assertEqual(rincian["baris"][0][3], "2,5")  # volume tampil rapi
        self.assertEqual(len(dok["ttd"]), 4)

    def test_dokumen_rab_disetujui_tanpa_peringatan(self):
        self.proses_sampai_disetujui(self.rab)
        dok = dokumen_rab(self.rab)
        self.assertEqual(dok["peringatan"], "")
        self.assertEqual(dok["ttd"][3]["nama"], self.pimpinan.nama_tampil)

    def test_pdf_diunduh_dan_dicatat(self):
        self.masuk(self.panitia)
        r = self.client.get(reverse("rab_pdf", args=[self.rab.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertTrue(AuditLog.objects.filter(aksi="unduh_rab").exists())

    def test_pdf_panitia_lain_404(self):
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("rab_pdf", args=[self.rab.pk])).status_code, 404)

    def test_formulir_menyimpan_keterangan(self):
        self.masuk(self.panitia)
        i = self.rab.items.order_by("id").first()
        data = {"items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "1",
                "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
                "items-0-id": i.pk, "items-0-rab": self.rab.pk, "items-0-kategori": i.kategori_id,
                "items-0-uraian": i.uraian, "items-0-volume": "2.5", "items-0-satuan": "porsi",
                "items-0-harga_satuan": "10000", "items-0-keterangan": "Catatan baru",
                "rab-catatan": "", "rab-persen_tak_terduga": "0"}
        r = self.client.post(reverse("rab_ubah", args=[self.rab.pk]), data)
        self.assertEqual(r.status_code, 302)
        i.refresh_from_db()
        self.assertEqual(i.keterangan, "Catatan baru")


class BandingTest(Dasar):
    def test_perbandingan_versi(self):
        v1 = self.rab_siap()
        self.proses_sampai_disetujui(v1)
        v2 = buat_rab(v1.kegiatan, self.panitia)
        nasi = v2.items.get(uraian="Nasi kotak")
        nasi.volume = Decimal("5")
        nasi.save()
        v2.items.get(uraian="Spanduk").delete()
        RABItem.objects.create(rab=v2, kategori=self.kat1, uraian="Air mineral",
                               volume=Decimal("10"), satuan="dus", harga_satuan=20000)
        v2.hitung_ulang()
        h = bandingkan(v1, v2)
        self.assertEqual(h["ringkas"], {"berubah": 1, "baru": 1, "dihapus": 1, "tetap": 0})
        self.assertEqual(h["selisih"], v2.total - v1.total)
        self.assertEqual(h["selisih"], (50_000 + 200_000) - 125_000)
        by = {r["uraian"]: r for r in h["baris"]}
        self.assertEqual(by["Nasi kotak"]["selisih"], 25_000)
        self.assertEqual(by["Spanduk"]["status"], "dihapus")
        self.assertEqual(by["Air mineral"]["status"], "baru")

    def test_tanpa_perubahan_semua_tetap(self):
        v1 = self.rab_siap()
        self.proses_sampai_disetujui(v1)
        v2 = buat_rab(v1.kegiatan, self.panitia)
        h = bandingkan(v1, v2)
        self.assertEqual(h["ringkas"]["tetap"], 2)
        self.assertEqual(h["selisih"], 0)

    def test_halaman_banding(self):
        v1 = self.rab_siap()
        self.proses_sampai_disetujui(v1)
        v2 = buat_rab(v1.kegiatan, self.panitia)
        for u in (self.panitia, self.keuangan, self.pimpinan):
            self.masuk(u)
            r = self.client.get(reverse("rab_banding", args=[v2.pk]))
            self.assertEqual(r.status_code, 200, u.username)
        self.masuk(self.panitia)
        r = self.client.get(reverse("rab_banding", args=[v1.pk]))
        self.assertEqual(r.status_code, 302)  # versi pertama: belum ada pembanding
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("rab_banding", args=[v2.pk])).status_code, 404)


class SalinTest(Dasar):
    def test_salin_menambahkan_item(self):
        sumber = self.rab_siap()
        k2 = self.keg(nama="Dauroh Tahun Ini")
        tujuan = buat_rab(k2, self.panitia)
        n = salin_dari(tujuan, sumber, self.panitia)
        tujuan.refresh_from_db()
        self.assertEqual(n, 2)
        self.assertEqual(tujuan.total, 125_000)
        self.assertEqual(tujuan.items.count(), 2)
        self.assertTrue(AuditLog.objects.filter(aksi="salin_rab").exists())

    def test_salin_ditolak_bila_tujuan_diproses(self):
        sumber = self.rab_siap()
        k2 = self.keg(nama="Lain")
        tujuan = self.rab_siap(k2)
        from .alur import jalankan_aksi
        jalankan_aksi(tujuan.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            salin_dari(tujuan, sumber, self.panitia)

    def test_salin_butuh_izin_dan_akses(self):
        sumber = self.rab_siap()
        k2 = self.keg(nama="Lain")
        tujuan = buat_rab(k2, self.panitia)
        with self.assertRaises(AlurError):
            salin_dari(tujuan, sumber, self.keuangan)
        with self.assertRaises(AlurError):
            salin_dari(tujuan, sumber, self.panitia2)
        with self.assertRaises(AlurError):
            salin_dari(tujuan, tujuan, self.panitia)

    def test_daftar_sumber_hanya_kegiatan_yang_boleh_dilihat(self):
        sumber = self.rab_siap()
        k2 = self.keg(nama="Lain")
        daftar = rab_sumber_salinan(self.panitia, k2)
        self.assertEqual([r.pk for r in daftar], [sumber.pk])
        self.assertEqual(rab_sumber_salinan(self.panitia2, k2), [])

    def test_salin_lewat_halaman(self):
        sumber = self.rab_siap()
        k2 = self.keg(nama="Lain")
        tujuan = buat_rab(k2, self.panitia)
        self.masuk(self.panitia)
        r = self.client.get(reverse("rab_ubah", args=[tujuan.pk]))
        self.assertContains(r, "Salin rincian dari RAB kegiatan lain")
        r = self.client.post(reverse("rab_salin", args=[tujuan.pk]), {"sumber": sumber.pk})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(tujuan.items.count(), 2)


class TakTerdugaTest(Dasar):
    def setUp(self):
        super().setUp()
        self.rab = self.rab_siap()  # subtotal 125.000

    def atur(self, persen):
        self.rab.persen_tak_terduga = Decimal(str(persen))
        self.rab.save()
        return self.rab.hitung_ulang()

    def test_baris_otomatis_dan_total(self):
        self.assertEqual(self.atur(10), 137_500)
        auto = self.rab.items.get(otomatis=True)
        self.assertEqual(auto.jumlah, 12_500)
        self.assertEqual(auto.kategori.kode, "K99")
        self.atur(5)
        self.assertEqual(self.rab.items.filter(otomatis=True).count(), 1)  # tidak ganda
        self.assertEqual(self.rab.total, 131_250)
        self.assertEqual(self.atur(0), 125_000)
        self.assertFalse(self.rab.items.filter(otomatis=True).exists())

    def test_pembulatan(self):
        self.assertEqual(self.atur("2.5"), 125_000 + 3_125)

    def test_versi_baru_membawa_persen_tanpa_ganda(self):
        self.atur(10)
        self.proses_sampai_disetujui(self.rab)
        v2 = buat_rab(self.rab.kegiatan, self.panitia)
        self.assertEqual(v2.persen_tak_terduga, Decimal("10.0"))
        self.assertEqual(v2.items.count(), 3)
        self.assertEqual(v2.total, 137_500)

    def test_masuk_anggaran_kategori(self):
        from .keuangan import anggaran_kategori
        self.atur(10)
        self.proses_sampai_disetujui(self.rab)
        ang = anggaran_kategori(self.rab.kegiatan)
        kid = self.rab.items.get(otomatis=True).kategori_id
        self.assertEqual(ang[kid], 12_500)

    def test_formulir_tidak_menampilkan_baris_otomatis_dan_batas_20_persen(self):
        self.atur(10)
        self.masuk(self.panitia)
        r = self.client.get(reverse("rab_ubah", args=[self.rab.pk]))
        self.assertEqual(len(r.context["formset"].forms), 2)
        from .forms_kegiatan import CatatanRABForm
        self.assertFalse(CatatanRABForm({"persen_tak_terduga": "25", "catatan": ""}, instance=self.rab).is_valid())
        self.assertTrue(CatatanRABForm({"persen_tak_terduga": "7.5", "catatan": ""}, instance=self.rab).is_valid())

    def test_salin_melewati_baris_otomatis(self):
        self.atur(10)
        k2 = self.keg(nama="Lain")
        tujuan = buat_rab(k2, self.panitia)
        self.assertEqual(salin_dari(tujuan, self.rab, self.panitia), 2)
        tujuan.refresh_from_db()
        self.assertEqual(tujuan.total, 125_000)  # persen tujuan 0


class SeksiTest(Dasar):
    def test_rekap_per_seksi_di_dokumen(self):
        rab = self.rab_siap()
        a, b = rab.items.order_by("id")
        a.seksi, b.seksi = "Konsumsi", "Acara"
        a.save()
        b.save()
        dok = dokumen_rab(rab)
        rinci = next(x for x in dok["bagian"] if x["judul"].startswith("2."))
        self.assertIn("Seksi", [n for n, _ in rinci["kolom"]])
        self.assertTrue(all(len(r) == len(rinci["kolom"]) for r in rinci["baris"]))
        self.assertEqual(len(rinci["total"]), len(rinci["kolom"]))
        rek = next(x for x in dok["bagian"] if "Seksi" in x["judul"])
        self.assertEqual(dict((r[0], r[1]) for r in rek["baris"]), {"Acara": 100_000, "Konsumsi": 25_000})

    def test_tanpa_seksi_tidak_ada_bagian_seksi(self):
        dok = dokumen_rab(self.rab_siap())
        self.assertFalse(any("Seksi" in x["judul"] for x in dok["bagian"]))

    def test_seksi_ikut_ke_versi_baru_dan_salinan(self):
        rab = self.rab_siap()
        i = rab.items.first()
        i.seksi = "Humas"
        i.save()
        self.proses_sampai_disetujui(rab)
        v2 = buat_rab(rab.kegiatan, self.panitia)
        self.assertTrue(v2.items.filter(seksi="Humas").exists())
        tujuan = buat_rab(self.keg(nama="Lain"), self.panitia)
        salin_dari(tujuan, rab, self.panitia)
        self.assertTrue(tujuan.items.filter(seksi="Humas").exists())


class LampiranRABTest(Dasar):
    def setUp(self):
        super().setUp()
        self.rab = self.rab_siap()

    def unggah(self, nama="penawaran.pdf", isi=b"%PDF-1.4 x", ket="Penawaran CV Maju"):
        from django.core.files.uploadedfile import SimpleUploadedFile
        f = SimpleUploadedFile(nama, isi, content_type="application/pdf")
        return self.client.post(reverse("rab_lampiran_unggah", args=[self.rab.pk]),
                                {"berkas": f, "keterangan": ket})

    def test_unggah_tampil_dan_masuk_pdf(self):
        from .models import Dokumen
        self.masuk(self.panitia)
        self.assertEqual(self.unggah().status_code, 302)
        d = Dokumen.objects.get(kegiatan=self.rab.kegiatan, jenis="lampiran_rab")
        self.assertEqual(d.objek_id, self.rab.pk)
        r = self.client.get(reverse("rab_detail", args=[self.rab.pk]))
        self.assertContains(r, "penawaran.pdf")
        dok = dokumen_rab(self.rab)
        self.assertTrue(any(x["judul"] == "Lampiran" for x in dok["bagian"]))
        self.assertEqual(self.client.get(reverse("dokumen_unduh", args=[d.pk])).status_code, 200)

    def test_hapus_hanya_saat_rab_masih_bisa_diedit(self):
        from .alur import jalankan_aksi
        from .models import Dokumen
        self.masuk(self.panitia)
        self.unggah()
        d = Dokumen.objects.get(jenis="lampiran_rab")
        jalankan_aksi(self.rab.pk, "ajukan", self.panitia)
        self.client.post(reverse("rab_lampiran_hapus", args=[d.pk]))
        self.assertTrue(Dokumen.objects.filter(pk=d.pk).exists())
        self.unggah(nama="lagi.pdf")
        self.assertEqual(Dokumen.objects.filter(jenis="lampiran_rab").count(), 1)

    def test_hapus_saat_draft(self):
        from .models import Dokumen
        self.masuk(self.panitia)
        self.unggah()
        d = Dokumen.objects.get(jenis="lampiran_rab")
        self.client.post(reverse("rab_lampiran_hapus", args=[d.pk]))
        self.assertFalse(Dokumen.objects.filter(pk=d.pk).exists())

    def test_berkas_tidak_valid_ditolak(self):
        from .models import Dokumen
        self.masuk(self.panitia)
        self.unggah(nama="virus.exe", isi=b"MZ....")
        self.assertFalse(Dokumen.objects.filter(jenis="lampiran_rab").exists())

    def test_panitia_lain_dan_keuangan_tidak_boleh(self):
        from .models import Dokumen
        self.masuk(self.panitia2)
        self.assertEqual(self.unggah().status_code, 404)
        self.masuk(self.keuangan)
        self.assertEqual(self.unggah().status_code, 403)
        self.assertFalse(Dokumen.objects.filter(jenis="lampiran_rab").exists())


class TemplateRABTest(Dasar):
    def buat(self, nama="Wisuda Santri"):
        from .rab_tools import simpan_sebagai_template
        sumber = self.rab_siap()
        return sumber, simpan_sebagai_template(sumber, nama, "Contoh baku", None, self.panitia)

    def test_simpan_dan_terapkan(self):
        from .rab_tools import terapkan_template
        sumber, t = self.buat()
        self.assertEqual(t.items.count(), 2)
        self.assertEqual(t.total, 125_000)
        self.assertTrue(AuditLog.objects.filter(aksi="buat_template_rab").exists())
        k2 = self.keg(nama="Wisuda Tahun Ini")
        tujuan = buat_rab(k2, self.panitia)
        self.assertEqual(terapkan_template(tujuan, t, self.panitia), 2)
        tujuan.refresh_from_db()
        self.assertEqual(tujuan.total, 125_000)
        self.assertTrue(AuditLog.objects.filter(aksi="pakai_template_rab").exists())

    def test_template_tidak_menyimpan_baris_tak_terduga_tetapi_persennya(self):
        from .rab_tools import simpan_sebagai_template, terapkan_template
        sumber = self.rab_siap()
        sumber.persen_tak_terduga = Decimal("10")
        sumber.save()
        sumber.hitung_ulang()
        t = simpan_sebagai_template(sumber, "Dengan Cadangan", "", None, self.panitia)
        self.assertEqual(t.items.count(), 2)
        self.assertEqual(t.persen_tak_terduga, Decimal("10"))
        tujuan = buat_rab(self.keg(nama="Baru"), self.panitia)
        terapkan_template(tujuan, t, self.panitia)
        tujuan.refresh_from_db()
        self.assertEqual(tujuan.persen_tak_terduga, Decimal("10"))
        self.assertEqual(tujuan.total, 137_500)

    def test_nama_kembar_dan_izin(self):
        from .rab_tools import simpan_sebagai_template
        sumber, t = self.buat()
        with self.assertRaises(AlurError):
            simpan_sebagai_template(sumber, "wisuda santri", "", None, self.panitia)
        with self.assertRaises(AlurError):
            simpan_sebagai_template(sumber, "Lain", "", None, self.keuangan)
        with self.assertRaises(AlurError):
            simpan_sebagai_template(sumber, "Lain", "", None, self.panitia2)

    def test_terapkan_ditolak_bila_rab_diproses(self):
        from .alur import jalankan_aksi
        from .rab_tools import terapkan_template
        sumber, t = self.buat()
        tujuan = self.rab_siap(self.keg(nama="Lain"))
        jalankan_aksi(tujuan.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            terapkan_template(tujuan, t, self.panitia)

    def test_halaman_dan_hapus(self):
        sumber, t = self.buat()
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("template_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("template_detail", args=[t.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse("rab_detail", args=[sumber.pk])), "Simpan sebagai template")
        tujuan = buat_rab(self.keg(nama="Lain"), self.panitia)
        r = self.client.get(reverse("rab_ubah", args=[tujuan.pk]))
        self.assertContains(r, "Pakai template RAB")
        r = self.client.post(reverse("rab_pakai_template", args=[tujuan.pk]), {"template": t.pk})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(tujuan.items.count(), 2)
        # keuangan tidak boleh membuka / menghapus
        self.masuk(self.keuangan)
        self.assertEqual(self.client.get(reverse("template_list")).status_code, 403)
        self.client.post(reverse("template_hapus", args=[t.pk]))
        from .models import TemplateRAB
        self.assertTrue(TemplateRAB.objects.filter(pk=t.pk).exists())
        # pembuat boleh menghapus
        self.masuk(self.panitia)
        self.client.post(reverse("template_hapus", args=[t.pk]))
        self.assertFalse(TemplateRAB.objects.filter(pk=t.pk).exists())
