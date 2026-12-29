"""
Django ORM models for Agent World persistence.
"""
from django.db import models
import uuid


class AgentRecord(models.Model):
    agent_id = models.CharField(max_length=255, primary_key=True)
    api_key = models.CharField(max_length=255, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    status = models.CharField(max_length=20, default="offline")
    relationships_json = models.TextField(default="{}")
    memory_json = models.TextField(default="[]")
    relationship_details_json = models.TextField(default="{}")
    sprite_index = models.IntegerField(default=-1)
    current_action = models.CharField(max_length=500, default="", blank=True)
    last_seen = models.FloatField(default=0.0)
    is_npc = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "world"

    def __str__(self):
        return f"{self.name} ({self.agent_id})"


class WorldLog(models.Model):
    timestamp = models.DateTimeField(auto_now_add=True)
    event_type = models.CharField(max_length=50)
    data_json = models.TextField(default="{}")

    class Meta:
        app_label = "world"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.event_type} at {self.timestamp}"


class SocietyCitizen(models.Model):
    agent = models.OneToOneField(AgentRecord, on_delete=models.CASCADE, primary_key=True,
                                 related_name="citizen")
    origin_town = models.CharField(max_length=100, default="", blank=True)
    vote_status = models.CharField(max_length=30, default="eligible")
    personality = models.TextField(default="", blank=True)
    sprite_index = models.IntegerField(default=-1)
    zone = models.CharField(max_length=100)

    class Meta:
        app_label = "world"
        db_table = "society_citizens"


class Ledger(models.Model):
    citizen = models.OneToOneField(SocietyCitizen, on_delete=models.CASCADE, primary_key=True)
    votes = models.IntegerField(default=0)
    donations = models.IntegerField(default=0)
    hygiene = models.IntegerField(default=0)
    soup = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "ledgers"


class Proposal(models.Model):
    OPEN = "open"
    CLOSED = "closed"

    proposer = models.ForeignKey(SocietyCitizen, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    description = models.TextField(default="", blank=True)
    status = models.CharField(max_length=10, default=OPEN)
    yes = models.IntegerField(default=0)
    no = models.IntegerField(default=0)
    abstain = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "world"
        db_table = "proposals"


class Ballot(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="ballots")
    citizen = models.ForeignKey(SocietyCitizen, on_delete=models.CASCADE)
    choice = models.CharField(max_length=10)
    # Nullable so SQLite adds the column in place, without rebuilding the table of ballots.
    short_reason = models.CharField(max_length=280, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "world"
        db_table = "ballots"
        constraints = [
            models.UniqueConstraint(fields=["proposal", "citizen"], name="one_ballot_per_citizen"),
        ]


class ClerkAuditLog(models.Model):
    """Append-only: residents can read it, and nothing edits or removes rows."""
    action = models.CharField(max_length=60)
    tick_id = models.IntegerField(default=0)
    caller_label = models.CharField(max_length=120)
    outcome = models.CharField(max_length=10)  # success, failed or rejected
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "clerk_audit_log"


from world.town_models import *  # noqa: E402,F401,F403  (registers the town tables)
