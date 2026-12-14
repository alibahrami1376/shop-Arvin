from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("order", "0010_receipt_optional_payer_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderitemmodel",
            name="stock_deducted",
            field=models.PositiveIntegerField(
                blank=True,
                editable=False,
                null=True,
                verbose_name="تعداد کسرشده از موجودی",
            ),
        ),
    ]
