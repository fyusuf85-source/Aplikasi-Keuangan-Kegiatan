"""Pengujian akhir: pembatasan login, pengamanan, dan uji keliling semua halaman tiap peran."""
from django.test import override_settings
from django.urls import reverse

from .models import AuditLog, Pengguna
from .test_lpj import LPJDasar
from .tests import SANDI


class LoginDikunciTest(LPJDasar):
    def test_lima_gagal_mengunci_akun(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "admin1", "password": "salah"})
        r = self.client.post(reverse("login"), {"username": "admin1", "password": SANDI})
        self.assertEqual(r.status_code, 200)  # tidak diarahkan = tidak berhasil masuk
        self.assertContains(r, "Terlalu banyak percobaan")
        self.assertTrue(AuditLog.objects.filter(aksi="login_dikunci").exists())

    def test_akun_lain_tidak_terpengaruh(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "admin1", "password": "salah"})
        r = self.client.post(reverse("login"), {"username": "panitia1", "password": SANDI})
        self.assertEqual(r.status_code, 302)

    def test_gagal_sedikit_masih_boleh_masuk(self):
        for _ in range(4):
            self.client.post(reverse("login"), {"username": "admin1", "password": "salah"})
        r = self.client.post(reverse("login"), {"username": "admin1", "password": SANDI})
        self.assertEqual(r.status_code, 302)


class KelilingHalamanTest(LPJDasar):
    """Setiap halaman dibuka oleh setiap peran: tidak boleh ada galat server (500)."""

    def daftar(self):
        k = self.k.pk
        return [
            ("dashboard", []), ("kegiatan_list", []), ("kegiatan_detail", [k]),
            ("kegiatan_baru", []), ("kegiatan_ubah", [k]), ("pendanaan", [k]),
            ("penerimaan_list", [k]), ("penerimaan_baru", [k]), ("pengeluaran_list", [k]),
            ("pengeluaran_baru", [k]), ("kontrol_kegiatan", [k]), ("lpj_detail", [k]),
            ("pencairan_list", [k]), ("pencairan_baru", [k]),
            ("uang_muka_list", [k]), ("uang_muka_baru", [k]),
            ("lpj_ubah", [k]), ("arsip_list", []), ("dokumen_unggah", [k]),
            ("kop_pengaturan", []), ("laporan_index", []), ("kas_list", []),
            ("kas_detail", [self.tunai.pk]), ("transfer_baru", []), ("notifikasi_list", []), ("panduan", []), ("template_list", []), ("tutup_buku_list", []), ("tutup_buku_detail", [2026]),
            ("pengguna_list", []), ("hak_akses", []), ("audit_list", []),
            ("ganti_sandi", []), ("master_list", ["sumber-dana"]),
            ("rab_detail", [self.rab.pk]), ("rab_cetak", [self.rab.pk]),
            ("rab_pdf", [self.rab.pk]), ("rab_banding", [self.rab.pk]),
        ]

    def test_tidak_ada_galat_server(self):
        for u in (self.admin, self.panitia, self.keuangan, self.pimpinan, self.panitia2):
            self.masuk(u)
            for nama, args in self.daftar():
                r = self.client.get(reverse(nama, args=args))
                self.assertLess(r.status_code, 500, (u.username, nama, r.status_code))
                self.assertIn(r.status_code, (200, 302, 403, 404), (u.username, nama))

    def test_semua_laporan_dan_unduhan(self):
        from .laporan import JENIS as LAPORAN
        for u in (self.admin, self.keuangan, self.pimpinan, self.panitia):
            self.masuk(u)
            for kode in LAPORAN:
                for nama in ("laporan_tampil", "laporan_unduh"):
                    extra = {"format": "pdf"} if nama == "laporan_unduh" else {}
                    r = self.client.get(reverse(nama, args=[kode]), extra)
                    self.assertLess(r.status_code, 500, (u.username, kode, nama))
                if u == self.keuangan:
                    r = self.client.get(reverse("laporan_unduh", args=[kode]), {"format": "xlsx"})
                    self.assertLess(r.status_code, 500, (kode, "xlsx"))

    def test_belum_login_semua_diarahkan(self):
        for nama, args in self.daftar():
            r = self.client.get(reverse(nama, args=args))
            self.assertEqual(r.status_code, 302, nama)
            self.assertIn(reverse("login"), r["Location"], nama)

    def test_aksi_hanya_post(self):
        self.masuk(self.panitia)
        for nama in ("lpj_buat", "lpj_aksi"):
            r = self.client.get(reverse(nama, args=[self.k.pk]))
            self.assertIn(r.status_code, (302, 405), nama)


class KeamananDasarTest(LPJDasar):
    def test_header_keamanan(self):
        self.masuk(self.panitia)
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")

    def test_berkas_bukti_tidak_bisa_dibuka_panitia_lain(self):
        from .models import Dokumen
        d = Dokumen.objects.filter(kegiatan=self.k).first()
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("dokumen_unduh", args=[d.pk])).status_code, 404)
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("dokumen_unduh", args=[d.pk])).status_code, 200)

    def test_pengguna_nonaktif_tidak_bisa_masuk(self):
        Pengguna.objects.filter(username="panitia1").update(is_active=False)
        r = self.client.post(reverse("login"), {"username": "panitia1", "password": SANDI})
        self.assertEqual(r.status_code, 200)

    def test_csrf_ditegakkan(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.panitia)
        r = c.post(reverse("lpj_buat", args=[self.k.pk]))
        self.assertEqual(r.status_code, 403)
