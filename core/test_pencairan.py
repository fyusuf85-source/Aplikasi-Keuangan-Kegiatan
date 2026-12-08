from datetime import date

from django.urls import reverse

from .alur import AlurError
from .alur_lpj import buat_lpj, masalah_kesiapan
from .alur_pencairan import buat_pencairan, jalankan_aksi_pencairan, masalah_pengajuan
from .alur_pengeluaran import jalankan_aksi_pengeluaran
from .keuangan import dana_cair
from .models import Pencairan
from .test_pengeluaran import PengeluaranDasar

P = Pencairan.Status


class PencairanDasar(PengeluaranDasar):
    """self.panitia = Bendahara Kegiatan, self.ketua = Ketua Panitia, self.keuangan = Bendahara Pesantren."""

    def setUp(self):
        super().setUp()
        Pencairan.objects.filter(kegiatan=self.k).delete()  # mulai tanpa dana cair
        self.terima(500_000)

    def minta(self, nominal=50_000, user=None):
        return buat_pencairan(self.k, user or self.panitia, nominal, "Belanja konsumsi tahap 1",
                              date(2026, 12, 1))

    def cair(self, nominal=50_000):
        c = self.minta(nominal)
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        jalankan_aksi_pencairan(c.pk, "setujui", self.ketua)
        jalankan_aksi_pencairan(c.pk, "cairkan", self.keuangan, kas=self.tunai)
        c.refresh_from_db()
        return c


class AlurPencairanTest(PencairanDasar):
    def test_nomor_dan_tahap(self):
        a, b = self.minta(), self.minta()
        self.assertRegex(a.nomor, r"^CAIR-\d{4}-KGT\d{3}-0001$")
        self.assertEqual((a.tahap, b.tahap), (1, 2))

    def test_hanya_bendahara_boleh_membuat(self):
        for u in (self.ketua, self.keuangan, self.pimpinan, self.panitia2):
            with self.assertRaises(AlurError):
                self.minta(user=u)

    def test_alur_penuh(self):
        c = self.cair(50_000)
        self.assertEqual(c.status, P.DICAIRKAN)
        self.assertEqual(c.kas, self.tunai)
        self.assertEqual(dana_cair(self.k)["cair"], 50_000)

    def test_pemisahan_tugas_dan_wewenang(self):
        c = self.minta()
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "setujui", self.panitia)  # bukan ketua
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "setujui", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "cairkan", self.keuangan, kas=self.tunai)  # belum disetujui
        jalankan_aksi_pencairan(c.pk, "setujui", self.ketua)
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "cairkan", self.panitia, kas=self.tunai)  # tanpa izin
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "cairkan", self.keuangan)  # kas wajib dipilih

    def test_kembalikan_wajib_alasan_dan_bisa_diedit(self):
        c = self.minta()
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "kembalikan_ketua", self.ketua, "")
        jalankan_aksi_pencairan(c.pk, "kembalikan_ketua", self.ketua, "Nominal terlalu besar")
        c.refresh_from_db()
        self.assertEqual(c.status, P.DIKEMBALIKAN)
        self.assertTrue(c.bisa_diedit)
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)

    def test_keuangan_bisa_mengembalikan(self):
        c = self.minta()
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        jalankan_aksi_pencairan(c.pk, "setujui", self.ketua)
        jalankan_aksi_pencairan(c.pk, "kembalikan_keuangan", self.keuangan, "Kas belum ada")
        c.refresh_from_db()
        self.assertEqual(c.status, P.DIKEMBALIKAN)

    def test_batas_rab_dan_akumulasi(self):
        c = self.minta(200_000)  # RAB hanya 125.000
        self.assertTrue(masalah_pengajuan(c))
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        self.cair(100_000)
        c2 = self.minta(30_000)  # 100.000 + 30.000 > 125.000
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c2.pk, "ajukan", self.panitia)
        c3 = self.minta(25_000)
        jalankan_aksi_pencairan(c3.pk, "ajukan", self.panitia)

    def test_batas_dana_diterima(self):
        from .models import Penerimaan
        Penerimaan.objects.filter(kegiatan=self.k).update(nominal=20_000)
        c = self.minta(50_000)
        with self.assertRaises(AlurError):
            jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)

    def test_lpj_menunggu_pencairan_selesai(self):
        self.cair(50_000)
        c = self.minta(10_000)
        jalankan_aksi_pencairan(c.pk, "ajukan", self.panitia)
        lpj = buat_lpj(self.k, self.panitia)
        self.assertTrue(any("pencairan" in m for m in masalah_kesiapan(lpj)))


