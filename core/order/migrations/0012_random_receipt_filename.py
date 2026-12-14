import django.core.validators
from django.db import migrations, models

import order.models


class Migration(migrations.Migration):

    dependencies = [
        ("order", "0011_orderitemmodel_stock_deducted"),
    ]

    operations = [
        migrations.AlterField(
            model_name="cardtocardreceipt",
            name="image",
            field=models.ImageField(
                upload_to=order.models.receipt_upload_path,
                validators=[
                    django.core.validators.FileExtensionValidator(
                        allowed_extensions=["jpg", "jpeg", "png", "webp"]
                    )
                ],
                verbose_name="عکس رسید",
            ),
        ),
    ]
