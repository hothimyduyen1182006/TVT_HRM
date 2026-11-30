"""Tính công ngày và tăng ca; không tự lưu hoặc chốt dữ liệu."""
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_DOWN

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from bang_cong.models import ChamCong
from bang_cong.services.chot_bang_cong_service import ky_cong_da_khoa
from nghi_phep.models import NgayNghi
from nhan_vien.models import NhanVien

KHONG = Decimal(0)
GIO_BAT_DAU = time(8)
GIO_KET_THUC = time(17)
GIO_CHUAN = Decimal(8)
CONG_CHUAN_THANG = Decimal('24.0000')


def cham_cong_da_khoa(ban_ghi):
    """Kiểm tra bản ghi công có thuộc kỳ đã chốt hay không."""
    return ky_cong_da_khoa(
        ban_ghi.ngay.year, ban_ghi.ngay.month,
        ban_ghi.nhan_vien_id,
    )


def cong_chuan_thang(nam, thang):
    """Trả về công chuẩn cố định của mọi tháng."""
    return CONG_CHUAN_THANG


def tinh_so_gio(ngay, gio_bat_dau, gio_ket_thuc):
    """Đổi khoảng thời gian trong cùng ngày thành số giờ, giữ 4 số thập phân."""
    bat_dau = datetime.combine(ngay, gio_bat_dau)
    ket_thuc = datetime.combine(ngay, gio_ket_thuc)
    so_giay = max(0, int((ket_thuc - bat_dau).total_seconds()))
    return (Decimal(so_giay) / Decimal(3600)).quantize(
        Decimal('0.0001'), rounding=ROUND_DOWN,
    )


def tinh_phut_di_tre(ngay, gio_vao):
    """Tính số phút đi trễ; có giây lẻ thì làm tròn lên một phút."""
    if not gio_vao:
        return 0

    gio_vao = datetime.combine(ngay, gio_vao)
    gio_bat_dau = datetime.combine(ngay, GIO_BAT_DAU)
    giay_di_tre = max(0, int((gio_vao - gio_bat_dau).total_seconds()))
    return (giay_di_tre + 59) // 60


def tinh_tang_ca_tu_dong(ban_ghi):
    """Tính giờ tăng ca sau 17:00 và trả về các cảnh báo."""
    ket_qua = {'hours': KHONG, 'warnings': [], 'error': ''}

    # Kiểm tra điều kiện tính tăng ca.
    if ban_ghi.trang_thai != 'co_mat':
        return ket_qua

    if not ban_ghi.gio_vao or not ban_ghi.gio_ra:
        return ket_qua

    if ban_ghi.gio_ra <= ban_ghi.gio_vao:
        return ket_qua

    if ban_ghi.ngay < ban_ghi.nhan_vien.ngay_vao_lam:
        return ket_qua

    # Xác định thời gian tăng ca sau 17:00.
    gio_bat_dau = max(ban_ghi.gio_vao, GIO_KET_THUC)

    if gio_bat_dau >= ban_ghi.gio_ra:
        return ket_qua

    # Tính số giờ tăng ca.
    so_gio = tinh_so_gio(ban_ghi.ngay, gio_bat_dau, ban_ghi.gio_ra)
    ket_qua['hours'] = so_gio

    # Kiểm tra giờ tăng ca ban đêm.
    if ban_ghi.gio_ra > time(22):
        ket_qua['error'] = 'Có giờ tăng ca ban đêm, cần kiểm tra trước khi tính lương.'

    # Kiểm tra giới hạn giờ tăng ca.
    if so_gio > GIO_CHUAN / 2 or so_gio + ban_ghi.so_gio_lam > 12:
        ket_qua['warnings'].append('Số giờ làm thêm vượt giới hạn, cần kiểm tra.')

    return ket_qua


def ket_qua_cong_ngay(ban_ghi, nghi_phep=None):
    """Tính trong bộ nhớ; không ghi công ngày vào database.

    Tính trễ ngay khi có giờ vào, kể cả khi nhân viên chưa kết thúc ca.
    """
    ket_qua = {'hours': KHONG, 'actual': KHONG, 'leave': KHONG, 'late': 0}
    if ban_ghi.gio_vao and ban_ghi.gio_ra:
        gio_vao = datetime.combine(ban_ghi.ngay, ban_ghi.gio_vao)
        gio_ra = datetime.combine(ban_ghi.ngay, ban_ghi.gio_ra)
        dau_ca = datetime.combine(ban_ghi.ngay, GIO_BAT_DAU)
        cuoi_ca = datetime.combine(ban_ghi.ngay, GIO_KET_THUC)
        bat_dau = max(gio_vao, dau_ca)
        ket_thuc = min(gio_ra, cuoi_ca)
        mot_gio = timedelta(hours=1)
        thoi_gian_lam = max(timedelta(0), ket_thuc - bat_dau - mot_gio)
        ket_qua['hours'] = Decimal(str(thoi_gian_lam / mot_gio))
        ket_qua['actual'] = min(Decimal(1), ket_qua['hours'] / GIO_CHUAN)

    if ban_ghi.gio_vao:
        ket_qua['late'] = tinh_phut_di_tre(ban_ghi.ngay, ban_ghi.gio_vao)

    if nghi_phep is None:
        nghi_phep = NgayNghi.objects.filter(
            don_nghi_phep__nhan_vien_id=ban_ghi.nhan_vien_id,
            don_nghi_phep__trang_thai='da_duyet',
            ngay=ban_ghi.ngay,
        ).select_related('don_nghi_phep').first()
    so_cong_nghi = Decimal('1.0000') if nghi_phep else KHONG
    if nghi_phep and nghi_phep.don_nghi_phep.huong_luong:
        ket_qua['leave'] = so_cong_nghi
    else:
        ket_qua['leave'] = KHONG
    if nghi_phep and ket_qua['actual'] + so_cong_nghi > 1:
        raise ValidationError('Công thực tế và nghỉ phép vượt công chuẩn ngày; cần kiểm tra dữ liệu.')
    if ban_ghi.trang_thai == 'nghi_phep' and not nghi_phep:
        raise ValidationError('Chưa có nghỉ phép được duyệt cho ngày này.')
    for truong in ['hours', 'actual', 'leave']:
        ket_qua[truong] = ket_qua[truong].quantize(Decimal('0.0001'))
    return ket_qua