class BatasBelanjaTest(PencairanDasar):
    def test_pengeluaran_tanpa_dana_cair_ditolak(self):
        p = self.buat(nominal=10_000)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)

    def test_pengeluaran_dibatasi_dana_cair(self):
        self.cair(50_000)
        a = self.buat(nominal=20_000)
        jalankan_aksi_pengeluaran(a.pk, "ajukan", self.panitia)
        b = self.buat(nominal=40_000)  # sisa dana cair 30.000
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(b.pk, "ajukan", self.panitia)
        c = self.buat(nominal=30_000)
        jalankan_aksi_pengeluaran(c.pk, "ajukan", self.panitia)
        self.assertEqual(dana_cair(self.k)["sisa"], 0)

    def test_pengeluaran_disetujui_ketua_tanpa_keuangan(self):
        self.cair(50_000)
        p = self.buat(nominal=10_000)
        jalankan_aksi_pengeluaran(p.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.keuangan)
        jalankan_aksi_pengeluaran(p.pk, "verifikasi", self.ketua)
        p.refresh_from_db()
        self.assertEqual(p.status, "terverifikasi")

    def test_hanya_bendahara_boleh_mengajukan_pengeluaran(self):
        self.cair(50_000)
        p = self.buat(nominal=10_000)
        with self.assertRaises(AlurError):
            jalankan_aksi_pengeluaran(p.pk, "ajukan", self.ketua)


class HalamanPencairanTest(PencairanDasar):
    def test_halaman_tampil(self):
        c = self.minta()
        for u in (self.panitia, self.ketua, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            for url in (reverse("pencairan_list", args=[self.k.pk]),
                        reverse("pencairan_detail", args=[c.pk])):
                self.assertEqual(self.client.get(url).status_code, 200, (u.username, url))
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("pencairan_baru", args=[self.k.pk])).status_code, 200)

    def test_panitia_lain_404(self):
        c = self.minta()
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("pencairan_detail", args=[c.pk])).status_code, 404)

    def test_form_dan_aksi_lewat_halaman(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("pencairan_baru", args=[self.k.pk]), {
            "nominal": "40000", "tanggal_dibutuhkan": "2026-12-01", "keperluan": "Belanja tahap satu"})
        self.assertEqual(r.status_code, 302)
        c = Pencairan.objects.get(kegiatan=self.k)
        self.client.post(reverse("pencairan_aksi", args=[c.pk]), {"aksi": "ajukan"})
        self.masuk(self.ketua)
        self.assertContains(self.client.get(reverse("dashboard")), c.nomor)
        self.client.post(reverse("pencairan_aksi", args=[c.pk]), {"aksi": "setujui"})
        self.masuk(self.keuangan)
        self.assertContains(self.client.get(reverse("dashboard")), c.nomor)
        self.client.post(reverse("pencairan_aksi", args=[c.pk]), {"aksi": "cairkan", "kas": self.tunai.pk})
        c.refresh_from_db()
        self.assertEqual(c.status, P.DICAIRKAN)

    def test_ketua_tidak_boleh_membuat(self):
        self.masuk(self.ketua)
        r = self.client.post(reverse("pencairan_baru", args=[self.k.pk]), {
            "nominal": "40000", "tanggal_dibutuhkan": "2026-12-01", "keperluan": "Belanja tahap satu"})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Pencairan.objects.filter(kegiatan=self.k).exists())


class BendaharaTest(PencairanDasar):
    def test_tunjuk_dan_cabut(self):
        from .models import KegiatanPanitia
        a = KegiatanPanitia.objects.create(kegiatan=self.k, pengguna=self.panitia2)
        self.masuk(self.panitia)
        url = reverse("panitia_bendahara", args=[self.k.pk, a.pk])
        self.client.post(url)
        a.refresh_from_db()
        self.assertTrue(a.bendahara)
        self.client.post(url)
        a.refresh_from_db()
        self.assertFalse(a.bendahara)
