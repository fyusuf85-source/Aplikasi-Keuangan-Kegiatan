from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone

from .alur import AlurError
from .alur_lpj import buat_lpj, masalah_kesiapan
from .alur_pencairan import buat_pencairan, jalankan_aksi_pencairan
from .alur_pengeluaran import jalankan_aksi_pengeluaran
from .alur_uang_muka import buat_uang_muka, jalankan_aksi_uang_muka, masalah_pengajuan
from .keuangan import dana_cair
from .kwitansi import dokumen_laporan_uang_muka, kwitansi_pengeluaran, kwitansi_uang_muka
from .models import Pencairan, Pengeluaran, UangMuka
from .terbilang import terbilang_rupiah
from .test_pengeluaran import PengeluaranDasar

U = UangMuka.Status


class TerbilangTest(PengeluaranDasar.__mro__[-2]):  # django TestCase tanpa fixture berat
    def test_contoh(self):
        self.assertEqual(terbilang_rupiah(0), "Nol rupiah")
        self.assertEqual(terbilang_rupiah(11), "Sebelas rupiah")
        self.assertEqual(terbilang_rupiah(125_000), "Seratus dua puluh lima ribu rupiah")
        self.assertEqual(terbilang_rupiah(1_000_000), "Satu juta rupiah")
        self.assertEqual(terbilang_rupiah(2_000_300_000), "Dua miliar tiga ratus ribu rupiah")
        self.assertEqual(terbilang_rupiah(1_001), "Seribu satu rupiah")


class UangMukaDasar(PengeluaranDasar):
    """self.panitia = Bendahara Kegiatan, self.ketua = Ketua Panitia; dana cair awal 10 juta."""

    def setUp(self):
        super().setUp()
        self.terima(500_000)

    def um(self, nominal=40_000, nama="Budi Santoso"):
        return buat_uang_muka(self.k, self.panitia, nama, "Seksi Konsumsi", nominal, "Belanja konsumsi hari pertama")

    def serahkan(self, nominal=40_000, nama="Budi Santoso"):
        u = self.um(nominal, nama)
        jalankan_aksi_uang_muka(u.pk, "ajukan", self.panitia)
        jalankan_aksi_uang_muka(u.pk, "setujui", self.ketua)
        jalankan_aksi_uang_muka(u.pk, "serahkan", self.panitia)
        u.refresh_from_db()
        return u

    def belanja(self, u, nominal, setujui=True):
        p = self.buat(nominal=nominal, kategori=self.kat2)
        p.uang_muka = u
        p.save()
        if setujui:
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
            jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        p.refresh_from_db()
        return p


class AlurUangMukaTest(UangMukaDasar):
    def test_nomor(self):
        self.assertRegex(self.um().nomor, r"^UM-\d{4}-KGT\d{3}-0001$")

    def test_hanya_bendahara_membuat(self):
        for u in (self.ketua, self.keuangan, self.panitia2):
            with self.assertRaises(AlurError):
                buat_uang_muka(self.k, u, "X Y Z", "", 1000, "keperluan uji")

    def test_alur_penuh_sisa_dikembalikan(self):
        u = self.serahkan(40_000)
        self.assertEqual(u.batas_lapor, u.tanggal_serah + timedelta(days=7))
        self.belanja(u, 30_000)
        with self.assertRaises(AlurError):  # sisa 10.000 belum dikonfirmasi
            jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True, catatan="Sisa dikembalikan")
        u.refresh_from_db()
        self.assertEqual((u.status, u.realisasi, u.sisa_dikembalikan, u.kekurangan_dibayar),
                         (U.DILAPORKAN, 30_000, 10_000, 0))
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u.pk, "setujui_laporan", self.panitia)
        jalankan_aksi_uang_muka(u.pk, "setujui_laporan", self.ketua)
        u.refresh_from_db()
        self.assertEqual(u.status, U.SELESAI)

    def test_kekurangan_dan_pas(self):
        u = self.serahkan(20_000)
        self.belanja(u, 25_000)
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True)
        u.refresh_from_db()
        self.assertEqual((u.sisa_dikembalikan, u.kekurangan_dibayar), (0, 5_000))
        u2 = self.serahkan(10_000, nama="Citra Dewi")
        self.belanja(u2, 10_000)
        jalankan_aksi_uang_muka(u2.pk, "laporkan", self.panitia)  # pas, tanpa konfirmasi

    def test_laporan_menunggu_belanja_final(self):
        u = self.serahkan(40_000)
        self.belanja(u, 10_000, setujui=False)  # masih draft
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True)

    def test_kembalikan_wajib_alasan(self):
        u = self.um()
        jalankan_aksi_uang_muka(u.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u.pk, "kembalikan", self.ketua, "")
        jalankan_aksi_uang_muka(u.pk, "kembalikan", self.ketua, "Nominal diturunkan")
        u.refresh_from_db()
        self.assertTrue(u.bisa_diedit)

    def test_laporan_dikembalikan_kembali_ke_diserahkan(self):
        u = self.serahkan(10_000)
        self.belanja(u, 10_000)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia)
        jalankan_aksi_uang_muka(u.pk, "kembalikan_laporan", self.ketua, "Nota kurang")
        u.refresh_from_db()
        self.assertEqual(u.status, U.DISERAHKAN)

    def test_wewenang(self):
        u = self.um()
        jalankan_aksi_uang_muka(u.pk, "ajukan", self.panitia)
        for pengguna in (self.panitia, self.keuangan, self.pimpinan):
            with self.assertRaises(AlurError):
                jalankan_aksi_uang_muka(u.pk, "setujui", pengguna)
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u.pk, "serahkan", self.panitia)  # belum disetujui


