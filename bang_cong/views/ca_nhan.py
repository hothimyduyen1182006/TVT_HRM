from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET, require_http_methods

from bang_cong.models import ChamCong
from bang_cong.services.cham_cong_service import (
    GIO_BAT_DAU, GIO_KET_THUC, ghi_nhan_thao_tac_cham_cong,
)
from bang_cong.services.chot_bang_cong_service import ky_cong_da_khoa
from nhan_vien.models import NhanVien

from .chi_tiet import bang_cong_nhan_vien


@require_GET
@never_cache
@xframe_options_sameorigin
def dong_ho_cham_cong(request):
    return render(request, 'bang_cong/dong_ho.html', {
        'gio_hien_tai': timezone.localtime().strftime('%H:%M:%S'),
    })


@login_required
def bang_cong_ca_nhan(request):
    nhan_vien = get_object_or_404(NhanVien, nguoi_dung=request.user)
    return bang_cong_nhan_vien(request, nhan_vien.pk, chi_xem_ban_than=True)


@login_required
@require_http_methods(['GET', 'POST'])
def cham_cong_hom_nay(request):
    nhan_vien = NhanVien.objects.filter(
        nguoi_dung=request.user, dang_hoat_dong=True,
    ).first()
    if not nhan_vien:
        raise PermissionDenied('Tài khoản chưa liên kết với nhân viên đang làm việc.')

    hom_nay = timezone.localtime().date()
    if request.method == 'POST':
        thao_tac = request.POST.get('action')
        try:
            ban_ghi = ghi_nhan_thao_tac_cham_cong(request.user, thao_tac)
            request.session['clock_success'] = {
                'record': ban_ghi.pk, 'action': thao_tac,
            }
        except ValidationError as loi:
            messages.error(request, ' '.join(loi.messages))
        return redirect('bang_cong:cham-cong')

    ban_ghi = ChamCong.objects.filter(nhan_vien=nhan_vien, ngay=hom_nay).first()
    da_khoa = ky_cong_da_khoa(hom_nay.year, hom_nay.month, nhan_vien.pk)
    duoc_cham_cong = bool(
        not da_khoa and nhan_vien.ngay_vao_lam <= hom_nay
    )
    dang_trong_ca = bool(ban_ghi and ban_ghi.gio_vao and not ban_ghi.gio_ra)
    trang_thai = (
        'da_hoan_tat' if ban_ghi and ban_ghi.gio_ra
        else 'dang_trong_ca' if dang_trong_ca else 'chua_vao_ca'
    )
    thao_tac = request.session.pop('clock_success', {})
    if not ban_ghi or thao_tac.get('record') != ban_ghi.pk:
        thao_tac = {}

    return render(request, 'bang_cong/ca_nhan.html', {
        'nhan_vien': nhan_vien,
        'clock_page': True,
        'ban_ghi_hom_nay': ban_ghi,
        'gio_bat_dau': GIO_BAT_DAU,
        'gio_ket_thuc': GIO_KET_THUC,
        'hom_nay': hom_nay,
        'thao_tac_thanh_cong': thao_tac.get('action'),
        'trang_thai_trang': trang_thai,
        'co_the_vao_ca': duoc_cham_cong and ban_ghi is None,
        'co_the_ket_thuc_ca': duoc_cham_cong and dang_trong_ca,
        'da_khoa': da_khoa,
    })
