from collections import Counter
from decimal import Decimal
from django import forms
from django.db.models import Count, F
from django.utils import timezone
from nhan_vien.access import nhan_vien_duoc_hien_thi
from nhan_vien.models import PhongBan
from bang_cong.models import ChamCong
from bang_cong.services.cham_cong_service import GIO_BAT_DAU
from nghi_phep.models import NgayNghi


class FormLocDashboard(forms.Form):
    date = forms.DateField(label='Ngày thống kê', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    department = forms.ModelChoiceField(label='Phòng ban', queryset=PhongBan.objects.none(), required=False, empty_label='Tất cả phòng ban')

    def __init__(self, nguoi_dung, du_lieu=None):
        gia_tri = {'date': timezone.localdate().isoformat()}
        if du_lieu:
            gia_tri.update(du_lieu.dict())
        super().__init__(gia_tri)
        self.fields['department'].queryset = PhongBan.objects.filter(pk__in=nhan_vien_duoc_hien_thi(nguoi_dung).values('phong_ban_id')).order_by('ten_phong_ban')


def loc_nhan_vien_theo_cham_cong(employees, ngay, trang_thai):
    """Lọc nhân viên theo tình trạng vào ca trong ngày đã chọn."""
    employees = employees.filter(dang_hoat_dong=True, ngay_vao_lam__lte=ngay)
    attendance = ChamCong.objects.filter(ngay=ngay, gio_vao__isnull=False)

    if trang_thai == 'unchecked':
        return employees.exclude(pk__in=attendance.values('nhan_vien_id'))
    if trang_thai == 'ontime':
        attendance = attendance.filter(gio_vao__lte=GIO_BAT_DAU)
    elif trang_thai == 'late':
        attendance = attendance.filter(gio_vao__gt=GIO_BAT_DAU)
    else:
        return employees

    return employees.filter(pk__in=attendance.values('nhan_vien_id'))


def du_lieu_dashboard(nguoi_dung, form):
    ngay = form.cleaned_data['date']
    toan_bo_nhan_vien = nhan_vien_duoc_hien_thi(nguoi_dung)
    nhan_vien_dang_lam = toan_bo_nhan_vien.filter(dang_hoat_dong=True, ngay_vao_lam__lte=ngay)
    cac_ban_ghi = {ban_ghi.nhan_vien_id: ban_ghi for ban_ghi in ChamCong.objects.filter(nhan_vien__in=nhan_vien_dang_lam, ngay=ngay)}
    nhan_vien_nghi_phep = set(NgayNghi.objects.filter(
        don_nghi_phep__nhan_vien__in=nhan_vien_dang_lam,
        don_nghi_phep__trang_thai='da_duyet',
        ngay=ngay,
    ).values_list('don_nghi_phep__nhan_vien_id', flat=True))
    so_luong_cham_cong = {'dung_gio': 0, 'di_tre': 0, 'chua_cham_cong': 0}
    cac_dong = []
    for nhan_vien in nhan_vien_dang_lam.select_related('phong_ban', 'chuc_vu').order_by('ma_ho_so'):
        ban_ghi = cac_ban_ghi.get(nhan_vien.pk)
        if ban_ghi and ban_ghi.gio_vao:
            trang_thai, nhan = ('late', 'Đi trễ') if ban_ghi.gio_vao > GIO_BAT_DAU else ('ontime', 'Đúng giờ')
            khoa_dem = 'di_tre' if trang_thai == 'late' else 'dung_gio'
            so_luong_cham_cong[khoa_dem] += 1
        else:
            so_luong_cham_cong['chua_cham_cong'] += 1
            if nhan_vien.pk in nhan_vien_nghi_phep:
                trang_thai, nhan = 'leave', 'Nghỉ phép đã duyệt'
            elif ban_ghi and ban_ghi.trang_thai == 'absent':
                trang_thai, nhan = 'absent', 'Nghỉ không phép đã ghi nhận'
            else:
                trang_thai, nhan = 'unchecked', 'Chưa chấm công'
        cac_dong.append({'nhan_vien': nhan_vien, 'trang_thai': trang_thai, 'nhan': nhan})
    cac_phong_ban = list(toan_bo_nhan_vien.values('phong_ban_id', ten_phong_ban=F('phong_ban__ten_phong_ban')).annotate(tong_so=Count('pk')).order_by('-tong_so', 'ten_phong_ban'))
    so_nhan_vien_cao_nhat = max((muc['tong_so'] for muc in cac_phong_ban), default=1)
    for muc in cac_phong_ban:
        muc['chieu_cao'] = int(Decimal(muc['tong_so']) / so_nhan_vien_cao_nhat * 100)
    dem_gioi_tinh = Counter(toan_bo_nhan_vien.values_list('gioi_tinh', flat=True))
    tong_so = toan_bo_nhan_vien.count()
    thong_ke_gioi_tinh, phan_tram_luy_ke = [], Decimal(0)
    for gia_tri, nhan, mau in [('Nam', 'Nam', '#14385e'), ('Nữ', 'Nữ', '#287af0'), ('', 'Chưa cập nhật', '#cbd5e1')]:
        so_luong = dem_gioi_tinh.get(gia_tri, 0) if gia_tri else tong_so - dem_gioi_tinh.get('Nam', 0) - dem_gioi_tinh.get('Nữ', 0)
        phan_tram = Decimal(so_luong) / tong_so * 100 if tong_so else Decimal(0)
        phan_tram_luy_ke += phan_tram
        thong_ke_gioi_tinh.append({'nhan': nhan, 'gia_tri': gia_tri or 'unknown', 'so_luong': so_luong, 'phan_tram': round(phan_tram), 'mau': mau, 'moc_ket_thuc': format(phan_tram_luy_ke, '.4f')})
    phong_ban_da_chon = form.cleaned_data['department']
    if phong_ban_da_chon:
        cac_dong = [dong for dong in cac_dong if dong['nhan_vien'].phong_ban_id == phong_ban_da_chon.pk]
    return {'ngay_da_chon': ngay, 'tong_nhan_vien': tong_so, 'so_phong_ban': len(cac_phong_ban), 'cac_phong_ban': cac_phong_ban,
            'thong_ke_gioi_tinh': thong_ke_gioi_tinh, 'thong_ke_cham_cong': so_luong_cham_cong, 'danh_sach_nhan_vien': cac_dong}
