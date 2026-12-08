from datetime import date

from django.urls import reverse

from .alur_pengeluaran import jalankan_aksi_pengeluaran
from .keuangan import (
    arus_bulanan, kontrol_semua, level_serapan, peringatan_kegiatan, ringkasan_kegiatan,
)
from .models import Notifikasi
from .test_pengeluaran import PengeluaranDasar


class LevelSerapanTest(PengeluaranDasar):
    def test_ambang(self):
        self.assertIsNone(level_serapan(79, 100))
        self.assertEqual(level_serapan(80, 100), "warning")
        self.assertEqual(level_serapan(99, 100), "warning")
        self.assertEqual(level_serapan(100, 100), "danger")
        self.assertEqual(level_serapan(130, 100), "danger")
        self.assertEqual(level_serapan(1, 0), "danger")
        self.assertIsNone(level_serapan(0, 0))


class PeringatanTest(PengeluaranDasar):
    def test_tanpa_pengeluaran_tidak_ada_peringatan(self):
        self.assertEqual(peringatan_kegiatan(self.k), [])

    def test_80_persen_kuning_100_persen_merah(self):
        self.terima()
        self.selesai(nominal=20_000)  # 80% dari 25.000 (K01)
        w = peringatan_kegiatan(self.k)
        self.assertTrue(any(h["level"] == "warning" and "80%" in h["teks"] or "sudah 80%" in h["teks"]
                            for h in w))
        self.assertFalse(any(h["level"] == "danger" for h in w))
        self.selesai(nominal=5_000)  # 100%
        w = peringatan_kegiatan(self.k)
        self.assertTrue(any(h["level"] == "danger" for h in w))
        self.assertEqual(w[0]["level"], "danger")  # merah lebih dulu

    def test_notifikasi_saat_menembus_ambang(self):
        self.terima()
        Notifikasi.objects.all().delete()
        self.selesai(nominal=20_000)
        n = Notifikasi.objects.filter(pesan__startswith="PERINGATAN ANGGARAN")
        self.assertTrue(n.filter(pengguna=self.panitia).exists())
        self.assertTrue(n.filter(pengguna=self.pimpinan).exists())
        self.assertIn("80%", n.first().pesan)
        banyak = n.count()
        self.selesai(nominal=1_000)  # 84%: tidak menembus ambang baru
        self.assertEqual(Notifikasi.objects.filter(pesan__startswith="PERINGATAN ANGGARAN").count(), banyak)
        self.selesai(nominal=4_000)  # 100%
        self.assertTrue(Notifikasi.objects.filter(pesan__contains="100%").exists())

    def test_ringkasan_dan_kontrol_semua(self):
        self.terima()
        self.selesai(nominal=10_000)
        r = ringkasan_kegiatan(self.k)
        self.assertEqual(r["tot"]["anggaran"], 125_000)
        self.assertEqual(r["tot"]["realisasi"], 10_000)
        self.assertEqual(r["diterima"], 500_000)
        self.assertEqual(r["saldo_dana"], 490_000)
        x = kontrol_semua(type(self.k).objects.filter(pk=self.k.pk))
        self.assertEqual(len(x), 1)
        self.assertEqual(x[0]["persen"], 8)
        self.assertIsNone(x[0]["level"])

    def test_arus_bulanan(self):
        self.terima(nominal=500_000)
        self.selesai(nominal=10_000)
        a = arus_bulanan(type(self.k).objects.filter(pk=self.k.pk))
        self.assertEqual(len(a["label"]), 6)
        self.assertEqual(a["penerimaan"][-1], 500_000)
        self.assertEqual(a["pengeluaran"][-1], 10_000)


class HalamanKontrolTest(PengeluaranDasar):
    def test_halaman_tampil_untuk_semua_peran(self):
        self.terima()
        self.selesai(nominal=21_000)
        url = reverse("kontrol_kegiatan", args=[self.k.pk])
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, u.peran)
            self.assertContains(r, "Kontrol Anggaran")
            self.assertContains(r, "grafikKategori")
            self.assertContains(r, "84%")

    def test_panitia_lain_404(self):
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("kontrol_kegiatan", args=[self.k.pk])).status_code, 404)

    def test_beranda_menampilkan_kontrol_dan_grafik(self):
        self.terima()
        self.selesai(nominal=10_000)
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            r = self.client.get(reverse("dashboard"))
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, "grafikArus")
        self.masuk(self.panitia)
        self.assertContains(self.client.get(reverse("dashboard")), self.k.kode)

    def test_beranda_tanpa_data_tetap_tampil(self):
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_kegiatan_tanpa_rab_disetujui(self):
        k2 = self.keg()
        self.masuk(self.panitia)
        r = self.client.get(reverse("kontrol_kegiatan", args=[k2.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "belum disetujui")
