from datetime import date, time
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from bang_cong.models import ChamCong, ChotBangCong, TongHopCong
from nhan_vien.models import NhanVien, PhongBan


class ChamCongAdminTests(TestCase):
    def test_admin_can_correct_attendance_until_the_month_is_closed(self):
        admin = User.objects.create_superuser(username='attendance_admin')
        user = User.objects.create_user(username='attendance_employee')
        department = PhongBan.objects.create(ma_phong_ban='TEST', ten_phong_ban='Test')
        employee = NhanVien.objects.create(
            nguoi_dung=user, ma_ho_so='TEST01', ho_va_ten='Employee Test',
            phong_ban=department, ngay_vao_lam=date(2020, 1, 1), luong_co_ban=10000000,
        )
        record = ChamCong.objects.create(
            nhan_vien=employee, ngay=date(2026, 1, 5), trang_thai='present',
            gio_vao=time(8), gio_ra=time(17),
        )
        url = reverse('admin:attendance_chamcong_change', args=[record.pk])
        self.client.force_login(admin)
        fields = {'gio_vao': '08:30', 'gio_ra': '17:00', 'trang_thai': 'present'}

        response = self.client.post(url, {**fields, 'gio_ra': '08:00'})
        self.assertContains(response, 'Check-out')
        self.assertTrue(response.context['adminform'].form.errors)
        record.refresh_from_db()
        self.assertEqual(record.gio_vao, time(8))

        self.assertEqual(self.client.post(url, fields).status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.gio_vao, time(8, 30))
        self.assertEqual(record.so_gio_lam, Decimal('7.5'))
        self.assertEqual(record.so_phut_tre, 30)
        summary = TongHopCong.objects.get(nhan_vien=employee, nam=2026, thang=1)
        self.assertEqual(summary.tong_cong, Decimal('0.9375'))

        ChotBangCong.objects.create(tong_hop=summary, nguoi_duyet=admin)
        self.assertEqual(self.client.post(url, {**fields, 'gio_vao': '08:00'}).status_code, 403)
        record.refresh_from_db()
        self.assertEqual(record.gio_vao, time(8, 30))
