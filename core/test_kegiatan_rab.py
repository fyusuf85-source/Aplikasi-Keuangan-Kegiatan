from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .alur import AlurError, buat_rab, jalankan_aksi, kegiatan_qs
from .models import (
    RAB, AuditLog, JenisKegiatan, Kegiatan, KegiatanPanitia, KategoriBelanja,
    Notifikasi, Pengguna, Peran, PeranIzin, RABItem, RiwayatPersetujuan,
)

SANDI = "Sandi-Kuat-2026!"


class Dasar(TestCase):
    def setUp(self):
        call_command("siapkan_data", verbosity=0)
        mk = lambda u, p: Pengguna.objects.create_user(u, password=SANDI, peran=p)
        self.admin = mk("admin1", Peran.ADMIN)
        self.panitia = mk("panitia1", Peran.PANITIA)
        self.panitia2 = mk("panitia2", Peran.PANITIA)
        self.keuangan = mk("keuangan1", Peran.KEUANGAN)
        self.pimpinan = mk("pimpinan1", Peran.PIMPINAN)
        self.jenis = JenisKegiatan.objects.first()
        self.kat1 = KategoriBelanja.objects.get(kode="K01")
        self.kat2 = KategoriBelanja.objects.get(kode="K02")

    def keg(self, ketua=None, tanpa_cair=False, **kw):
        ketua = ketua or self.panitia
        data = dict(nama="Dauroh Uji", jenis=self.jenis, ketua=ketua, dibuat_oleh=ketua,
                    tanggal_mulai=date(2026, 12, 1), tanggal_selesai=date(2026, 12, 2),
                    tahun_anggaran=2026)
        data.update(kw)
        k = Kegiatan.objects.create(**data)
        if not tanpa_cair:
            # Dana cair awal agar uji pengeluaran tidak terhalang batas dana cair.
            from .models import Pencairan
            Pencairan.objects.create(
                kegiatan=k, nominal=10_000_000, keperluan="Dana awal uji",
                tanggal_dibutuhkan=date(2026, 12, 1), status=Pencairan.Status.DICAIRKAN,
                dibuat_oleh=ketua)
        return k

    def rab_siap(self, k=None, user=None):
        """RAB draft berisi dua item (total 25.000 + 100.000 = 125.000)."""
        k = k or self.keg()
        rab = buat_rab(k, user or self.panitia)
        RABItem.objects.create(rab=rab, kategori=self.kat1, uraian="Nasi kotak",
                               volume=Decimal("2.5"), satuan="porsi", harga_satuan=10000)
        RABItem.objects.create(rab=rab, kategori=self.kat2, uraian="Spanduk",
                               volume=Decimal("1"), satuan="buah", harga_satuan=100000)
        rab.hitung_ulang()
        return rab

    def proses_sampai_disetujui(self, rab):
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        jalankan_aksi(rab.pk, "setujui", self.pimpinan)
        rab.refresh_from_db()
        return rab

    def masuk(self, u):
        self.client.force_login(u)


class PerhitunganDanKode(Dasar):
    def test_jumlah_dan_total_dihitung_server(self):
        rab = self.rab_siap()
        self.assertEqual(rab.total, 125000)
        self.assertEqual(rab.items.get(uraian="Nasi kotak").jumlah, 25000)

    def test_pembulatan_setengah_ke_atas(self):
        k = self.keg()
        rab = buat_rab(k, self.panitia)
        i = RABItem.objects.create(rab=rab, kategori=self.kat1, uraian="x",
                                   volume=Decimal("0.5"), satuan="kg", harga_satuan=3333)
        self.assertEqual(i.jumlah, 1667)  # 1666,5 dibulatkan ke atas

    def test_kode_kegiatan_otomatis_berurutan_per_tahun(self):
        a, b = self.keg(), self.keg(nama="Kedua")
        c = self.keg(nama="Tahun lain", tahun_anggaran=2027)
        self.assertEqual((a.kode, b.kode, c.kode),
                         ("KGT-2026-001", "KGT-2026-002", "KGT-2027-001"))


