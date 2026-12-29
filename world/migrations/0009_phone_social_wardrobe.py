"""
Phone, social feed, voter registration and closets.

Safe to run again: tables and the column are only added when missing, and only
empty closets are filled. The column is nullable so SQLite adds it in place,
without rebuilding citizen_life, and no other column is written.
"""
import json

from django.db import migrations, models

from world.wardrobe import starting_closet

NEW_MODELS = ["PhoneMessage", "SocialPost", "VoterRegistration"]


def create_missing(apps, schema_editor):
    connection = schema_editor.connection
    tables = set(connection.introspection.table_names())
    for name in NEW_MODELS:
        model = apps.get_model("world", name)
        if model._meta.db_table not in tables:
            schema_editor.create_model(model)

    CitizenLife = apps.get_model("world", "CitizenLife")
    with connection.cursor() as cursor:
        columns = {c.name for c in connection.introspection.get_table_description(cursor, "citizen_life")}
    if "wardrobe_json" not in columns:
        schema_editor.add_field(CitizenLife, CitizenLife._meta.get_field("wardrobe_json"))


def seed_closets(apps, schema_editor):
    db = schema_editor.connection.alias
    CitizenLife = apps.get_model("world", "CitizenLife")
    Household = apps.get_model("world", "Household")
    pets = set()
    for home in Household.objects.using(db).all():
        pets.update(json.loads(home.pet_ids_json or "[]"))
    for life in CitizenLife.objects.using(db).filter(wardrobe_json__isnull=True).select_related("citizen"):
        pet = life.pk in pets or life.citizen.vote_status == "ineligible_pet"
        closet = [] if pet else starting_closet(life.appearance_json)
        CitizenLife.objects.using(db).filter(pk=life.pk).update(wardrobe_json=json.dumps(closet))


class Migration(migrations.Migration):

    dependencies = [
        ("world", "0008_town_life"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.CreateModel(
                name="PhoneMessage",
                fields=[
                    ("msg_id", models.AutoField(primary_key=True, serialize=False)),
                    ("tick_id", models.IntegerField(default=0)),
                    ("kind", models.CharField(default="text", max_length=4)),
                    ("from_id", models.CharField(db_index=True, max_length=255)),
                    ("to_id", models.CharField(db_index=True, max_length=255)),
                    ("body", models.TextField(blank=True, default="")),
                    ("duration_sec", models.IntegerField(default=0)),
                    ("created_at", models.DateTimeField(auto_now_add=True)),
                ],
                options={"db_table": "phone_messages"},
            ),
            migrations.CreateModel(
                name="SocialPost",
                fields=[
                    ("post_id", models.AutoField(primary_key=True, serialize=False)),
                    ("tick_id", models.IntegerField(default=0)),
                    ("author_id", models.CharField(db_index=True, max_length=255)),
                    ("body", models.TextField()),
                    ("likes_json", models.TextField(blank=True, default="[]")),
                    ("created_at", models.DateTimeField(auto_now_add=True)),
                ],
                options={"db_table": "social_posts"},
            ),
            migrations.CreateModel(
                name="VoterRegistration",
                fields=[
                    ("citizen_id", models.CharField(max_length=255, primary_key=True, serialize=False)),
                    ("tick_id", models.IntegerField(default=0)),
                    ("created_at", models.DateTimeField(auto_now_add=True)),
                ],
                options={"db_table": "voter_registrations"},
            ),
            migrations.AddField(
                model_name="citizenlife",
                name="wardrobe_json",
                field=models.TextField(blank=True, null=True),
            ),
        ]),
        migrations.RunPython(create_missing, migrations.RunPython.noop),
        migrations.RunPython(seed_closets, migrations.RunPython.noop),
    ]
