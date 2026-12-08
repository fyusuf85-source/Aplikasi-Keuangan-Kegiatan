import io
from datetime import date, timedelta

from django.urls import reverse

from .alur_dana import pasang_sumber
from .ekspor import format_nilai, ke_excel, ke_pdf, rupiah
from .laporan import JENIS, FilterLaporan, buat_laporan, jenis_tersedia
from .models import AuditLog, Pengeluaran, SumberDana
from .test_pengeluaran import PengeluaranDasar


def F(**kw):
    return FilterLaporan({k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in kw.items()})


class FormatTest(PengeluaranDasar):
    def test_format(self):
        self.assertEqual(rupiah(1500000), "Rp1.500.000")
        self.assertEqual(rupiah(-25000), "-Rp25.000")
        self.assertEqual(format_nilai(date(2026, 11, 3), "tgl"), "03-11-2026")
        self.assertEqual(format_nilai(84, "persen"), "84%")
        self.assertEqual(format_nilai(None, "persen"), "—")
        self.assertEqual(format_nilai(1234567, "angka"), "1.234.567")


class IsiLaporanTest(PengeluaranDasar):
    def setUp(self):
        super().setUp()
        self.terima(500_000)
        self.selesai(nominal=10_000)

    def lap(self, kode, user=None, **kw):
        return buat_laporan(kode, user or self.keuangan, F(**kw))

    def test_semua_laporan_terbentuk(self):
        for kode in JENIS:
            lap = self.lap(kode)
            self.assertTrue(lap["kolom"], kode)
            for r in lap["baris"]:
                self.assertEqual(len(r), len(lap["kolom"]), kode)
            if lap["total"]:
                self.assertEqual(len(lap["total"]), len(lap["kolom"]), kode)

    def test_rab(self):
        lap = self.lap("rab")
        self.assertEqual(len(lap["baris"]), 2)
        self.assertEqual(lap["total"][-1], 125_000)

    def test_penerimaan_dan_pengeluaran(self):
        self.assertEqual(self.lap("penerimaan")["total"][8], 500_000)
        self.assertEqual(self.lap("pengeluaran")["total"][8], 10_000)

    def test_realisasi(self):
        lap = self.lap("realisasi")
        total = lap["total"]
        self.assertEqual((total[2], total[3], total[5]), (125_000, 10_000, 115_000))
        k01 = [r for r in lap["baris"] if r[1] == self.kat1.nama][0]
        self.assertEqual((k01[2], k01[3], k01[6]), (25_000, 10_000, 40))

    def test_saldo_sumber_kategori_kas(self):
        self.assertEqual(self.lap("saldo")["baris"][0][5], 490_000)
        s = self.lap("sumber")["baris"][0]
        self.assertEqual((s[4], s[5], s[6]), (500_000, 10_000, 490_000))
        kat = self.lap("kategori")
        self.assertEqual(kat["total"][2], 10_000)
        kas = self.lap("kas")
        tunai = [r for r in kas["baris"] if r[0] == self.tunai.nama][0]
        self.assertEqual(tunai[-1], 1_490_000)
        self.assertEqual(tunai[2], 1_000_000)

    def test_perubahan_anggaran(self):
        lap = self.lap("perubahan")
        self.assertEqual(lap["baris"][0][3], 125_000)
        self.assertIsNone(lap["baris"][0][4])

    def test_filter_periode_dan_tahun(self):
        besok = date.today() + timedelta(days=1)
        self.assertEqual(self.lap("pengeluaran", dari=besok)["baris"], [])
        self.assertEqual(self.lap("penerimaan", dari=besok)["baris"], [])
        self.assertEqual(self.lap("saldo", tahun=1999)["baris"], [])
        self.assertEqual(len(self.lap("saldo", tahun=2026)["baris"]), 1)
        self.assertEqual(len(self.lap("pengeluaran", sampai=date.today())["baris"]), 1)

    def test_filter_kategori_dan_status(self):
        self.assertEqual(len(self.lap("pengeluaran", kategori=self.kat1.pk)["baris"]), 1)
        self.assertEqual(self.lap("pengeluaran", kategori=self.kat2.pk)["baris"], [])
        self.assertEqual(self.lap("pengeluaran", status="draft")["baris"], [])
        self.assertEqual(len(self.lap("penerimaan", status="terverifikasi")["baris"]), 1)
        self.assertEqual(self.lap("rab", status="draft")["baris"], [])

    def test_filter_sumber_memakai_bagian_alokasi(self):
        sd2 = SumberDana.objects.get(kode="SD02")
        ks2 = pasang_sumber(self.k, self.panitia, sd2, 0)
        p = self.buat(nominal=20_000, alok={self.ks: 12_000, ks2: 8_000})
        Pengeluaran.objects.filter(pk=p.pk).update(status="terverifikasi")
        lap = self.lap("pengeluaran", sumber=sd2.pk)
        self.assertEqual([r[8] for r in lap["baris"]], [8_000])
        self.assertEqual(self.lap("pengeluaran")["total"][8], 30_000)

    def test_cakupan_dibatasi_kegiatan_pengguna(self):
        for kode in ("rab", "penerimaan", "pengeluaran", "realisasi", "saldo", "sumber",
                     "kategori", "perubahan"):
            self.assertEqual(self.lap(kode, user=self.panitia2)["baris"], [], kode)


