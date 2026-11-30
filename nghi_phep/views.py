from datetime import timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from bang_cong.services.tong_hop_service import cap_nhat_tong_hop
from nhan_vien.access import (
    GIAM_DOC,
    NHAN_SU,
    TRUONG_PHONG,
    co_vai_tro,
    nhan_vien_duoc_hien_thi,
    yeu_cau_vai_tro,
)
from nhan_vien.models import NhanVien, PhongBan

from .forms import DonNghiPhepForm, LocDonNghiPhepForm
from .models import SO_NGAY_PHEP_NAM, DonNghiPhep, NgayNghi, tinh_ngay_phep_da_dung


VAI_TRO_DUOC_DUYET = (NHAN_SU, GIAM_DOC, TRUONG_PHONG)


def ap_dung_bo_loc(cac_don, bo_loc):
    """Áp dụng các điều kiện của form lọc lên danh sách đơn nghỉ phép."""
    if not bo_loc.is_valid():
        return cac_don.none()
    dieu_kien = bo_loc.cleaned_data
    # Tìm theo họ tên hoặc mã hồ sơ nhân viên.
    if dieu_kien['tu_khoa']:
        cac_don = cac_don.filter(
            Q(nhan_vien__ho_va_ten__icontains=dieu_kien['tu_khoa'])
            | Q(nhan_vien__ma_ho_so__icontains=dieu_kien['tu_khoa'])
        )
    # Lọc theo phòng ban.
    if dieu_kien['phong_ban']:
        cac_don = cac_don.filter(
            nhan_vien__phong_ban_id=dieu_kien['phong_ban']
        )
    # Lọc theo trạng thái đơn.
    if dieu_kien['trang_thai']:
        cac_don = cac_don.filter(
            trang_thai=dieu_kien['trang_thai']
        )
    # Lọc theo loại nghỉ.
    if dieu_kien['loai_nghi']:
        cac_don = cac_don.filter(
            loai_nghi=dieu_kien['loai_nghi']
        )
    # Lọc đơn có thời gian nghỉ giao với khoảng ngày được chọn.
    if dieu_kien['tu_ngay']:
        cac_don = cac_don.filter(
            ngay_ket_thuc__gte=dieu_kien['tu_ngay']
        )
    if dieu_kien['den_ngay']:
        cac_don = cac_don.filter(
            ngay_bat_dau__lte=dieu_kien['den_ngay']
        )

    return cac_don

