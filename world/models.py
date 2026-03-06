"""
Django ORM models for Agent World persistence.
"""
from django.db import models
import uuid


class AgentRecord(models.Model):
    agent_id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    api_key = models.UUIDField(unique=True, db_index=True)
    name = models.CharField(max_length=100)
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    status = models.CharField(max_length=20, default="offline")
    relationships_json = models.TextField(default="{}")
    memory_json = models.TextField(default="[]")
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
