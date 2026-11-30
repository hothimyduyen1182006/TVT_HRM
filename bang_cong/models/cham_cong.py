"""Dữ liệu công ngày, tổng hợp tháng và chốt công."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models


class ChamCong(models.Model):
    """Giờ vào/ra và kết quả tính công của một nhân viên trong một ngày."""
    id = models.BigAutoField(primary_key=True)
    nhan_vien = models.ForeignKey('employees.NhanVien', on_delete=models.PROTECT)
    ngay = models.DateField('Ngày')
    gio_vao = models.TimeField('Giờ vào', null=True, blank=True)
    gio_ra = models.TimeField('Giờ ra', null=True, blank=True)
    trang_thai = models.CharField(
        'Trạng thái', max_length=15,
        choices=[
            ('co_mat', 'Có mặt'),
            ('nghi_phep', 'Nghỉ phép'),
            ('vang_khong_phep', 'Nghỉ không phép'),
            ('thieu_du_lieu', 'Thiếu dữ liệu'),
        ],
    )

    so_gio_lam = models.DecimalField(max_digits=8, decimal_places=4, default=0)
    so_phut_tre = models.PositiveIntegerField(default=0)
    so_gio_tang_ca = models.DecimalField(
        'Giờ tăng ca',
        max_digits=12, decimal_places=4, default=0,
    )
    class Meta:
        db_table = 'Cham_cong'
        ordering = ['-ngay', 'nhan_vien__ma_ho_so']
        constraints = [
            models.UniqueConstraint(
                fields=['nhan_vien', 'ngay'], name='duy_nhat_nhan_vien_ngay_cham_cong',
            ),
            models.CheckConstraint(
                condition=models.Q(gio_ra__gt=models.F('gio_vao')),
                name='gio_ra_sau_gio_vao',
            ),
        ]

    def clean(self):
        if self.gio_vao and self.gio_ra and self.gio_ra <= self.gio_vao:
            raise ValidationError('Giờ ra phải sau giờ vào.')

        if self.trang_thai == 'co_mat' and not (self.gio_vao and self.gio_ra):
            raise ValidationError('Có mặt cần đủ giờ vào và ra.')

        if self.trang_thai in ('nghi_phep', 'vang_khong_phep') and (self.gio_vao or self.gio_ra):
            raise ValidationError('Nghỉ cả ngày không được có giờ làm.')

    @property
    def cong_thuc_te(self):
        return self._cong_ngay()['actual']

    @property
    def cong_nghi_co_luong(self):
        return self._cong_ngay()['leave']

    def _cong_ngay(self):
        from bang_cong.services.cham_cong_service import ket_qua_cong_ngay

        if not hasattr(self, '_ket_qua_cong'):
            self._ket_qua_cong = ket_qua_cong_ngay(self)
        return self._ket_qua_cong

    @property
    def tong_cong(self):
        return (
            Decimal(self.cong_thuc_te) + Decimal(self.cong_nghi_co_luong)
        ).quantize(Decimal('0.0001'))

    @property
    def gio_tang_ca(self):
        return Decimal(self.so_gio_tang_ca).quantize(Decimal('0.0001'))