class DanaCairUangMukaTest(UangMukaDasar):
    def setUp(self):
        super().setUp()
        Pencairan.objects.filter(kegiatan=self.k).delete()
        c = buat_pencairan(self.k, self.panitia, 100_000, "Dana tahap satu", date(2026, 12, 1))
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        jalankan_aksi_pencairan(c.pk, "setujui", self.ketua)
        jalankan_aksi_pencairan(c.pk, "cairkan", self.keuangan, kas=self.tunai)

    def test_uang_muka_menahan_dana_cair(self):
        u = self.serahkan(60_000)
        self.assertEqual(dana_cair(self.k)["sisa"], 40_000)
        u2 = self.um(50_000, nama="Dina")  # melebihi sisa 40.000
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u2.pk, "ajukan", self.panitia)
        self.assertTrue(masalah_pengajuan(u2))

    def test_belanja_dari_uang_muka_tidak_dihitung_dua_kali(self):
        u = self.serahkan(60_000)
        self.belanja(u, 50_000)
        self.assertEqual(dana_cair(self.k)["dipakai"], 60_000)  # tetap nominal uang muka
        # belanja di luar uang muka masih dibatasi sisa 40.000
        p = self.buat(nominal=50_000, kategori=self.kat2)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_selesai_sisa_kembali_tersedia(self):
        u = self.serahkan(60_000)
        self.belanja(u, 50_000)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True)
        jalankan_aksi_uang_muka(u.pk, "setujui_laporan", self.ketua)
        self.assertEqual(dana_cair(self.k)["dipakai"], 50_000)
        self.assertEqual(dana_cair(self.k)["sisa"], 50_000)

    def test_belanja_melebihi_uang_muka_butuh_dana_cair(self):
        u = self.serahkan(60_000)
        p = self.buat(nominal=120_000, kategori=self.kat2)
        p.uang_muka = u
        p.save()
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_uang_muka_harus_diserahkan(self):
        u = self.um(10_000)
        p = self.buat(nominal=5_000, kategori=self.kat2)
        p.uang_muka = u
        p.save()
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_penerima_terlambat_ditahan(self):
        u = self.serahkan(10_000, nama="Budi Santoso")
        UangMuka.objects.filter(pk=u.pk).update(batas_lapor=timezone.localdate() - timedelta(days=1))
        u2 = self.um(10_000, nama="budi santoso")
        with self.assertRaises(AlurError):
            jalankan_aksi_uang_muka(u2.pk, "ajukan", self.panitia)
        u3 = self.um(10_000, nama="Orang Lain")
        jalankan_aksi_uang_muka(u3.pk, "ajukan", self.panitia)

    def test_lpj_menunggu_uang_muka_selesai(self):
        self.serahkan(10_000)
        lpj = buat_lpj(self.k, self.panitia)
        self.assertTrue(any("uang muka" in m for m in masalah_kesiapan(lpj)))