class KegiatanAkses(Dasar):
    def test_panitia_hanya_melihat_kegiatan_miliknya(self):
        k = self.keg(ketua=self.panitia)
        self.assertIn(k, kegiatan_qs(self.panitia))
        self.assertNotIn(k, kegiatan_qs(self.panitia2))
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("kegiatan_detail", args=[k.pk])).status_code, 404)

    def test_anggota_panitia_mendapat_akses(self):
        k = self.keg()
        KegiatanPanitia.objects.create(kegiatan=k, pengguna=self.panitia2)
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("kegiatan_detail", args=[k.pk])).status_code, 200)

    def test_keuangan_dan_pimpinan_melihat_semua(self):
        k = self.keg()
        for u in (self.keuangan, self.pimpinan, self.admin):
            self.assertIn(k, kegiatan_qs(u))

    def test_panitia_membuat_kegiatan_lewat_formulir(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("kegiatan_baru"), {
            "nama": "Wisuda 2026", "jenis": self.jenis.pk, "ketua": self.panitia.pk,
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-10",
            "tahun_anggaran": 2026})
        self.assertEqual(r.status_code, 302)
        k = Kegiatan.objects.get(nama="Wisuda 2026")
        self.assertEqual(k.kode, "KGT-2026-001")
        self.assertEqual(k.dibuat_oleh, self.panitia)
        self.assertTrue(AuditLog.objects.filter(aksi="tambah", objek="Kegiatan").exists())

    def test_tanggal_selesai_sebelum_mulai_ditolak(self):
        self.masuk(self.panitia)
        r = self.client.post(reverse("kegiatan_baru"), {
            "nama": "Salah", "jenis": self.jenis.pk, "ketua": self.panitia.pk,
            "tanggal_mulai": "2026-12-10", "tanggal_selesai": "2026-12-01",
            "tahun_anggaran": 2026})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Kegiatan.objects.filter(nama="Salah").exists())

    def test_keuangan_tidak_boleh_membuat_kegiatan(self):
        self.masuk(self.keuangan)
        self.assertEqual(self.client.get(reverse("kegiatan_baru")).status_code, 403)

    def test_tambah_dan_keluarkan_anggota(self):
        k = self.keg()
        self.masuk(self.panitia)
        self.client.post(reverse("panitia_tambah", args=[k.pk]),
                         {"pengguna": self.panitia2.pk, "jabatan_panitia": "Bendahara"})
        a = KegiatanPanitia.objects.get(kegiatan=k, pengguna=self.panitia2)
        self.assertEqual(a.jabatan_panitia, "Bendahara")
        self.client.post(reverse("panitia_hapus", args=[k.pk, a.pk]))
        self.assertFalse(KegiatanPanitia.objects.filter(kegiatan=k).exists())


