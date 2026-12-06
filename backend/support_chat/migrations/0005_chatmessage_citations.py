from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("support_chat", "0004_chatmessage_is_order_lookup")]
    operations = [
        migrations.AddField(model_name="chatmessage", name="citations",
                            field=models.JSONField(blank=True, default=list)),
    ]
