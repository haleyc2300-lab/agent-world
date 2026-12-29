"""The clerk audit log. Only adds its own table, and only when it is missing."""
from django.db import migrations, models


def create_missing(apps, schema_editor):
    model = apps.get_model("world", "ClerkAuditLog")
    if model._meta.db_table not in schema_editor.connection.introspection.table_names():
        schema_editor.create_model(model)


class Migration(migrations.Migration):

    dependencies = [
        ("world", "0009_phone_social_wardrobe"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.CreateModel(
                name="ClerkAuditLog",
                fields=[
                    ("id", models.BigAutoField(auto_created=True, primary_key=True,
                                               serialize=False, verbose_name="ID")),
                    ("action", models.CharField(max_length=60)),
                    ("tick_id", models.IntegerField(default=0)),
                    ("caller_label", models.CharField(max_length=120)),
                    ("outcome", models.CharField(max_length=10)),
                    ("created_at", models.DateTimeField(auto_now_add=True)),
                ],
                options={"db_table": "clerk_audit_log"},
            ),
        ]),
        migrations.RunPython(create_missing, migrations.RunPython.noop),
    ]
