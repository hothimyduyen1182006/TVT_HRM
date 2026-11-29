from django.conf import settings
from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def gan_nhan_vien(apps, schema_editor):
    alias = schema_editor.connection.alias
    bang_thuong = apps.get_model('bonuses', 'Thuong').objects.using(alias)
    nhan_vien = apps.get_model('employees', 'NhanVien').objects.using(alias)
    ho_so = nhan_vien.filter(nguoi_dung_id=OuterRef('nguoi_dung_id'))
    bang_thuong.update(nhan_vien_id=Subquery(ho_so.values('pk')[:1]))
    ma_thieu = list(bang_thuong.filter(nhan_vien__isnull=True)
                   .order_by('pk').values_list('pk', flat=True)[:10])
    if ma_thieu:
        raise RuntimeError(
            'Không thể chuyển bảng thưởng vì tài khoản chưa có hồ sơ nhân viên. '
            f'Mã bảng cần kiểm tra: {", ".join(ma_thieu)}.'
        )


def khoi_phuc_nguoi_dung(apps, schema_editor):
    alias = schema_editor.connection.alias
    bang_thuong = apps.get_model('bonuses', 'Thuong').objects.using(alias)
    nhan_vien = apps.get_model('employees', 'NhanVien').objects.using(alias)
    ho_so = nhan_vien.filter(pk=OuterRef('nhan_vien_id'))
    bang_thuong.update(nguoi_dung_id=Subquery(ho_so.values('nguoi_dung_id')[:1]))


class Migration(migrations.Migration):
    dependencies = [
        ('bonuses', '0015_trang_thai_tieng_viet'),
        ('employees', '0012_remove_phongban_cho_phep_tang_ca'),
    ]

    operations = [
        migrations.AddField(
            model_name='thuong',
            name='nhan_vien',
            field=models.ForeignKey(
                'employees.nhanvien', on_delete=models.PROTECT, null=True,
                related_name='bang_thuong', db_column='nhan_vien',
            ),
        ),
        migrations.RemoveConstraint('thuong', 'thuong_moi_nguoi_mot_ky'),
        migrations.AlterField(
            model_name='thuong',
            name='nguoi_dung',
            field=models.ForeignKey(
                settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                related_name='bang_thuong', db_column='nguoi_dung',
            ),
        ),
        migrations.RunPython(gan_nhan_vien, khoi_phuc_nguoi_dung),
        migrations.RemoveField('thuong', 'nguoi_dung'),
        migrations.RenameField('thuong', 'nhan_vien', 'nguoi_dung'),
        migrations.AlterField(
            model_name='thuong',
            name='nguoi_dung',
            field=models.ForeignKey(
                'employees.nhanvien', on_delete=models.PROTECT,
                related_name='bang_thuong', db_column='nguoi_dung',
            ),
        ),
        migrations.AlterModelOptions(
            name='thuong',
            options={'ordering': ['nguoi_dung__ma_ho_so', '-nam', '-thang']},
        ),
        migrations.AddConstraint(
            model_name='thuong',
            constraint=models.UniqueConstraint(
                fields=['nguoi_dung', 'nam', 'thang'], name='thuong_moi_nguoi_mot_ky',
            ),
        ),
    ]
