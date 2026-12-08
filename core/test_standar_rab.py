from django.core.management import call_command
from django.urls import reverse

from .forms_kegiatan import RABItemForm
from .models import KategoriBelanja, RABItem, SeksiKegiatan
from .rab_tools import dokumen_rab
from .test_kegiatan_rab import Dasar


class StandarAkunTest(Dasar):
    def test_semua_kategori_punya_kode_akun_unik(self):
        akun = list(KategoriBelanja.objects.values_list("kode_akun", flat=True))
        self.assertTrue(all(akun))
        self.assertEqual(len(akun), len(set(akun)))
        self.assertEqual(KategoriBelanja.objects.get(kode="K01").kode_akun, "5.01")
        self.assertEqual(KategoriBelanja.objects.get(kode="K99").kode_akun, "5.99")
        self.assertTrue(all(KategoriBelanja.objects.values_list("cakupan", flat=True)))

    def test_database_lama_dilengkapi_tanpa_menimpa_isian_admin(self):
        KategoriBelanja.objects.filter(kode="K01").update(kode_akun="", cakupan="")
        KategoriBelanja.objects.filter(kode="K02").update(kode_akun="6.10")
        call_command("siapkan_data", verbosity=0)
        self.assertEqual(KategoriBelanja.objects.get(kode="K01").kode_akun, "5.01")
        self.assertEqual(KategoriBelanja.objects.get(kode="K02").kode_akun, "6.10")

    def test_nama_akun_dan_dokumen(self):
        self.assertEqual(self.kat1.nama_akun, "5.01 Konsumsi")
        rab = self.rab_siap()
        dok = dokumen_rab(rab)
        rincian = dok["bagian"][1]
        self.assertTrue(rincian["baris"][0][1].startswith("5.0"))
        rekap = dok["bagian"][2]
        self.assertTrue(all(r[0].startswith("5.0") for r in rekap["baris"]))

    def test_kategori_tampil_di_halaman_rab(self):
        rab = self.rab_siap()
        self.masuk(self.panitia)
        self.assertContains(self.client.get(reverse("rab_detail", args=[rab.pk])), "5.01 · Konsumsi")


class SeksiBakuTest(Dasar):
    def data(self, seksi):
        return {"kategori": self.kat1.pk, "seksi": seksi, "uraian": "Nasi", "volume": "2",
                "satuan": "porsi", "harga_satuan": "10000", "keterangan": ""}

    def test_seksi_baku_tersedia(self):
        nama = set(SeksiKegiatan.objects.values_list("nama", flat=True))
        self.assertTrue({"Acara", "Konsumsi", "Perlengkapan", "Sekretariat", "Umum"} <= nama)

    def test_hanya_seksi_baku_diterima(self):
        self.assertTrue(RABItemForm(data=self.data("Acara")).is_valid())
        self.assertTrue(RABItemForm(data=self.data("")).is_valid())  # boleh kosong
        f = RABItemForm(data=self.data("Seksi Ngawur"))
        self.assertFalse(f.is_valid())
        self.assertIn("seksi", f.errors)

    def test_seksi_nonaktif_tidak_ditawarkan_tetapi_nilai_lama_dipertahankan(self):
        SeksiKegiatan.objects.filter(nama="Kesehatan").update(aktif=False)
        pilihan = [c[0] for c in RABItemForm().fields["seksi"].choices]
        self.assertNotIn("Kesehatan", pilihan)
        rab = self.rab_siap()
        i = rab.items.first()
        i.seksi = "Humas"  # isian lama dari data sebelum seksi dibakukan
        i.save()
        pilihan = [c[0] for c in RABItemForm(instance=i).fields["seksi"].choices]
        self.assertIn("Humas", pilihan)

    def test_admin_mengelola_seksi_lewat_data_master(self):
        self.masuk(self.admin)
        r = self.client.get(reverse("master_list", args=["seksi-kegiatan"]))
        self.assertContains(r, "Perlengkapan")
        r = self.client.post(reverse("master_baru", args=["seksi-kegiatan"]), {"nama": "Kebersihan", "aktif": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(SeksiKegiatan.objects.filter(nama="Kebersihan").exists())
        r = self.client.get(reverse("master_list", args=["kategori-belanja"]))
        self.assertContains(r, "5.01")

    def test_form_rab_memakai_pilihan_seksi(self):
        rab = self.rab_siap()
        self.masuk(self.panitia)
        r = self.client.get(reverse("rab_ubah", args=[rab.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "— pilih seksi —")
        self.assertContains(r, "Humas dan Publikasi")
