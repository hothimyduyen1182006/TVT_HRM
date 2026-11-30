from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import router

from config.admin_utils import QuanTriChiDoc
from nhan_vien.models import NhanVien

from .models import ChamCong, ChotBangCong, TongHopCong
from .services.cham_cong_service import cham_cong_da_khoa, ket_qua_cong_ngay, tinh_cong_ngay
from .services.tong_hop_service import cap_nhat_tong_hop


class SuaChamCongForm(forms.ModelForm):
    class Meta:
        model = ChamCong
        fields = ('gio_vao', 'gio_ra', 'trang_thai')

    def clean(self):
        du_lieu = super().clean()
        if self.errors:
            return du_lieu

        for ten_truong, gia_tri in du_lieu.items():
            setattr(self.instance, ten_truong, gia_tri)
        try:
            ket_qua_cong_ngay(self.instance)
        except ValidationError as loi:
            self.add_error(None, loi)
        return du_lieu


@admin.register(ChamCong)
class ChamCongAdmin(admin.ModelAdmin):
    form = SuaChamCongForm
    list_display = ('nhan_vien', 'ngay', 'trang_thai', 'so_gio_lam', 'tong_cong')
    fields = (
        'nhan_vien', 'ngay', 'gio_vao', 'gio_ra', 'trang_thai',
        'so_gio_lam', 'so_phut_tre', 'so_gio_tang_ca',
    )
    readonly_fields = ('nhan_vien', 'ngay', 'so_gio_lam', 'so_phut_tre', 'so_gio_tang_ca')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            obj is None or not cham_cong_da_khoa(obj)
        )

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj is not None and request.method == 'POST' and super().has_change_permission(request, obj):
            # Django Admin lưu trong transaction. Dùng cùng khóa với check-out và chốt công.
            db = router.db_for_write(self.model)
            NhanVien.objects.using(db).select_for_update().get(pk=obj.nhan_vien_id)
            obj.refresh_from_db(using=db)
        return obj

    def save_model(self, request, obj, form, change):
        tinh_cong_ngay(obj)
        super().save_model(request, obj, form, change)
        cap_nhat_tong_hop(obj.nhan_vien, obj.ngay.year, obj.ngay.month)


@admin.register(ChotBangCong)
class ChotBangCongAdmin(QuanTriChiDoc):
    list_display = ('tong_hop_thang', 'nguoi_duyet', 'ngay_duyet')
    list_select_related = ('tong_hop__nhan_vien', 'nguoi_duyet')

    @admin.display(description='Tổng hợp công')
    def tong_hop_thang(self, obj):
        return str(obj.tong_hop)


@admin.register(TongHopCong)
class TongHopCongAdmin(QuanTriChiDoc):
    list_display = ('nhan_vien', 'thang', 'nam', 'cong_chuan', 'cong_thuc_te', 'tong_cong', 'trang_thai')
    list_filter = ('nam', 'thang', 'trang_thai')