@login_required
def danh_sach_don_nghi(request):
    # Tìm hồ sơ nhân viên đang hoạt động được liên kết với tài khoản đăng nhập.
    ho_so_cua_toi = NhanVien.objects.filter(
        nguoi_dung=request.user,
        dang_hoat_dong=True,
    ).first()

    # Kiểm tra quyền duyệt và lấy danh sách nhân viên thuộc phạm vi quản lý.
    la_nguoi_duyet = co_vai_tro(request.user, *VAI_TRO_DUOC_DUYET)
    if la_nguoi_duyet:
        nhan_vien_duoc_quan_ly = nhan_vien_duoc_hien_thi(request.user)
    else:
        nhan_vien_duoc_quan_ly = NhanVien.objects.none()
    if la_nguoi_duyet:
        tab_hien_tai = request.GET.get('view') or request.POST.get('view') or 'manage'

        if tab_hien_tai not in ['mine', 'manage']:
            tab_hien_tai = 'manage'
    else:
        tab_hien_tai = 'mine'

    dang_quan_ly = la_nguoi_duyet and tab_hien_tai == 'manage'
    # Lấy danh sách đơn nghỉ phép theo tab và phạm vi quyền được xem của người dùng.
    cac_don = DonNghiPhep.objects.select_related('nhan_vien', 'nhan_vien__phong_ban', 'nguoi_duyet')
    if dang_quan_ly:
        cac_don = cac_don.filter(nhan_vien__in=nhan_vien_duoc_quan_ly)
    elif ho_so_cua_toi:
        cac_don = cac_don.filter(nhan_vien=ho_so_cua_toi)
    else:
        cac_don = cac_don.none()

    # Khởi tạo form; dữ liệu và tệp chỉ được nhận khi gửi yêu cầu POST.
    bieu_mau = DonNghiPhepForm(
        data=request.POST if request.method == 'POST' else None,
        files=request.FILES if request.method == 'POST' else None,
    )
    bieu_mau.instance.nhan_vien = ho_so_cua_toi
    # Kiểm tra dữ liệu gửi lên và lưu đơn nếu form hợp lệ.
    if request.method == 'POST':
        bieu_mau_hop_le = bieu_mau.is_valid()
        if not ho_so_cua_toi:
            messages.error(request, 'Tài khoản chưa được liên kết với hồ sơ nhân viên.')
        elif bieu_mau_hop_le:
            don_moi = bieu_mau.save()
            messages.success(
                request,
                f'Đã gửi đơn nghỉ phép. Thời gian nghỉ: {don_moi.so_ngay_nghi} ngày.',
            )
            return redirect(f"{reverse('nghi_phep:list')}?view=mine")

    # Xác định các phòng ban người dùng được phép chọn khi lọc đơn.
    la_quan_ly_nhan_su = co_vai_tro(request.user, NHAN_SU, GIAM_DOC)
    la_truong_phong = co_vai_tro(request.user, TRUONG_PHONG)
    if la_quan_ly_nhan_su:
        cac_phong_ban = PhongBan.objects.all()
    elif la_truong_phong:
        cac_phong_ban = PhongBan.objects.filter(pk=ho_so_cua_toi.phong_ban_id)
    else:
        cac_phong_ban = PhongBan.objects.none()
    # Nhận điều kiện tìm kiếm và lọc đơn từ URL.
    bo_loc = LocDonNghiPhepForm(cac_phong_ban, request.GET)
    cac_don = ap_dung_bo_loc(cac_don, bo_loc)

    # Xác định năm phép và tính số ngày phép đã sử dụng.
    if bieu_mau.is_bound:
        ngay_chon = bieu_mau.cleaned_data.get('ngay_bat_dau')
    else:
        ngay_chon = None

    if ngay_chon:
        nam_phep = ngay_chon.year
    else:
        nam_phep = timezone.localdate().year

    if ho_so_cua_toi:
        da_dung = tinh_ngay_phep_da_dung(ho_so_cua_toi, nam_phep)
    else:
        da_dung = 0

    return render(request, 'nghi_phep/list.html', {
        'cac_don': cac_don,
        'bieu_mau': bieu_mau,
        'bo_loc': bo_loc,
        'la_nguoi_duyet': la_nguoi_duyet,
        'ho_so_cua_toi': ho_so_cua_toi,
        'tab_hien_tai': tab_hien_tai,
        'dang_quan_ly': dang_quan_ly,
        'nam_phep': nam_phep,
        'so_ngay_phep_con_lai': max(0, SO_NGAY_PHEP_NAM - da_dung),
    })


@login_required
# Hiển thị thông tin chi tiết của đơn nghỉ phép.
def chi_tiet_don_nghi(request, ma_don):
    ma_nhan_vien = NhanVien.objects.filter(
        nguoi_dung=request.user
    ).values_list('pk', flat=True).first()
    # Chỉ lấy đơn mà người dùng có quyền xem.
    don = get_object_or_404(
        DonNghiPhep.objects.select_related(
            'nhan_vien', 'nhan_vien__phong_ban', 'nguoi_duyet'
        ),
        pk=ma_don,
        nhan_vien__in=nhan_vien_duoc_hien_thi(request.user),
    )
    # Kiểm tra quyền duyệt và quyền hủy đơn.
    duoc_duyet = (
        co_vai_tro(request.user, *VAI_TRO_DUOC_DUYET)
        and don.nhan_vien_id != ma_nhan_vien
    )
    duoc_huy = (
        don.trang_thai == 'cho_duyet'
        and don.nhan_vien_id == ma_nhan_vien
    )
    # Xác định tab quay lại.
    tab_quay_lai = 'manage' if duoc_duyet else 'mine'
    if request.GET.get('view') in ('mine', 'manage'):
        tab_quay_lai = request.GET.get('view')

    # Kiểm tra tệp minh chứng.
    if don.tep_dinh_kem:
        co_tep = don.tep_dinh_kem.storage.exists(
            don.tep_dinh_kem.name
        )
    else:
        co_tep = False

    return render(request, 'nghi_phep/detail.html', {
        'don': don,
        'duoc_duyet': duoc_duyet,
        'duoc_huy_don': duoc_huy,
        'so_ngay_nghi': don.so_ngay_nghi,
        'tab_quay_lai': tab_quay_lai,
        'co_tep_minh_chung': co_tep,
    })


