from django.db import migrations, models


def danh_so_phieu_luong(apps, schema_editor):
    Luong = apps.get_model('payroll', 'Luong')
    phieu_luong = Luong.objects.using(schema_editor.connection.alias)
    cac_ma = list(phieu_luong.order_by('pk').values_list('pk', flat=True))
    ma_so_da_co = {
        ma for ma in cac_ma
        if ma.isascii() and ma.isdecimal() and str(int(ma)) == ma and 0 < int(ma) < 2**63 - 1
    }

    so_tiep_theo = 1
    for ma_cu in cac_ma:
        if ma_cu in ma_so_da_co:
            continue
        while str(so_tiep_theo) in ma_so_da_co:
            so_tiep_theo += 1
        phieu_luong.filter(pk=ma_cu).update(ma_luong=str(so_tiep_theo))
        so_tiep_theo += 1


class Migration(migrations.Migration):
    dependencies = [
        ('payroll', '0026_phieu_luong_khong_bat_buoc_thuong'),
    ]

    operations = [
        migrations.RunPython(danh_so_phieu_luong),
        migrations.AlterField(
            model_name='luong',
            name='ma_luong',
            field=models.BigAutoField(primary_key=True, serialize=False),
        ),
        migrations.AlterField(
            model_name='luong',
            name='tong_hop',
            field=models.OneToOneField(on_delete=models.PROTECT, to='attendance.tonghopcong'),
        ),
        migrations.AlterField(
            model_name='luong',
            name='tong_thuong',
            field=models.OneToOneField(
                blank=True, null=True, on_delete=models.PROTECT, to='bonuses.thuong',
            ),
        ),
    ]
