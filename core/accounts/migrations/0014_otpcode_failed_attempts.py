from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0013_alter_user_phone_number"),
    ]

    operations = [
        migrations.AddField(
            model_name="otpcode",
            name="failed_attempts",
            field=models.PositiveSmallIntegerField(
                default=0, verbose_name="تلاش ناموفق"
            ),
        ),
    ]
