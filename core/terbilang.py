"""Angka menjadi kata dalam bahasa Indonesia (untuk kwitansi)."""

_SATUAN = ["", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan",
           "sepuluh", "sebelas"]


def _baca(n):
    if n < 12:
        return _SATUAN[n]
    if n < 20:
        return _baca(n - 10) + " belas"
    if n < 100:
        return _baca(n // 10) + " puluh" + (" " + _baca(n % 10) if n % 10 else "")
    if n < 200:
        return "seratus" + (" " + _baca(n - 100) if n > 100 else "")
    if n < 1000:
        return _baca(n // 100) + " ratus" + (" " + _baca(n % 100) if n % 100 else "")
    if n < 2000:
        return "seribu" + (" " + _baca(n - 1000) if n > 1000 else "")
    if n < 1_000_000:
        return _baca(n // 1000) + " ribu" + (" " + _baca(n % 1000) if n % 1000 else "")
    if n < 1_000_000_000:
        return _baca(n // 1_000_000) + " juta" + (" " + _baca(n % 1_000_000) if n % 1_000_000 else "")
    if n < 1_000_000_000_000:
        return (_baca(n // 1_000_000_000) + " miliar"
                + (" " + _baca(n % 1_000_000_000) if n % 1_000_000_000 else ""))
    return (_baca(n // 1_000_000_000_000) + " triliun"
            + (" " + _baca(n % 1_000_000_000_000) if n % 1_000_000_000_000 else ""))


def terbilang_rupiah(n):
    """12500 -> 'Dua belas ribu lima ratus rupiah'."""
    n = int(n)
    if n < 0:
        return "Minus " + terbilang_rupiah(-n).lower()
    kata = "nol" if n == 0 else _baca(n)
    return kata[:1].upper() + kata[1:] + " rupiah"