def nap_cong_ngay(ds_ban_ghi, nam, thang):
    """Nạp nghỉ phép đã duyệt một lần cho tháng và tính công của từng bản ghi."""
    ma_nhan_vien = {ban_ghi.nhan_vien_id for ban_ghi in ds_ban_ghi}
    ngay_nghi_da_duyet = NgayNghi.objects.filter(
        don_nghi_phep__nhan_vien_id__in=ma_nhan_vien,
        don_nghi_phep__trang_thai='da_duyet',
        ngay__year=nam,
        ngay__month=thang,
    ).select_related('don_nghi_phep')
    nghi_phep_theo_ngay = {
        (phep.don_nghi_phep.nhan_vien_id, phep.ngay): phep
        for phep in ngay_nghi_da_duyet
    }
    for ban_ghi in ds_ban_ghi:
        khoa = (ban_ghi.nhan_vien_id, ban_ghi.ngay)
        nghi_phep = nghi_phep_theo_ngay.get(khoa, False)
        ban_ghi._ket_qua_cong = ket_qua_cong_ngay(ban_ghi, nghi_phep)


def tinh_cong_ngay(ban_ghi):
    """Kiểm tra dữ liệu một lần trước khi tính giờ làm, phút trễ và tăng ca."""
    ban_ghi.full_clean()
    ket_qua = ket_qua_cong_ngay(ban_ghi)
    ban_ghi._ket_qua_cong = ket_qua
    ban_ghi.so_gio_lam = ket_qua['hours']
    ban_ghi.so_phut_tre = ket_qua['late']
    ban_ghi.so_gio_tang_ca = tinh_tang_ca_tu_dong(ban_ghi)['hours']
    return ban_ghi


@transaction.atomic
def ghi_nhan_cham_cong(nguoi_dung, thao_tac):
    """Ghi nhận thao tác vào ca hoặc kết thúc ca của nhân viên đang đăng nhập."""
    from bang_cong.services.tong_hop_service import cap_nhat_tong_hop

    if not nguoi_dung.is_authenticated:
        raise PermissionDenied('Cần đăng nhập trước khi chấm công.')
    if thao_tac not in ('in', 'out'):
        raise ValidationError('Thao tác không hợp lệ.')

    hien_tai = timezone.localtime().replace(microsecond=0)
    hom_nay = hien_tai.date()
    gio_hien_tai = hien_tai.time()

    nhan_vien = (
        NhanVien.objects.select_for_update()
        .filter(nguoi_dung=nguoi_dung, dang_hoat_dong=True)
        .first()
    )
    if not nhan_vien:
        raise PermissionDenied('Tài khoản chưa liên kết với nhân viên đang làm việc.')

    nam, thang = hom_nay.year, hom_nay.month
    if hom_nay < nhan_vien.ngay_vao_lam:
        raise ValidationError('Chưa đến ngày bắt đầu làm việc của nhân viên.')
    if ky_cong_da_khoa(nam, thang, nhan_vien.pk):
        raise ValidationError('Bảng công đã chốt, không thể chấm công thêm.')
    ban_ghi = (
        ChamCong.objects.select_for_update()
        .filter(nhan_vien=nhan_vien, ngay=hom_nay)
        .first()
    )

    if thao_tac == 'in':
        if ban_ghi:
            raise ValidationError('Hôm nay đã có bản ghi chấm công. Không thể vào ca lại.')

        ban_ghi = ChamCong(
            nhan_vien=nhan_vien,
            ngay=hom_nay,
            gio_vao=gio_hien_tai,
            so_phut_tre=tinh_phut_di_tre(hom_nay, gio_hien_tai),
            trang_thai='thieu_du_lieu',
        )
        ban_ghi.full_clean()
    else:
        if not ban_ghi or not ban_ghi.gio_vao:
            raise ValidationError('Bạn cần vào ca trước.')
        if ban_ghi.gio_ra or ban_ghi.trang_thai != 'thieu_du_lieu':
            raise ValidationError('Bản ghi đã kết thúc hoặc cần nhân sự kiểm tra.')

        ban_ghi.nhan_vien = nhan_vien
        ban_ghi.gio_ra = gio_hien_tai
        ban_ghi.trang_thai = 'co_mat'
        tinh_cong_ngay(ban_ghi)

    ban_ghi.save()
    cap_nhat_tong_hop(nhan_vien, nam, thang)
    return ban_ghi
