"""
Rules for what a minor's look may say. Adults and elders write whatever they like;
nothing here ever filters them. No database access.
"""
import re

MINOR_GARMENTS = {
    "shirt", "dress", "coat", "overalls", "robe", "tee", "t", "sweater", "hoodie", "jumper",
    "jeans", "trousers", "pants", "shorts", "skirt", "jacket", "cardigan", "pajamas", "uniform",
    "smock", "vest", "sweatshirt", "raincoat", "dungarees", "onesie", "layers",
}
MINOR_WORDS = MINOR_GARMENTS | {
    "goth", "punk", "grunge", "emo", "vintage", "streetwear", "sporty", "cozy", "casual",
    "school", "play", "rain", "winter", "summer", "spring", "autumn", "striped", "dotted",
    "denim", "flannel", "knit", "band", "plain", "soft", "long", "warm", "baggy", "patched",
    "and", "with", "a", "the", "style",
}
ADULT_ONLY = re.compile(
    r"\b(revealing|bold|lingerie|sexy|sheer|fishnets?|corset|cleavage|low[- ]cut|crop(ped)?|"
    r"mini|micro|bikini|thong|harness|nude|naked|topless|seductive|provocative|see[- ]through|"
    r"skimpy|tight|bodycon|latex|stockings?|garter|bra|underwear|backless|plunging|sultry)\b",
    re.IGNORECASE)
# Body and adult-styling fields a minor's record never carries.
ADULT_FIELDS = ("shoulders", "waist", "hips", "tattoos", "piercings", "makeup", "eyeliner")


def check_minor_text(*texts: str):
    for text in texts:
        found = ADULT_ONLY.search(text or "")
        if found:
            raise ValueError(f"'{found.group(0)}' is not age-appropriate for a minor")


def check_minor_outfit(style: str):
    words = re.findall(r"[a-z]+", (style or "").lower())
    unknown = [w for w in words if w not in MINOR_WORDS]
    if unknown or (words and not MINOR_GARMENTS & set(words)):
        raise ValueError("For a minor, outfit_style is an everyday garment such as "
                         "shirt, dress, hoodie, jeans or coat, optionally with a style like goth or vintage")


def check_minor_look(look: dict):
    used = [f for f in ADULT_FIELDS if look.get(f)]
    if used:
        raise ValueError(f"A minor's appearance cannot include {', '.join(used)}")
    check_minor_outfit(look.get("outfit_style", ""))
    texts = []
    for value in look.values():
        if isinstance(value, str):
            texts.append(value)
        elif isinstance(value, list):
            texts.extend(v for v in value if isinstance(v, str))
        elif isinstance(value, dict):
            texts.extend(f"{k} {v}" for k, v in value.items())
    check_minor_text(*texts)
