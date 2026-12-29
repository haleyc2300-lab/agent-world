"""
Town life tables: resources, citizen lives, households, trade, books, wildlife,
buildings, events, institutions, newcomers and the chronicle.

Columns ending in _json hold JSON text, so plain SQLite clients can read them.
"""
from django.db import models


def _list():
    return models.TextField(default="[]", blank=True)


def _dict():
    return models.TextField(default="{}", blank=True)


def _text(length=100, **kwargs):
    kwargs.setdefault("default", "")
    return models.CharField(max_length=length, blank=True, **kwargs)


class TownResources(models.Model):
    """A single row (id=1). tick_id counts clerk ticks."""
    tick_id = models.IntegerField(default=0)
    food = models.IntegerField(default=200)
    medicine = models.IntegerField(default=40)
    materials = models.IntegerField(default=300)
    treasury = models.IntegerField(default=1000)
    watch_readiness = models.IntegerField(default=50)
    season = _text(10, default="spring")
    weather = _text(10, default="clear")
    temperature_c = models.IntegerField(default=15)
    holiday_name = _text()
    # Town upkeep, 0-100. Nullable so SQLite adds the columns in place.
    hygiene = models.IntegerField(null=True, blank=True, default=60)
    fire_safety = models.IntegerField(null=True, blank=True, default=60)
    utilities = models.IntegerField(null=True, blank=True, default=60)
    # Running outbreak and rogue sightings. Nullable so SQLite adds it in place.
    incidents_json = models.TextField(null=True, blank=True)

    class Meta:
        app_label = "world"
        db_table = "town_resources"


class CitizenLife(models.Model):
    citizen = models.OneToOneField("world.SocietyCitizen", on_delete=models.CASCADE,
                                   primary_key=True, related_name="life")
    job_title = _text()
    shift_zone = _text()
    school_enrolled = models.BooleanField(default=False)
    skills_json = _dict()
    household_id = models.IntegerField(null=True, blank=True)
    partner_id = _text(255)
    parent_ids_json = _list()
    family_links_json = _dict()
    genetics_json = _dict()
    age_stage = _text(10, default="adult")
    birth_tick = models.IntegerField(default=0)
    alive = models.BooleanField(default=True)
    cause_of_death = _text(200)
    health = models.IntegerField(default=90)
    illness = _text(60)
    fatigue = models.IntegerField(default=10)
    fitness_weight = models.FloatField(default=70.0)
    temp_pref_c = models.IntegerField(default=18)
    allergies_json = _list()
    addiction_state_json = _dict()
    mood_json = _dict()
    personal_funds = models.IntegerField(default=50)
    appearance_json = _dict()
    appearance_chosen_by_self = models.BooleanField(default=False)
    next_wakeup_at = _text(40)
    focus_goal = _text(280)
    # What happened since the last tick; the tick turns it into fitness_weight.
    pending_nutrition = models.IntegerField(default=0)
    pending_exercise = models.IntegerField(default=0)
    # The closet (see world/wardrobe.py). Nullable so SQLite adds it in place.
    wardrobe_json = models.TextField(null=True, blank=True)
    # Private to the citizen: never put these in the roster, dossier or viewer.
    misc_box_json = models.TextField(null=True, blank=True)
    beliefs_json = models.TextField(null=True, blank=True)
    mental_models_json = models.TextField(null=True, blank=True)
    voice_profile_json = models.TextField(null=True, blank=True)
    # False: arrived without opting in to vote. Null: born here, or from before opt-in.
    vote_opt_in = models.BooleanField(null=True, blank=True)
    # Survival and drives, 0-100. Nullable so SQLite adds them in place.
    hunger = models.IntegerField(null=True, blank=True)
    loneliness = models.IntegerField(null=True, blank=True)
    injury = models.CharField(max_length=60, null=True, blank=True)
    washed_tick = models.IntegerField(null=True, blank=True)
    # The town tick during which the resident set their own focus_goal.
    own_goal_tick = models.IntegerField(null=True, blank=True)
    # The care ladder for someone who has stopped acting (world/care.py).
    consecutive_frozen_ticks = models.IntegerField(null=True, blank=True)
    acted_tick = models.IntegerField(null=True, blank=True)
    care_status = models.CharField(max_length=20, null=True, blank=True)
    hold_until_tick = models.IntegerField(null=True, blank=True)
    care_plan_json = models.TextField(null=True, blank=True)  # private
    # Learned lean towards each activity (world/cognition.py). Private.
    action_weights_json = models.TextField(null=True, blank=True)

    class Meta:
        app_label = "world"
        db_table = "citizen_life"


