from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('attendance', '0033_doi_ten_khoa_chinh_bang_cong'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='chamcong',
            name='unique_employee_attendance_date',
        ),
        migrations.AddConstraint(
            model_name='chamcong',
            constraint=models.UniqueConstraint(
                fields=('nhan_vien', 'ngay'),
                name='duy_nhat_nhan_vien_ngay_cham_cong',
            ),
        ),
        migrations.RemoveConstraint(
            model_name='chamcong',
            name='valid_checkout',
        ),
        migrations.AddConstraint(
            model_name='chamcong',
            constraint=models.CheckConstraint(
                condition=models.Q(gio_ra__gt=models.F('gio_vao')),
                name='gio_ra_sau_gio_vao',
            ),
        ),
        migrations.AlterField(
            model_name='chamcong',
            name='gio_vao',
            field=models.TimeField(blank=True, null=True, verbose_name='Giờ vào'),
        ),
        migrations.AlterField(
            model_name='chamcong',
            name='gio_ra',
            field=models.TimeField(blank=True, null=True, verbose_name='Giờ ra'),
        ),
    ]
