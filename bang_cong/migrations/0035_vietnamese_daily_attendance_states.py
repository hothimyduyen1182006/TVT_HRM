from django.db import migrations, models


def doi_trang_thai_sang_tieng_viet(apps, schema_editor):
    ChamCong = apps.get_model('attendance', 'ChamCong')
    alias = schema_editor.connection.alias
    gia_tri_moi = {
        'present': 'co_mat',
        'leave': 'nghi_phep',
        'absent': 'vang_khong_phep',
        'incomplete': 'thieu_du_lieu',
    }
    for gia_tri_cu, gia_tri_tieng_viet in gia_tri_moi.items():
        ChamCong.objects.using(alias).filter(trang_thai=gia_tri_cu).update(
            trang_thai=gia_tri_tieng_viet,
        )


def doi_trang_thai_sang_tieng_anh(apps, schema_editor):
    ChamCong = apps.get_model('attendance', 'ChamCong')
    alias = schema_editor.connection.alias
    gia_tri_cu = {
        'co_mat': 'present',
        'nghi_phep': 'leave',
        'vang_khong_phep': 'absent',
        'thieu_du_lieu': 'incomplete',
    }
    for gia_tri_tieng_viet, gia_tri_english in gia_tri_cu.items():
        ChamCong.objects.using(alias).filter(trang_thai=gia_tri_tieng_viet).update(
            trang_thai=gia_tri_english,
        )


class Migration(migrations.Migration):
    dependencies = [
        ('attendance', '0034_tieng_viet_rang_buoc_cham_cong'),
    ]

    operations = [
        migrations.RunPython(doi_trang_thai_sang_tieng_viet, doi_trang_thai_sang_tieng_anh),
        migrations.AlterField(
            model_name='chamcong',
            name='trang_thai',
            field=models.CharField(
                choices=[
                    ('co_mat', 'Có mặt'),
                    ('nghi_phep', 'Nghỉ phép'),
                    ('vang_khong_phep', 'Nghỉ không phép'),
                    ('thieu_du_lieu', 'Thiếu dữ liệu'),
                ],
                max_length=15,
                verbose_name='Trạng thái',
            ),
        ),
    ]