class EksporTest(PengeluaranDasar):
    def test_pdf_dan_excel_dari_laporan_nyata(self):
        self.terima(500_000)
        self.selesai(nominal=10_000)
        for kode in JENIS:
            lap = buat_laporan(kode, self.keuangan, F())
            pdf = ke_pdf(lap, "uji", "Keuangan Satu")
            self.assertTrue(pdf.startswith(b"%PDF"), kode)
            xlsx = ke_excel(lap, "uji", "Keuangan Satu")
            self.assertTrue(xlsx.startswith(b"PK"), kode)
        import openpyxl
        lap = buat_laporan("pengeluaran", self.keuangan, F())
        ws = openpyxl.load_workbook(io.BytesIO(ke_excel(lap))).active
        nilai = [c.value for r in ws.iter_rows() for c in r]
        self.assertIn(10_000, nilai)

    def test_laporan_kosong_tetap_terbentuk(self):
        lap = buat_laporan("pengeluaran", self.keuangan, F())
        self.assertTrue(ke_pdf(lap).startswith(b"%PDF"))
        self.assertTrue(ke_excel(lap).startswith(b"PK"))


class HalamanLaporanTest(PengeluaranDasar):
    def setUp(self):
        super().setUp()
        self.terima(500_000)
        self.selesai(nominal=10_000)

    def test_halaman_dan_unduh_semua_peran(self):
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            self.assertEqual(self.client.get(reverse("laporan_index")).status_code, 200)
            for kode in jenis_tersedia(u):
                r = self.client.get(reverse("laporan_tampil", args=[kode]))
                self.assertEqual(r.status_code, 200, (u.peran, kode))
                p = self.client.get(reverse("laporan_unduh", args=[kode]), {"format": "pdf"})
                self.assertEqual(p.status_code, 200)
                self.assertTrue(p.content.startswith(b"%PDF"))
                x = self.client.get(reverse("laporan_unduh", args=[kode]), {"format": "xlsx"})
                self.assertTrue(x.content.startswith(b"PK"))
                self.assertIn("attachment", x["Content-Disposition"])

    def test_pratinjau_memuat_angka(self):
        self.masuk(self.keuangan)
        r = self.client.get(reverse("laporan_tampil", args=["pengeluaran"]))
        self.assertContains(r, "Rp10.000")
        self.assertContains(r, self.k.kode)

    def test_laporan_kas_hanya_untuk_pemegang_izin(self):
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("laporan_tampil", args=["kas"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("laporan_unduh", args=["kas"])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("laporan_index")), "Laporan Kas dan Rekening")
        self.masuk(self.keuangan)
        self.assertEqual(self.client.get(reverse("laporan_tampil", args=["kas"])).status_code, 200)

    def test_jenis_tidak_dikenal_dan_format_salah(self):
        self.masuk(self.keuangan)
        self.assertEqual(self.client.get(reverse("laporan_tampil", args=["ngawur"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("laporan_unduh", args=["rab"]), {"format": "doc"}).status_code, 404)

    def test_panitia_lain_tidak_melihat_data(self):
        self.masuk(self.panitia2)
        r = self.client.get(reverse("laporan_tampil", args=["pengeluaran"]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, self.k.kode)
        self.assertContains(r, "Tidak ada data")

    def test_unduh_tercatat_di_log(self):
        self.masuk(self.keuangan)
        self.client.get(reverse("laporan_unduh", args=["saldo"]), {"format": "pdf", "tahun": 2026})
        log = AuditLog.objects.filter(aksi="unduh_laporan").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.data_sesudah, {"tahun": 2026})

    def test_menu_laporan_tampil(self):
        self.masuk(self.keuangan)
        self.assertContains(self.client.get(reverse("dashboard")), "Laporan</a>")
