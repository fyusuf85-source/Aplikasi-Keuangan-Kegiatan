from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (
    AuditLog, KategoriBelanja, Pengguna, Peran, PeranIzin, SumberDana,
)

SANDI = "Sandi-Kuat-2026!"


class DasarTest(TestCase):
    def setUp(self):
        call_command("siapkan_data", verbosity=0)
        self.admin = Pengguna.objects.create_user(
            "admin1", password=SANDI, peran=Peran.ADMIN)
        self.panitia = Pengguna.objects.create_user(
            "panitia1", password=SANDI, peran=Peran.PANITIA)

    def masuk(self, pengguna):
        self.client.force_login(pengguna)


class LoginDanAkses(DasarTest):
    def test_halaman_butuh_login(self):
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_login_berhasil_tercatat(self):
        r = self.client.post(reverse("login"), {"username": "admin1", "password": SANDI})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(AuditLog.objects.filter(aksi="masuk", nama_pengguna="admin1").exists())

    def test_login_gagal_tercatat(self):
        self.client.post(reverse("login"), {"username": "admin1", "password": "salah"})
        self.assertTrue(AuditLog.objects.filter(aksi="login_gagal").exists())

    def test_panitia_tidak_boleh_buka_master_dan_pengguna(self):
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("master_list", args=["sumber-dana"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("pengguna_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("hak_akses")).status_code, 403)
        self.assertEqual(self.client.get(reverse("audit_list")).status_code, 403)

    def test_admin_boleh_semua_halaman_tahap_1(self):
        self.masuk(self.admin)
        for nama, args in [("dashboard", []), ("pengguna_list", []), ("hak_akses", []),
                           ("audit_list", []), ("ganti_sandi", []),
                           ("master_list", ["sumber-dana"]), ("master_list", ["kategori-belanja"]),
                           ("master_list", ["kas-rekening"]), ("master_list", ["jenis-kegiatan"]),
                           ("master_list", ["unit-bidang"])]:
            r = self.client.get(reverse(nama, args=args))
            self.assertEqual(r.status_code, 200, f"{nama} {args}")

    def test_jenis_master_tidak_dikenal_404(self):
        self.masuk(self.admin)
        self.assertEqual(self.client.get(reverse("master_list", args=["ngawur"])).status_code, 404)


class DataMaster(DasarTest):
    def test_data_awal_sesuai_keputusan(self):
        self.assertEqual(KategoriBelanja.objects.count(), 9)
        self.assertEqual(SumberDana.objects.count(), 9)
        self.assertFalse(SumberDana.objects.filter(jenis_penggunaan="terbatas").exists())

    def test_tambah_kategori_tercatat_di_audit(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("master_baru", args=["kategori-belanja"]),
                             {"kode": "K98", "nama": "Uji", "aktif": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(KategoriBelanja.objects.filter(kode="K98").exists())
        self.assertTrue(AuditLog.objects.filter(aksi="tambah", objek="Kategori Belanja").exists())

    def test_ubah_mencatat_nilai_sebelum_dan_sesudah(self):
        self.masuk(self.admin)
        k = KategoriBelanja.objects.get(kode="K01")
        self.client.post(reverse("master_ubah", args=["kategori-belanja", k.pk]),
                         {"kode": "K01", "nama": "Konsumsi Baru", "aktif": "on"})
        log = AuditLog.objects.filter(aksi="ubah", objek="Kategori Belanja").first()
        self.assertEqual(log.data_sebelum["nama"], "Konsumsi")
        self.assertEqual(log.data_sesudah["nama"], "Konsumsi Baru")

    def test_nonaktifkan_bukan_hapus(self):
        self.masuk(self.admin)
        k = KategoriBelanja.objects.get(kode="K01")
        self.client.post(reverse("master_status", args=["kategori-belanja", k.pk]))
        k.refresh_from_db()
        self.assertFalse(k.aktif)
        self.assertEqual(KategoriBelanja.objects.count(), 9)

    def test_status_wajib_post(self):
        self.masuk(self.admin)
        k = KategoriBelanja.objects.get(kode="K01")
        r = self.client.get(reverse("master_status", args=["kategori-belanja", k.pk]))
        self.assertEqual(r.status_code, 405)

    def test_dana_terbatas_wajib_pilih_kategori(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("master_baru", args=["sumber-dana"]), {
            "kode": "SD10", "nama": "Dana Khusus", "kategori": "pihak_ketiga",
            "jenis_penggunaan": "terbatas", "aktif": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(SumberDana.objects.filter(kode="SD10").exists())

    def test_dana_terbatas_dengan_kategori_tersimpan(self):
        self.masuk(self.admin)
        k = KategoriBelanja.objects.get(kode="K04")
        r = self.client.post(reverse("master_baru", args=["sumber-dana"]), {
            "kode": "SD10", "nama": "Dana Khusus", "kategori": "pihak_ketiga",
            "jenis_penggunaan": "terbatas", "kategori_diizinkan": [k.pk], "aktif": "on"})
        self.assertEqual(r.status_code, 302)
        sd = SumberDana.objects.get(kode="SD10")
        self.assertEqual(list(sd.kategori_diizinkan.all()), [k])

    def test_saldo_awal_tidak_boleh_negatif(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("master_baru", args=["kas-rekening"]), {
            "kode": "KAS09", "nama": "Uji", "jenis": "tunai", "saldo_awal": "-1", "aktif": "on"})
        self.assertEqual(r.status_code, 200)


class PenggunaDanHakAkses(DasarTest):
    def test_tambah_pengguna_baru(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("pengguna_baru"), {
            "username": "keu1", "first_name": "Budi", "peran": "keuangan",
            "is_active": "on", "password1": SANDI, "password2": SANDI})
        self.assertEqual(r.status_code, 302)
        u = Pengguna.objects.get(username="keu1")
        self.assertTrue(u.check_password(SANDI))
        self.assertEqual(u.peran, Peran.KEUANGAN)

    def test_pengguna_baru_wajib_kata_sandi(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("pengguna_baru"), {
            "username": "keu2", "peran": "keuangan", "is_active": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pengguna.objects.filter(username="keu2").exists())

    def test_sandi_lemah_ditolak(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("pengguna_baru"), {
            "username": "keu3", "peran": "keuangan", "is_active": "on",
            "password1": "12345678", "password2": "12345678"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pengguna.objects.filter(username="keu3").exists())

    def test_administrator_terakhir_tidak_bisa_dinonaktifkan(self):
        PeranIzin.objects.create(peran=Peran.PANITIA, izin="kelola_pengguna")
        self.masuk(self.panitia)
        r = self.client.post(reverse("pengguna_ubah", args=[self.admin.pk]), {
            "username": "admin1", "peran": "administrator"})  # is_active tidak dikirim
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.client.post(reverse("pengguna_status", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_tidak_bisa_menonaktifkan_diri_sendiri(self):
        self.masuk(self.admin)
        self.client.post(reverse("pengguna_status", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_hak_akses_dapat_diubah_dan_berlaku(self):
        self.masuk(self.admin)
        r = self.client.post(reverse("hak_akses"), {"izin": ["panitia|kelola_master"]})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(PeranIzin.objects.filter(peran="panitia", izin="kelola_master").exists())
        # izin terkunci Administrator tetap ada walau tidak dikirim
        self.assertTrue(PeranIzin.objects.filter(peran="administrator", izin="kelola_pengguna").exists())
        self.assertTrue(AuditLog.objects.filter(aksi="ubah_hak_akses").exists())
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("master_list", args=["sumber-dana"])).status_code, 200)

    def test_siapkan_data_aman_dijalankan_ulang(self):
        sebelum = PeranIzin.objects.count()
        call_command("siapkan_data", verbosity=0)
        self.assertEqual(PeranIzin.objects.count(), sebelum)
        self.assertEqual(SumberDana.objects.count(), 9)

    def test_superuser_otomatis_administrator(self):
        u = Pengguna.objects.create_superuser("super1", password=SANDI)
        self.assertEqual(u.peran, Peran.ADMIN)
