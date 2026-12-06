from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("support_tickets", "0002_supportticket_zoho_attempted_at_and_more")]
    operations = [
        migrations.CreateModel(
            name="ClickUpHandoff",
            fields=[
                ("zoho_id", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("zoho_number", models.CharField(blank=True, max_length=24)),
                ("zoho_url", models.URLField(blank=True, max_length=400)),
                ("source_created_at", models.DateTimeField()),
                ("destination", models.CharField(max_length=64)),
                ("clickup_task_id", models.CharField(blank=True, max_length=64)),
                ("clickup_task_url", models.URLField(blank=True, max_length=400)),
                ("state", models.CharField(choices=[("queued", "Queued"), ("sending", "Delivery started"),
                    ("complete", "Task linked"), ("failed", "Rejected by ClickUp"), ("uncertain", "Verify in ClickUp")],
                    default="queued", max_length=12)),
                ("error", models.CharField(blank=True, max_length=64)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"indexes": [models.Index(fields=["destination", "state", "source_created_at"], name="clickup_handoff_queue")]},
        ),
        migrations.CreateModel(name="ClickUpPollCheckpoint", fields=[
            ("stream", models.CharField(max_length=64, primary_key=True, serialize=False)),
            ("checked_through", models.DateTimeField()),
        ]),
    ]