@login_required
@require_POST
# Hủy đơn nghỉ phép của nhân viên đang đăng nhập.
def huy_don_nghi(request, ma_don):
    nhan_vien = NhanVien.objects.filter(nguoi_dung=request.user, dang_hoat_dong=True).first()
    if not nhan_vien:
        raise PermissionDenied

    # Thực hiện trong một giao dịch để tránh dữ liệu cập nhật không nhất quán.
    with transaction.atomic():
        don = get_object_or_404(
            DonNghiPhep.objects,
            pk=ma_don,
            nhan_vien=nhan_vien,
        )
        try:
            don.huy()
        # Thông báo lỗi nếu dữ liệu không hợp lệ hoặc đơn đã được xử lý.
        except ValidationError as loi:
            messages.error(request, '; '.join(loi.messages))
        else:
            messages.success(request, 'Đã hủy đơn nghỉ phép.')

    return redirect('nghi_phep:detail', ma_don=don.pk)


@login_required
@require_safe
# Cho phép người có quyền xem hoặc tải tệp minh chứng của đơn.
def tai_minh_chung(request, ma_don):
    # Tìm đơn nghỉ phép mà người dùng có quyền xem.
    don = get_object_or_404(
        DonNghiPhep,
        pk=ma_don,
        nhan_vien__in=nhan_vien_duoc_hien_thi(request.user),
    )
    if not don.tep_dinh_kem:
        raise Http404
    # Mở và trả tệp về trình duyệt.
    try:
        tep = don.tep_dinh_kem.open('rb')
        return FileResponse(tep)
    except FileNotFoundError:
        raise Http404


@login_required
@require_POST
# Xử lý yêu cầu duyệt hoặc từ chối đơn nghỉ phép.
def xu_ly_don_nghi(request, ma_don, thao_tac):
    yeu_cau_vai_tro(request.user, *VAI_TRO_DUOC_DUYET)

    # Tìm đơn thuộc phạm vi quản lý của người duyệt.
    don = get_object_or_404(
        DonNghiPhep,
        pk=ma_don,
        nhan_vien__in=nhan_vien_duoc_hien_thi(request.user),
    )

    # Không cho phép nhân viên tự duyệt đơn của mình.
    if NhanVien.objects.filter(
        nguoi_dung=request.user,
        pk=don.nhan_vien_id,
    ).exists():
        raise PermissionDenied

    # Kiểm tra thao tác hợp lệ.
    if thao_tac not in ('duyet', 'tu_choi'):
        messages.error(request, 'Thao tác không hợp lệ.')
        return redirect('nghi_phep:detail', ma_don=don.pk)

    # Lấy ghi chú của người duyệt.
    ghi_chu = request.POST.get('ghi_chu_duyet', '').strip()

    if thao_tac == 'tu_choi' and not ghi_chu:
        messages.error(request, 'Vui lòng nhập lý do từ chối.')
        return redirect('nghi_phep:detail', ma_don=don.pk)

    try:
        # Thực hiện các thay đổi trong cùng một giao dịch.
        with transaction.atomic():
            # Kiểm tra đơn vẫn đang chờ duyệt.
            don = DonNghiPhep.objects.get(pk=ma_don)
            if don.trang_thai != 'cho_duyet':
                raise ValidationError('Đơn này đã được xử lý.')

            if thao_tac == 'duyet':
                don.full_clean()

                # Tạo bản ghi cho từng ngày nghỉ.
                for i in range(don.so_ngay_nghi):
                    NgayNghi.objects.create(
                        don_nghi_phep=don,
                        ngay=don.ngay_bat_dau + timedelta(days=i),
                    )
                don.trang_thai = 'da_duyet'
            else:
                don.trang_thai = 'tu_choi'

            # Lưu thông tin xử lý đơn.
            don.ghi_chu_duyet = ghi_chu
            don.nguoi_duyet = request.user
            don.ngay_duyet = timezone.now()
            don.save()

            # Cập nhật bảng công nếu đơn được duyệt.
            if thao_tac == 'duyet':
                nam = don.ngay_bat_dau.year
                thang = don.ngay_bat_dau.month

                while (nam, thang) <= (
                    don.ngay_ket_thuc.year,
                    don.ngay_ket_thuc.month,
                ):
                    cap_nhat_tong_hop(don.nhan_vien, nam, thang)
                    if thang == 12:
                        nam += 1
                        thang = 1
                    else:
                        thang = thang + 1

    except ValidationError as loi:
        messages.error(request, '; '.join(loi.messages))

    except IntegrityError:
        messages.error(
            request,
            'Một ngày trong đơn đã có dữ liệu nghỉ phép. Vui lòng kiểm tra bảng công.'
        )

    else:
        messages.success(request, 'Đã cập nhật trạng thái đơn nghỉ phép.')

    return redirect('nghi_phep:detail', ma_don=don.pk)