class KwitansiTest(UangMukaDasar):
    def test_data_kwitansi(self):
        u = self.serahkan(6_000_000 // 100)  # Rp60.000
        d = kwitansi_uang_muka(u)
        self.assertEqual(d["terbilang"], "Enam puluh ribu rupiah")
        self.assertFalse(d["meterai"])
        self.assertEqual(d["ttd"][0][1], "Budi Santoso")
        p = self.selesai(nominal=10_000, kategori=self.kat2)
        d2 = kwitansi_pengeluaran(p)
        self.assertEqual(d2["jumlah"], "Rp10.000")

    def test_meterai_di_atas_5_juta(self):
        from .kwitansi import _umum
        d = _umum(self.k, "K", "N", [], 5_000_001, [("A", "B")], date.today())
        self.assertTrue(d["meterai"])
        self.assertFalse(_umum(self.k, "K", "N", [], 5_000_000, [("A", "B")], date.today())["meterai"])

    def test_laporan_dokumen(self):
        u = self.serahkan(40_000)
        self.belanja(u, 30_000)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True)
        u.refresh_from_db()
        dok = dokumen_laporan_uang_muka(u)
        self.assertEqual(dok["bagian"][1]["total"][-1], 30_000)
        self.assertIn("DRAFT", dok["peringatan"])


class HalamanUangMukaTest(UangMukaDasar):
    def test_halaman_dan_pdf(self):
        u = self.serahkan(40_000)
        p = self.belanja(u, 30_000)
        jalankan_aksi_uang_muka(u.pk, "laporkan", self.panitia, konfirmasi=True)
        for pengguna in (self.panitia, self.ketua, self.keuangan, self.pimpinan, self.admin):
            self.masuk(pengguna)
            for nama, args in (("uang_muka_list", [self.k.pk]), ("uang_muka_detail", [u.pk])):
                self.assertEqual(self.client.get(reverse(nama, args=args)).status_code, 200, (pengguna.username, nama))
            for nama, args in (("uang_muka_kwitansi", [u.pk]), ("uang_muka_laporan", [u.pk]),
                               ("pengeluaran_kwitansi", [p.pk])):
                r = self.client.get(reverse(nama, args=args))
                self.assertEqual(r.status_code, 200, (pengguna.username, nama))
                self.assertTrue(r.content.startswith(b"%PDF"), nama)
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("uang_muka_baru", args=[self.k.pk])).status_code, 200)

    def test_kwitansi_belum_boleh_sebelum_disetujui(self):
        u = self.um()
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("uang_muka_kwitansi", args=[u.pk])).status_code, 302)

    def test_panitia_lain_404(self):
        u = self.um()
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("uang_muka_detail", args=[u.pk])).status_code, 404)

    def test_form_dan_aksi_lewat_halaman(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("uang_muka_baru", args=[self.k.pk]), {
            "penerima_nama": "Budi Santoso", "penerima_keterangan": "Konsumsi", "nominal": "30000",
            "keperluan": "Belanja bahan makanan"})
        self.assertEqual(r.status_code, 302)
        u = UangMuka.objects.get(kegiatan=self.k)
        self.client.post(reverse("uang_muka_aksi", args=[u.pk]), {"aksi": "ajukan"})
        self.masuk(self.ketua)
        self.assertContains(self.client.get(reverse("dashboard")), u.nomor)
        self.client.post(reverse("uang_muka_aksi", args=[u.pk]), {"aksi": "setujui"})
        self.masuk(self.panitia)
        self.client.post(reverse("uang_muka_aksi", args=[u.pk]), {"aksi": "serahkan"})
        u.refresh_from_db()
        self.assertEqual(u.status, U.DISERAHKAN)

    def test_form_pengeluaran_menampilkan_pilihan_uang_muka(self):
        u = self.serahkan(40_000)
        self.masuk(self.panitia)
        r = self.client.get(reverse("pengeluaran_baru", args=[self.k.pk]))
        self.assertContains(r, u.nomor)