class AlurRAB(Dasar):
    def test_alur_lengkap_sampai_disetujui(self):
        rab = self.proses_sampai_disetujui(self.rab_siap())
        self.assertEqual(rab.status, RAB.Status.DISETUJUI)
        self.assertEqual(rab.disetujui_oleh, self.pimpinan)
        self.assertEqual(rab.diperiksa_oleh, self.keuangan)
        rab.kegiatan.refresh_from_db()
        self.assertEqual(rab.kegiatan.status, Kegiatan.Status.AKTIF)
        aksi = set(RiwayatPersetujuan.objects.filter(objek_id=rab.pk).values_list("aksi", flat=True))
        self.assertTrue({"buat", "ajukan", "mulai_periksa", "teruskan", "setujui"} <= aksi)
        self.assertTrue(AuditLog.objects.filter(aksi="rab_setujui").exists())

    def test_notifikasi_terkirim_pada_langkah_yang_tepat(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        self.assertTrue(Notifikasi.objects.filter(pengguna=self.keuangan).exists())
        self.assertFalse(Notifikasi.objects.filter(pengguna=self.pimpinan).exists())
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        self.assertTrue(Notifikasi.objects.filter(pengguna=self.pimpinan).exists())
        jalankan_aksi(rab.pk, "setujui", self.pimpinan)
        self.assertTrue(Notifikasi.objects.filter(pengguna=self.panitia,
                                                  pesan__contains="DISETUJUI").exists())

    def test_tidak_bisa_ajukan_tanpa_rincian(self):
        rab = buat_rab(self.keg(), self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "ajukan", self.panitia)

    def test_langkah_tidak_boleh_dilompati(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "setujui", self.pimpinan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "teruskan", self.keuangan)  # belum mulai periksa
        rab.refresh_from_db()
        self.assertEqual(rab.status, RAB.Status.DIAJUKAN)

    def test_keuangan_tidak_berwenang_menyetujui(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "setujui", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "setujui", self.panitia)

    def test_pemisahan_tugas_pengaju_tidak_boleh_memeriksa_sendiri(self):
        PeranIzin.objects.create(peran=Peran.PANITIA, izin="periksa_rab")
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "mulai_periksa", self.panitia)

    def test_pemeriksa_tidak_boleh_menyetujui_rab_yang_diperiksanya(self):
        PeranIzin.objects.create(peran=Peran.KEUANGAN, izin="setujui_rab")
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "setujui", self.keuangan)

    def test_kembalikan_dan_tolak_wajib_alasan(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "kembalikan", self.keuangan, "")
        jalankan_aksi(rab.pk, "kembalikan", self.keuangan, "Harga spanduk terlalu tinggi")
        rab.refresh_from_db()
        self.assertEqual(rab.status, RAB.Status.DIREVISI)
        self.assertTrue(rab.bisa_diedit)
        self.assertTrue(RiwayatPersetujuan.objects.filter(
            objek_id=rab.pk, alasan="Harga spanduk terlalu tinggi").exists())

    def test_diperbaiki_lalu_diajukan_ulang_dan_ditolak_pimpinan(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "kembalikan", self.keuangan, "Perbaiki")
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        with self.assertRaises(AlurError):
            jalankan_aksi(rab.pk, "tolak", self.pimpinan, "")
        jalankan_aksi(rab.pk, "tolak", self.pimpinan, "Anggaran tidak tersedia")
        rab.refresh_from_db()
        self.assertEqual(rab.status, RAB.Status.DITOLAK)

    def test_revisi_membuat_versi_baru_dan_menggantikan_versi_lama(self):
        k = self.keg()
        v1 = self.proses_sampai_disetujui(self.rab_siap(k))
        v2 = buat_rab(k, self.panitia)
        self.assertEqual(v2.versi, 2)
        self.assertEqual(v2.total, v1.total)
        self.assertEqual(v2.items.count(), 2)
        with self.assertRaises(AlurError):  # masih ada versi berjalan
            buat_rab(k, self.panitia)
        v1.refresh_from_db()
        self.assertEqual(v1.status, RAB.Status.DISETUJUI)  # tetap berlaku sampai v2 disetujui
        self.proses_sampai_disetujui(v2)
        v1.refresh_from_db()
        self.assertEqual(v1.status, RAB.Status.DIGANTIKAN)
        self.assertEqual(RAB.objects.filter(kegiatan=k, status=RAB.Status.DISETUJUI).count(), 1)

    def test_kegiatan_terkunci_tidak_menerima_versi_baru(self):
        k = self.keg(status=Kegiatan.Status.SELESAI)
        with self.assertRaises(AlurError):
            buat_rab(k, self.panitia)

    def test_panitia_lain_tidak_boleh_membuat_rab(self):
        k = self.keg()
        with self.assertRaises(AlurError):
            buat_rab(k, self.panitia2)


