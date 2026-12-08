"""Pemeriksaan dan penyimpanan file bukti (JPG, PNG, PDF; maksimal 5 MB per file)."""
import io
import os

from django.core.files.base import ContentFile

from .models import Dokumen

MAKS_BYTE = 5 * 1024 * 1024          # batas file yang disimpan
MAKS_ASAL = 25 * 1024 * 1024         # batas foto mentah yang masih mau diperkecil otomatis
MAKS_FILE_PER_TRANSAKSI = 10

TANDA = [
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"%PDF-", "application/pdf", ".pdf"),
]


class BerkasError(Exception):
    pass


def _perkecil(data, nama):
    try:
        from PIL import Image, ImageOps
    except ImportError:  # Pillow belum terpasang
        raise BerkasError(f"{nama}: ukuran lebih dari 5 MB dan tidak dapat diperkecil otomatis.")
    try:
        gambar = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        raise BerkasError(f"{nama}: bukan gambar yang valid.")
    for sisi in (2400, 2000, 1600, 1200, 900):
        salinan = gambar.copy()
        salinan.thumbnail((sisi, sisi))
        buf = io.BytesIO()
        salinan.save(buf, "JPEG", quality=85, optimize=True)
        if buf.tell() <= MAKS_BYTE:
            return buf.getvalue()
    raise BerkasError(f"{nama}: gambar terlalu besar dan tidak dapat diperkecil ke bawah 5 MB.")


def periksa_berkas(unggahan):
    """Mengembalikan (nama_asli, isi_bytes, tipe, ekstensi) atau melempar BerkasError."""
    nama = os.path.basename(unggahan.name or "berkas")[:200]
    data = unggahan.read()
    if not data:
        raise BerkasError(f"{nama}: file kosong.")
    if len(data) > MAKS_ASAL:
        raise BerkasError(f"{nama}: ukuran terlalu besar (maksimal 5 MB).")
    tipe = ekstensi = None
    for tanda, t, e in TANDA:
        if data.startswith(tanda):
            tipe, ekstensi = t, e
            break
    if tipe is None:
        raise BerkasError(f"{nama}: jenis file tidak didukung. Gunakan JPG, PNG, atau PDF.")
    if tipe == "application/pdf":
        if len(data) > MAKS_BYTE:
            raise BerkasError(f"{nama}: PDF lebih dari 5 MB. Perkecil dulu ukurannya.")
        return nama, data, tipe, ekstensi
    try:
        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
    except ImportError:
        pass
    except Exception:
        raise BerkasError(f"{nama}: bukan gambar yang valid.")
    if len(data) > MAKS_BYTE:
        data = _perkecil(data, nama)
        tipe, ekstensi = "image/jpeg", ".jpg"
    return nama, data, tipe, ekstensi


def simpan_dokumen(kegiatan, jenis, objek_jenis, objek_id, nomor, pengguna, berkas_siap):
    """Menyimpan daftar hasil periksa_berkas() sebagai Dokumen."""
    hasil = []
    for nama, data, tipe, ekstensi in berkas_siap:
        d = Dokumen(kegiatan=kegiatan, jenis=jenis, objek_jenis=objek_jenis,
                    objek_id=objek_id, nomor_terkait=nomor, nama_asli=nama,
                    tipe=tipe, ukuran=len(data), pengunggah=pengguna)
        d.berkas.save(f"berkas{ekstensi}", ContentFile(data), save=False)
        d.save()
        hasil.append(d)
    return hasil


def hapus_dokumen(dokumen):
    dokumen.berkas.delete(save=False)
    dokumen.delete()
