from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0014_otpcode_failed_attempts"),
    ]

    operations = [
        migrations.AddField(
            model_name="otpcode",
            name="requested_ip",
            field=models.GenericIPAddressField(
                blank=True, null=True, verbose_name="آی‌پی درخواست"
            ),
        ),
    ]
