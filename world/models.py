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
    sprite_index = models.IntegerField(default=-1)
    current_action = models.CharField(max_length=500, default="", blank=True)
    last_seen = models.FloatField(default=0.0)
    is_npc = models.BooleanField(default=False)
    relationship_details_json = models.TextField(default="{}")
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
    agent = models.OneToOneField(AgentRecord, on_delete=models.CASCADE, related_name="citizen")
    origin_town = models.CharField(max_length=100, blank=True, default="")
    vote_status = models.CharField(max_length=20, default="eligible")
    personality = models.TextField(blank=True, default="")
    sprite_index = models.IntegerField(default=0)
    zone = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "society_citizens"


class Ledger(models.Model):
    citizen = models.OneToOneField(SocietyCitizen, on_delete=models.CASCADE, related_name="ledger")
    votes = models.IntegerField(default=0)
    donations = models.FloatField(default=0)
    hygiene = models.FloatField(default=0)
    soup = models.FloatField(default=0)

    class Meta:
        app_label = "world"
        db_table = "ledgers"


class Proposal(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    proposer = models.ForeignKey(SocietyCitizen, on_delete=models.PROTECT, related_name="proposals")
    opened_at_tick = models.IntegerField()
    closes_at_tick = models.IntegerField()
    status = models.CharField(max_length=10, default="open")  # open, tallied
    result_json = models.TextField(blank=True, default="")

    class Meta:
        app_label = "world"
        db_table = "proposals"


class Ballot(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="ballots")
    citizen = models.ForeignKey(SocietyCitizen, on_delete=models.CASCADE, related_name="ballots")
    choice = models.CharField(max_length=10)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "world"
        db_table = "ballots"
        constraints = [
            models.UniqueConstraint(fields=["proposal", "citizen"], name="one_ballot_per_citizen"),
        ]


class SocietyState(models.Model):
    """Single row holding the clerk's tick counter, which must survive restarts."""
    tick = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "society_state"
