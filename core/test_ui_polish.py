from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Pengguna, Peran


class UIPolishTest(TestCase):
    def setUp(self):
        call_command("siapkan_data", verbosity=0)

    def test_layout_has_accessibility_landmarks(self):
        user = Pengguna.objects.create_user(
            "ui_admin", password="Sandi-Uji-2026!", peran=Peran.ADMIN
        )
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'class="skip-link"')
        self.assertContains(response, 'id="konten-utama"')
        self.assertContains(response, 'aria-label="Menu utama"')
        self.assertContains(response, 'aria-label="Navigasi seluler"')
        self.assertContains(response, "role-administrator")

    def test_dashboard_is_available_for_each_role(self):
        for peran in Peran.values:
            with self.subTest(peran=peran):
                user = Pengguna.objects.create_user(
                    f"ui_{peran}", password="Sandi-Uji-2026!", peran=peran
                )
                self.client.force_login(user)
                response = self.client.get(reverse("dashboard"))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f"role-{peran}")