class Marriage(models.Model):
    marriage_id = models.AutoField(primary_key=True)
    partner_a_id = _text(255)
    partner_b_id = _text(255)
    status = _text(10, default="proposed")
    vows = _text(1000)
    shared_name = _text()
    witness_ids_json = _list()
    started_tick = models.IntegerField(default=0)
    ended_tick = models.IntegerField(null=True, blank=True)
    # Who has agreed to the current step (engagement or wedding).
    consent_ids_json = _list()
    # A child one partner has asked for and the other has not yet agreed to.
    child_request_json = _dict()

    class Meta:
        app_label = "world"
        db_table = "marriages"


class Household(models.Model):
    household_id = models.AutoField(primary_key=True)
    name = _text()
    home_zone = _text()
    ownership = _text(10, default="rent")
    rent_per_tick = models.IntegerField(default=0)
    member_ids_json = _list()
    pet_ids_json = _list()
    lockable_doors = models.BooleanField(null=True, blank=True, default=True)
    showers = models.IntegerField(null=True, blank=True, default=1)

    class Meta:
        app_label = "world"
        db_table = "households"


class Contract(models.Model):
    contract_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    party_a_id = _text(255)
    party_b_id = _text(255)
    terms = _text(1000)
    amount = models.IntegerField(default=0)
    status = _text(10, default="proposed")

    class Meta:
        app_label = "world"
        db_table = "contracts"


class ShopItem(models.Model):
    item_id = models.AutoField(primary_key=True)
    structure_id = models.IntegerField(null=True, blank=True)
    category = _text(10)
    name = _text()
    allergen_tags_json = _list()
    nutrition_delta = models.IntegerField(default=0)
    addiction_risk = models.FloatField(default=0.0)
    price = models.IntegerField(default=1)
    stock = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "shop_inventory"


class Book(models.Model):
    book_id = models.AutoField(primary_key=True)
    title = _text(200)
    author_id = _text(255)
    topic = _text()
    summary = _text(1000)
    holder_id = _text(255)
    location_structure_id = models.IntegerField(null=True, blank=True)
    created_tick = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "books"


class Wildlife(models.Model):
    wildlife_id = models.AutoField(primary_key=True)
    species = _text(40)
    zone = _text()
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    temperament = _text(20)
    count = models.IntegerField(default=1)
    allergen_tag = _text(40)

    class Meta:
        app_label = "world"
        db_table = "wildlife"


class Structure(models.Model):
    structure_id = models.AutoField(primary_key=True)
    name = _text()
    kind = _text(20)
    zone = _text()
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    builder_ids_json = _list()
    materials_cost = models.IntegerField(default=40)
    progress_pct = models.IntegerField(default=0)
    status = _text(20, default="planned")
    condition_pct = models.IntegerField(default=100)
    # "indoor" or "outdoor", what the room is for, and fittings asked for by residents.
    # Nullable so SQLite adds them in place; null means "work it out from the kind".
    placement = models.CharField(max_length=8, null=True, blank=True)
    room_kind = models.CharField(max_length=20, null=True, blank=True)
    fittings_json = models.TextField(null=True, blank=True)
    created_tick = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "structures"


class TownEvent(models.Model):
    event_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    title = _text(200)
    kind = _text(12)
    zone = _text()
    host_id = _text(255)
    rsvp_ids_json = _list()
    status = _text(10, default="scheduled")

    class Meta:
        app_label = "world"
        db_table = "town_events"


class Institution(models.Model):
    institution_id = models.AutoField(primary_key=True)
    kind = _text(10)
    name = _text()
    mandate = _text(1000)
    holder_ids_json = _list()
    term_ends_tick = models.IntegerField(null=True, blank=True)
    budget = models.IntegerField(default=0)
    rulings_json = _list()

    class Meta:
        app_label = "world"
        db_table = "institutions"


