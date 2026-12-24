from datetime import timedelta

from django.utils import timezone

from .dashboard_data import saldo_dana_kegiatan, tenggat_terdekat
from .keuangan import ringkas_sumber
from .models import Kegiatan, UangMuka
from .test_pengeluaran import PengeluaranDasar


class DashboardBaruTest(PengeluaranDasar):
    def test_saldo_mengikuti_sumber(self):
        self.terima(500_000)
        self.selesai(nominal=10_000)
        sumber = ringkas_sumber(self.ks)
        saldo = saldo_dana_kegiatan(Kegiatan.objects.filter(pk=self.k.pk), sumber["diterima"])
        self.assertEqual(saldo, sumber["saldo"])

    def test_tenggat_menampilkan_terlambat(self):
        hari = timezone.localdate()
        UangMuka.objects.create(kegiatan=self.k, penerima_nama="Uji", nominal=1000,
            keperluan="Uji", dibuat_oleh=self.panitia, status=UangMuka.Status.DISERAHKAN,
            batas_lapor=hari - timedelta(days=2))
        hasil = tenggat_terdekat(Kegiatan.objects.filter(pk=self.k.pk), hari)
        self.assertTrue(any(x["jenis"] == "Laporan uang muka" and x["terlambat"] for x in hasil))
