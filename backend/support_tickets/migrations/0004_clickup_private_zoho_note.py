from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("support_tickets", "0003_clickup_handoff")]

    operations = [
        migrations.AddField(
            model_name="clickuphandoff", name="zoho_note_state",
            field=models.CharField(blank=True, max_length=12, choices=[
                ("sending", "Comment started"), ("complete", "Private comment posted"),
                ("failed", "Comment rejected"), ("uncertain", "Verify comment in Zoho"),
            ]),
        ),
        migrations.AddField(
            model_name="clickuphandoff", name="zoho_comment_id",
            field=models.CharField(blank=True, max_length=64),
        ),
        migrations.AddField(
            model_name="clickuphandoff", name="zoho_note_error",
            field=models.CharField(blank=True, max_length=64),
        ),
    ]