class HalamanRAB(Dasar):
    def test_simpan_rincian_lewat_formulir(self):
        k = self.keg()
        rab = buat_rab(k, self.panitia)
        self.masuk(self.panitia)
        data = {
            "items-TOTAL_FORMS": "2", "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
            "items-0-kategori": self.kat1.pk, "items-0-uraian": "Nasi kotak",
            "items-0-volume": "2.5", "items-0-satuan": "porsi", "items-0-harga_satuan": "10000",
            "items-1-kategori": self.kat2.pk, "items-1-uraian": "Spanduk",
            "items-1-volume": "1", "items-1-satuan": "buah", "items-1-harga_satuan": "100000",
            "rab-catatan": "Uji",
            "rab-persen_tak_terduga": "0",
        }
        r = self.client.post(reverse("rab_ubah", args=[rab.pk]), data)
        self.assertEqual(r.status_code, 302)
        rab.refresh_from_db()
        self.assertEqual(rab.total, 125000)
        self.assertEqual(rab.items.count(), 2)
        self.assertTrue(AuditLog.objects.filter(aksi="ubah_rab").exists())

    def test_harga_negatif_dan_volume_nol_ditolak(self):
        rab = buat_rab(self.keg(), self.panitia)
        self.masuk(self.panitia)
        data = {
            "items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
            "items-0-kategori": self.kat1.pk, "items-0-uraian": "Salah",
            "items-0-volume": "0", "items-0-satuan": "buah", "items-0-harga_satuan": "-5",
            "rab-catatan": "",
        }
        r = self.client.post(reverse("rab_ubah", args=[rab.pk]), data)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(rab.items.count(), 0)

    def test_rab_terkunci_setelah_diajukan(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("rab_ubah", args=[rab.pk])).status_code, 302)
        data = {"items-TOTAL_FORMS": "0", "items-INITIAL_FORMS": "0",
                "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000", "rab-catatan": ""}
        self.client.post(reverse("rab_ubah", args=[rab.pk]), data)
        self.assertEqual(rab.items.count(), 2)

    def test_aksi_lewat_halaman(self):
        rab = self.rab_siap()
        self.masuk(self.panitia)
        self.client.post(reverse("rab_aksi", args=[rab.pk]), {"aksi": "ajukan"})
        rab.refresh_from_db()
        self.assertEqual(rab.status, RAB.Status.DIAJUKAN)
        # panitia tidak bisa memeriksa lewat URL langsung
        self.client.post(reverse("rab_aksi", args=[rab.pk]), {"aksi": "mulai_periksa"})
        rab.refresh_from_db()
        self.assertEqual(rab.status, RAB.Status.DIAJUKAN)

    def test_panitia_lain_tidak_bisa_membuka_rab(self):
        rab = self.rab_siap()
        self.masuk(self.panitia2)
        self.assertEqual(self.client.get(reverse("rab_detail", args=[rab.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("rab_cetak", args=[rab.pk])).status_code, 404)
        r = self.client.post(reverse("rab_aksi", args=[rab.pk]), {"aksi": "ajukan"})
        self.assertEqual(r.status_code, 404)

    def test_halaman_dapat_dibuka(self):
        rab = self.rab_siap()
        for u in (self.panitia, self.keuangan, self.pimpinan, self.admin):
            self.masuk(u)
            for nama, args in [("dashboard", []), ("kegiatan_list", []),
                               ("kegiatan_detail", [rab.kegiatan.pk]),
                               ("rab_detail", [rab.pk]), ("rab_cetak", [rab.pk]),
                               ("notifikasi_list", [])]:
                self.assertEqual(self.client.get(reverse(nama, args=args)).status_code,
                                 200, f"{u.username} {nama}")

    def test_editor_rab_dapat_dibuka(self):
        rab = self.rab_siap()
        self.masuk(self.panitia)
        self.assertEqual(self.client.get(reverse("rab_ubah", args=[rab.pk])).status_code, 200)

    def test_dashboard_menampilkan_tugas_pimpinan(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        jalankan_aksi(rab.pk, "mulai_periksa", self.keuangan)
        jalankan_aksi(rab.pk, "teruskan", self.keuangan)
        self.masuk(self.pimpinan)
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Menunggu persetujuan Anda")
        self.assertContains(r, rab.kegiatan.kode)

    def test_notifikasi_ditandai_dibaca_saat_dibuka(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        n = Notifikasi.objects.get(pengguna=self.keuangan)
        self.masuk(self.keuangan)
        r = self.client.get(reverse("notifikasi_buka", args=[n.pk]))
        self.assertEqual(r.status_code, 302)
        n.refresh_from_db()
        self.assertTrue(n.dibaca)
        # notifikasi milik orang lain tidak bisa dibuka
        self.masuk(self.pimpinan)
        self.assertEqual(self.client.get(reverse("notifikasi_buka", args=[n.pk])).status_code, 404)

    def test_baca_semua(self):
        rab = self.rab_siap()
        jalankan_aksi(rab.pk, "ajukan", self.panitia)
        self.masuk(self.keuangan)
        self.client.post(reverse("notifikasi_baca_semua"))
        self.assertFalse(Notifikasi.objects.filter(pengguna=self.keuangan, dibaca=False).exists())
