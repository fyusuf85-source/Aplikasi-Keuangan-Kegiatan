#!/usr/bin/env python
"""Alat perintah Django (dipakai untuk menjalankan dan mengelola aplikasi)."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django belum terpasang. Jalankan setup.bat terlebih dahulu."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
