from datetime import date

from django.test import TestCase
from django.urls import reverse

from .keuangan import arus_bulanan, kontrol_semua
from .models import JenisKegiatan, Kegiatan, KategoriBelanja, Pengguna, Peran, RAB, RABItem


class TampilanBaruTest(TestCase):
    def setUp(self):
        self.user = Pengguna.objects.create_user("uji_tampilan", password="Sandi-Uji-2026!", peran=Peran.ADMIN)
        self.client.force_login(self.user)

    def test_halaman_baru_dapat_dibuka(self):
        for nama in ("dashboard", "pusat_tugas", "pencarian"):
            with self.subTest(nama=nama):
                self.assertEqual(self.client.get(reverse(nama)).status_code, 200)

    def test_grafik_tahun_anggaran(self):
        data = arus_bulanan(Kegiatan.objects.none(), tahun=2024)
        self.assertEqual(len(data["label"]), 12)
        self.assertEqual(data["label"][0], "Jan 2024")
        self.assertEqual(data["label"][-1], "Des 2024")
        self.assertEqual(sum(data["penerimaan"]), 0)

    def test_pencarian_kegiatan(self):
        jenis = JenisKegiatan.objects.create(nama="Jenis uji")
        k = Kegiatan.objects.create(nama="Wisuda Uji", jenis=jenis, ketua=self.user,
            dibuat_oleh=self.user, tanggal_mulai=date(2024, 1, 1),
            tanggal_selesai=date(2024, 1, 2), tahun_anggaran=2024)
        respons = self.client.get(reverse("pencarian"), {"q": "Wisuda Uji"})
        self.assertEqual(respons.status_code, 200)
        self.assertIn(k, respons.context["kegiatan"])

    def test_kontrol_memakai_rab_berlaku(self):
        jenis = JenisKegiatan.objects.create(nama="Acara uji")
        k = Kegiatan.objects.create(nama="Acara", jenis=jenis, ketua=self.user,
            dibuat_oleh=self.user, tanggal_mulai=date(2024, 1, 1),
            tanggal_selesai=date(2024, 1, 2), tahun_anggaran=2024)
        kategori = KategoriBelanja.objects.create(kode="UJI", nama="Konsumsi")
        lama = RAB.objects.create(kegiatan=k, versi=1, status=RAB.Status.DIGANTIKAN, dibuat_oleh=self.user)
        baru = RAB.objects.create(kegiatan=k, versi=2, status=RAB.Status.DISETUJUI, dibuat_oleh=self.user)
        for rab, harga in ((lama, 100), (baru, 200)):
            RABItem.objects.create(rab=rab, kategori=kategori, uraian="Item",
                                   volume=1, satuan="paket", harga_satuan=harga)
        hasil = kontrol_semua(Kegiatan.objects.filter(pk=k.pk))
        self.assertEqual(hasil[0]["anggaran"], 200)
