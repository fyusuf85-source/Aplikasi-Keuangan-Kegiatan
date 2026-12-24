from datetime import date

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (
    FavoritKegiatan, FilterLaporanTersimpan, HargaAcuan, JenisKegiatan, Kegiatan,
    KategoriBelanja, Pengguna, Peran, RAB, UangMuka,
)


class FiturTambahanTest(TestCase):
    def setUp(self):
        call_command("siapkan_data", verbosity=0)
        self.user = Pengguna.objects.create_user("uji_fitur", password="Sandi-Uji-2026!", peran=Peran.ADMIN)
        self.client.force_login(self.user)
        jenis = JenisKegiatan.objects.first()
        self.k = Kegiatan.objects.create(nama="Wisuda", jenis=jenis, ketua=self.user,
            dibuat_oleh=self.user, tanggal_mulai=date(2026, 12, 1),
            tanggal_selesai=date(2026, 12, 20), tahun_anggaran=2026, status=Kegiatan.Status.AKTIF)

    def test_favorit_tambah_filter_hapus(self):
        url = reverse("favorit_ubah", args=[self.k.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertTrue(FavoritKegiatan.objects.filter(pengguna=self.user, kegiatan=self.k).exists())
        halaman = self.client.get(reverse("kegiatan_list"), {"favorit": "1"})
        self.assertContains(halaman, "Wisuda")
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(FavoritKegiatan.objects.filter(pengguna=self.user, kegiatan=self.k).exists())

    def test_kalender_tenggat(self):
        UangMuka.objects.create(kegiatan=self.k, penerima_nama="Penerima uji", nominal=1000,
            keperluan="Konsumsi", dibuat_oleh=self.user, status=UangMuka.Status.DISERAHKAN,
            batas_lapor=date(2026, 12, 10))
        halaman = self.client.get(reverse("kalender_tenggat"), {"tahun": 2026, "bulan": 12})
        self.assertContains(halaman, "Desember 2026")
        self.assertContains(halaman, "Laporan uang muka")
        self.assertContains(halaman, "Wisuda")
        self.assertEqual(self.client.get(reverse("kalender_tenggat"), {"tahun": "x"}).status_code, 200)

    def test_harga_acuan_masuk_rab(self):
        kategori = KategoriBelanja.objects.exclude(kode="K99").first()
        respons = self.client.post(reverse("harga_acuan_baru"), {
            "kategori": kategori.pk, "nama": "Nasi kotak", "satuan": "porsi",
            "harga": 25000, "tahun": 2026, "sumber": "Daftar internal", "aktif": "on"})
        self.assertEqual(respons.status_code, 302)
        self.assertTrue(HargaAcuan.objects.filter(nama="Nasi kotak").exists())
        panitia = Pengguna.objects.create_user("panitia_uji", password="Sandi-Uji-2026!", peran=Peran.PANITIA)
        self.k.ketua = panitia
        self.k.dibuat_oleh = panitia
        self.k.save()
        self.client.force_login(panitia)
        rab = RAB.objects.create(kegiatan=self.k, versi=1, dibuat_oleh=panitia)
        halaman = self.client.get(reverse("rab_ubah", args=[rab.pk]))
        self.assertContains(halaman, "Nasi kotak")
        self.assertContains(halaman, "data-harga-acuan")

    def test_filter_laporan_tersimpan(self):
        url = reverse("filter_laporan_simpan", args=["rab"])
        respons = self.client.post(url, {"nama": "Rekap 2026", "query": "tahun=2026"})
        self.assertEqual(respons.status_code, 302)
        f = FilterLaporanTersimpan.objects.get(pengguna=self.user, nama="Rekap 2026")
        self.assertEqual(f.parameter["tahun"], 2026)
        self.assertContains(self.client.get(reverse("laporan_index")), "Rekap 2026")
        self.assertEqual(self.client.post(reverse("filter_laporan_hapus", args=[f.pk])).status_code, 302)
        self.assertFalse(FilterLaporanTersimpan.objects.filter(pk=f.pk).exists())

    def test_halaman_arsip_memuat_pratinjau(self):
        halaman = self.client.get(reverse("arsip_list"))
        self.assertContains(halaman, "pratinjauDokumen")
        self.assertContains(halaman, "pratinjau.js")