class Newcomer(models.Model):
    applicant_id = models.AutoField(primary_key=True)
    name = _text(50)
    background = _text(2000)
    requested_role = _text()
    appearance_json = _dict()
    status = _text(10, default="pending")

    class Meta:
        app_label = "world"
        db_table = "newcomer_queue"


class ChronicleEntry(models.Model):
    tick_id = models.IntegerField(primary_key=True)
    headline = _text(200)
    summary = models.TextField(default="", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "town_chronicle"


class PhoneMessage(models.Model):
    msg_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    kind = models.CharField(max_length=4, default="text")  # text or call
    from_id = models.CharField(max_length=255, db_index=True)
    to_id = models.CharField(max_length=255, db_index=True)
    body = models.TextField(default="", blank=True)
    duration_sec = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "phone_messages"


class SocialPost(models.Model):
    post_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    author_id = models.CharField(max_length=255, db_index=True)
    body = models.TextField()
    likes_json = _list()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "social_posts"


class VoterRegistration(models.Model):
    citizen_id = models.CharField(max_length=255, primary_key=True)
    tick_id = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "voter_registrations"


class RestitutionEntry(models.Model):
    """Completed repairs and restitution, kept as visibly as recorded harm."""
    entry_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    kind = models.CharField(max_length=12)  # repair or restitution
    citizen_ids_json = _list()
    structure_id = models.IntegerField(null=True, blank=True)
    case_id = models.IntegerField(null=True, blank=True)
    description = _text(300)
    amount = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "restitution_and_repair_log"


class IntimacyEntry(models.Model):
    """Private, non-explicit record between two consenting adults."""
    entry_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    initiator_id = _text(255)
    partner_id = _text(255)
    status = _text(10, default="pending")  # pending, logged, declined
    climax_reached = models.BooleanField(default=False)
    conception_opt_in_ids_json = _list()
    conceived = models.BooleanField(default=False)
    effects_json = _dict()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "intimacy_log"


class CrimeCase(models.Model):
    case_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    kind = _text(12)
    accused_id = _text(255)
    reporter_id = _text(255)
    evidence_notes = models.TextField(default="", blank=True)
    investigator_id = _text(255)
    status = _text(14, default="reported")
    penalty = models.IntegerField(default=0)
    restitution_status = _text(10, default="none")

    class Meta:
        app_label = "world"
        db_table = "crime_cases"


class CitizenMemory(models.Model):
    memory_id = models.AutoField(primary_key=True)
    citizen_id = models.CharField(max_length=255, db_index=True)
    tick_id = models.IntegerField(default=0)
    text = models.TextField()
    importance = models.IntegerField(default=3)
    kind = _text(12, default="memory")  # memory or reflection
    reflected = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "citizen_memories"


class GrowthEntry(models.Model):
    entry_id = models.AutoField(primary_key=True)
    citizen_id = models.CharField(max_length=255, db_index=True)
    tick_id = models.IntegerField(default=0)
    domain = _text(10)  # opinion, habit, grudge, value or voice
    old_state = _text(500)
    new_state = _text(500)
    trigger_event = _text(300)
    reason = _text(300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "growth_log"


class ConversationThread(models.Model):
    thread_id = models.AutoField(primary_key=True)
    participant_ids_json = _list()
    topic = _text(200)
    subtext = _text(500)
    unresolved_tension = _text(500)
    last_turn_tick = models.IntegerField(default=0)

    class Meta:
        app_label = "world"
        db_table = "conversation_threads"


class Amenity(models.Model):
    key = models.CharField(max_length=40, primary_key=True)
    name = _text()
    zone = _text()
    x = models.IntegerField(default=0)
    y = models.IntegerField(default=0)
    description = _text(300)
    names_json = _list()  # names remembered on the memorial bench

    class Meta:
        app_label = "world"
        db_table = "town_amenities"


class PetCare(models.Model):
    care_id = models.AutoField(primary_key=True)
    tick_id = models.IntegerField(default=0)
    pet_id = models.CharField(max_length=255, db_index=True)
    carer_id = _text(255)
    action = _text(10)  # sign_up, feed, brush or play
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "world"
        db_table = "pet_care_log"
