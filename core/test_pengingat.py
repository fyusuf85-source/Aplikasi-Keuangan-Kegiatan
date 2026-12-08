from datetime import timedelta

from django.utils import timezone

from .management.commands.kirim_pengingat import kirim_pengingat
from .models import Kegiatan, Notifikasi, UangMuka
from .test_uang_muka import UangMukaDasar


class PengingatTest(UangMukaDasar):
    def pengingat(self, pengguna):
        return Notifikasi.objects.filter(pengguna=pengguna, pesan__startswith="Pengingat:")

    def test_uang_muka_mendekati_batas(self):
        u = self.serahkan(10_000)
        UangMuka.objects.filter(pk=u.pk).update(batas_lapor=timezone.localdate() + timedelta(days=1))
        kirim_pengingat()
        pesan = self.pengingat(self.panitia).filter(pesan__contains=u.nomor)
        self.assertEqual(pesan.count(), 1)
        self.assertEqual(self.pengingat(self.ketua).filter(pesan__contains=u.nomor).count(), 1)
        self.assertIn(u.nomor, pesan.first().pesan)

    def test_uang_muka_masih_lama_tidak_diingatkan(self):
        u = self.serahkan(10_000)
        UangMuka.objects.filter(pk=u.pk).update(batas_lapor=timezone.localdate() + timedelta(days=6))
        kirim_pengingat()
        self.assertEqual(self.pengingat(self.panitia).filter(pesan__contains=u.nomor).count(), 0)

    def test_terlambat_dan_tidak_dobel_sehari(self):
        u = self.serahkan(10_000)
        UangMuka.objects.filter(pk=u.pk).update(batas_lapor=timezone.localdate() - timedelta(days=2))
        kirim_pengingat()
        kirim_pengingat()
        pesan = self.pengingat(self.panitia).filter(pesan__contains=u.nomor)
        self.assertEqual(pesan.count(), 1)
        self.assertIn("TERLAMBAT 2 hari", pesan.first().pesan)

    def test_lpj_belum_diajukan(self):
        Kegiatan.objects.filter(pk=self.k.pk).update(
            status=Kegiatan.Status.AKTIF,
            tanggal_selesai=timezone.localdate() - timedelta(days=5))
        kirim_pengingat()
        self.assertTrue(self.pengingat(self.ketua).filter(pesan__contains="LPJ").exists())
        self.assertTrue(self.pengingat(self.panitia).filter(pesan__contains="LPJ").exists())

    def test_kegiatan_belum_lewat_tidak_diingatkan(self):
        Kegiatan.objects.filter(pk=self.k.pk).update(
            status=Kegiatan.Status.AKTIF,
            tanggal_selesai=timezone.localdate() - timedelta(days=1))
        kirim_pengingat()
        self.assertFalse(self.pengingat(self.ketua).filter(pesan__contains="LPJ").exists())
