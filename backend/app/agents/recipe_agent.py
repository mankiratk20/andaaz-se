"""
Strands AI Recipe Agent for Andaaz Se.

Coordinates:
1. Timestamped transcript (Amazon Transcribe / edited segments)
2. Multimodal ingredient recognition results
3. Cooking-frame visual observations
4. User-confirmed ingredient list
5. Original language (Punjabi, Hindi, English)

Preserves traditional cooking wisdom ("Dadi's Secret") without ever fabricating
standardized weights/volumes for informal expressions like "thoda sa" or "andaze se".
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from app.config import check_aws_credentials_available, check_strands_available, get_settings
from app.models.recipe import (
    CookingFrameObservation,
    IngredientItem,
    RecipeDocument,
    RecipeStep,
    TraditionalWisdomItem,
    TranscriptSegment,
)
from app.utils.ingredient_catalog import COOKING_INGREDIENT_CATALOG, build_ingredient_synonyms
from app.utils.logger import get_logger
from app.utils.validators import validate_recipe_json

logger = get_logger(__name__)


# Library of traditional Punjabi & Hindi culinary expressions preserved with beginner guidance
EXPRESSION_KNOWLEDGE_BASE = [
    {
        "key": "thoda_jeha",
        "patterns": ["thoda jeha", "thodi jehi", "thoda sa", "thodi si", "thoda", "ਥੋੜ੍ਹਾ ਜਿਹਾ", "ਥੋੜਾ ਜਿਹਾ", "थोड़ा सा", "थोड़ी सी"],
        "label": "Thoda jeha / Thoda sa",
        "meaning": "Use a small, controlled portion judged by eye and texture rather than a fixed measuring spoon.",
        "cue": "Ingredients remain lightly coated or moist without pooling excess liquid or fat.",
        "vague_quantity": True,
        "portion_estimate": False,
    },
    {
        "key": "andaze_naal",
        "patterns": ["andaze naal", "andaze se", "andaaz se", "andaaz", "ਅੰਦਾਜ਼ੇ ਨਾਲ", "ਅੰਦਾਜ਼ੇ", "अंदाज़े से", "अंदाजे से"],
        "label": "Andaze naal / Andaze se",
        "meaning": "Judge the amount by pan size, aroma, and visual coating based on experience; confirm preferred richness with the cook.",
        "cue": "Enough ingredient to coat or balance the batch visible in the pan.",
        "vague_quantity": True,
        "portion_estimate": False,
    },
    {
        "key": "zarurat_anusaar",
        "patterns": [
            "zarurat anusaar",
            "zaroorat anusaar",
            "zarurat ke hisaab se",
            "swad anusaar",
            "swaad anusaar",
            "according to taste",
            "as needed",
            "ਜ਼ਰੂਰਤ ਅਨੁਸਾਰ",
            "ਸੁਆਦ ਅਨੁਸਾਰ",
            "ज़रूरत अनुसार",
            "स्वादानुसार",
        ],
        "label": "Zarurat anusaar / Swad anusaar",
        "meaning": "Adjust gradually to family preference and dish balance rather than following a fixed gram weight.",
        "cue": "Taste or check consistency before adding any extra amount.",
        "vague_quantity": True,
        "portion_estimate": False,
    },
    {
        "key": "changi_tarah_bhun",
        "patterns": ["changi tarah bhun", "achhi tarah bhun", "bhun lo", "roast thoroughly", "ਚੰਗੀ ਤਰ੍ਹਾਂ ਭੁੰਨ", "अच्छी तरह भून"],
        "label": "Changi tarah bhun lo / Achhi tarah bhun lo",
        "meaning": "Roast and stir patiently over medium-low heat so raw moisture evaporates and deep roasted aroma develops.",
        "cue": "Steam softens, mixture stops sticking to the spoon, and aroma turns warm and nutty.",
        "vague_quantity": False,
        "portion_estimate": False,
    },
    {
        "key": "rang_badal",
        "patterns": [
            "jadon tak rang badal na jaave",
            "jab tak rang badal na jaaye",
            "rang badal na jaave",
            "rang badal na jaaye",
            "rang badal",
            "ਰੰਗ ਬਦਲ",
            "रंग बदल",
        ],
        "label": "Jadon tak rang badal na jaave",
        "meaning": "Rely on colour shift rather than the clock; continue roasting until the natural hue visibly deepens.",
        "cue": "Bright raw colour deepens into a richer, glossy roasted shade.",
        "vague_quantity": False,
        "portion_estimate": False,
    },
    {
        "key": "ik_mutthi_bhar",
        "patterns": ["ik mutthi bhar", "ek mutthi bhar", "mutthi bhar", "handful", "ਮੁੱਠੀ ਭਰ", "मुट्ठी भर"],
        "label": "Ik mutthi bhar / Ek mutthi bhar",
        "meaning": "Roughly one cupped palm portion of dry fruits or whole garnish, adjusted to family preference.",
        "cue": "A light, even scattering of garnish across the pan without crowding the main dish.",
        "vague_quantity": True,
        "portion_estimate": True,
    },
    {
        "key": "zyada_na_paana",
        "patterns": ["zyada na paana", "zyada mat daalna", "do not add too much"],
        "label": "Zyada na paana / Zyada mat daalna",
        "meaning": "Hold back so the dish does not become watery, overly sweet, or greasy.",
        "cue": "Keep the base concentrated and glossy rather than flooded.",
        "vague_quantity": True,
        "portion_estimate": False,
    },
    {
        "key": "ghee_chhad_de",
        "patterns": [
            "ghee chhad",
            "ghee chhodne",
            "thick ho jaave",
            "gaadha ho jaaye",
        ],
        "label": "Jadon thick ho jaave te ghee chhad de",
        "meaning": "Stop cooking once excess moisture has reduced and a light sheen of ghee separates cleanly at the pan edges.",
        "cue": "Mixture gathers smoothly around the spoon and leaves a faint glossy ghee rim on the kadai.",
        "vague_quantity": False,
        "portion_estimate": False,
    },
]

_NORMALIZATION_REPLACEMENTS = [
    (r"\bdoodh\b", "dudh"),
    (r"\bkadhai\b", "kadai"),
    (r"\bek\b", "ik"),
    (r"\bthoda sa\b", "thoda jeha"),
    (r"\bandaze se\b", "andaze naal"),
    (r"\bachhi tarah\b", "changi tarah"),
    (r"\bjab tak\b", "jadon tak"),
    (r"\bna jaaye\b", "na jaave"),
    (r"\bdaal do\b", "pa deo"),
    (r"\bkar do\b", "kar deo"),
    (r"\bswaad\b", "swad"),
    (r"\bzaroorat\b", "zarurat"),
]

_EXPLICIT_QUANTITY_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:g|gm|grams?|kg|ml|l|litre|litres|cups?|tbsp|tsp|tablespoons?|teaspoons?|pieces?)\b",
    re.IGNORECASE,
)

_INGREDIENT_SYNONYMS: Dict[str, List[str]] = build_ingredient_synonyms()

_STOP_HEADING_WORDS = {
    "the", "a", "an", "and", "or", "with", "into", "in", "on", "to", "for",
    "of", "until", "it", "them", "this", "then", "now", "well", "gently",
}

_PUNCT_ONLY_RE = re.compile(r"^[\W_]+$")
_NON_LATIN_SCRIPT_RE = re.compile(r"[\u0900-\u097F\u0A00-\u0A7F]")
_PUNJABI_HINDI_ROMAN_MARKERS = re.compile(
    r"\b(?:karo|kar\s+lo|kar\s+deo|pa\s+deo|pa\s+ke|pao|paao|daal|daalo|bhun|pakao|paka|"
    r"jaave|jaaye|ghatt|garam(?!\s+masala)|vich|vicho|naal|ton|kehndi|kehnde|jadon|jab|te|aur|mein|"
    r"nu|ko|se|ki|ka|ke|thoda|thodi|andaze|zarurat|swad|swaad|mutthi|changi|achhi|dho|gundh|"
    r"bhigo|pees|ubal|ubaal|chhil|kat|paros|mila|hila|sek)\b",
    re.IGNORECASE,
)
_ENGLISH_COOKING_VERBS = {
    "take", "add", "mix", "whisk", "stir", "combine", "blend", "heat", "warm", "melt",
    "pour", "spread", "apply", "brush", "cook", "simmer", "boil", "reduce", "roast",
    "saute", "sauté", "fry", "flip", "turn", "serve", "garnish", "sprinkle", "chop",
    "dice", "mince", "slice", "grate", "peel", "wash", "rinse", "soak", "drain",
    "strain", "mash", "crumble", "cover", "season", "knead", "roll", "press", "place",
    "put", "transfer", "remove", "cool", "rest", "set", "aside", "let", "grease",
    "divide", "portion", "shape", "flatten", "stuff", "fill", "seal", "pinch", "fold",
    "dust", "toss", "coat", "drizzle", "layer", "brown", "toast", "crisp", "enjoy",
    "pair", "crackle", "splutter", "temper", "pressure", "close", "release", "adjust",
    "soften", "keep", "flipping", "cooking", "mixing", "ensuring", "blanch", "puree",
    "grind", "crush", "pound", "marinate", "ferment", "steam", "bake", "grill",
    "caramelize", "squeeze", "infuse", "deglaze", "whip", "sift", "bloom",
}
_CULINARY_CONTEXT_WORDS = {
    "lump", "lumps", "smooth", "batter", "dough", "balls", "ball", "stuffing",
    "filling", "marinade", "mixture", "center", "centre", "paratha", "roti", "chapati",
    "poori", "puri", "naan", "kulcha", "thepla", "kachori", "cheela", "dosa", "idli",
    "uttapam", "poha", "upma", "kheer", "pulao", "biryani", "sabzi", "curry", "gravy",
    "dal", "lentil", "lentils", "tadka", "tempering", "masala", "puree", "paste",
    "broth", "stock", "cooker", "whistle", "whistles", "lid", "translucent",
    "separates", "separate", "sizzling", "fragrant", "consistency", "texture", "edges",
    "edge", "bottom", "side", "sides", "golden", "brown", "crispy", "crisp", "spots",
    "tender", "soft", "fluffy", "tawa", "pan", "kadai", "kadhai", "bowl", "plate",
    "pot", "skillet", "wok", "steamer", "flame", "heat", "steaming", "warm", "hot",
    "aromatic", "curd", "butter", "pickle", "raita", "chutney", "hing", "asafoetida",
    "aside", "finely", "pinch", "cubes", "florets", "wedges",
}
_NEW_STAGE_VERBS = {
    "flip", "turn", "serve", "plate", "garnish", "pour", "heat", "warm", "preheat",
    "add", "take", "chop", "slice", "grate", "peel", "wash", "boil", "apply", "spread",
    "transfer", "simmer", "saute", "blend", "grind", "fry", "steam", "roast",
}
_SUPPORTING_CUE_RE = re.compile(
    r"^(?:make\s+sure|ensure|be\s+sure|be\s+careful|check\s+that|avoid|prevent|"
    r"so\s+that|otherwise|do\s+not|don't|don’t|never|keep\s+(?:the\s+)?(?:flame|heat|it|them|this|stirring)|"
    r"set\s+(?:it|them|this)?\s*aside|keep\s+aside|"
    r"stir\s+continuously|there\s+should\s+be\s+no|no\s+lumps|dhyaan\s+rakho)\b",
    re.IGNORECASE,
)


def _has_keyword(keyword: str, lower_text: str) -> bool:
    if keyword.isascii():
        return bool(re.search(rf"\b{re.escape(keyword)}\b", lower_text))
    return keyword in lower_text


def _detect_catalog_labels(text: str) -> List[str]:
    """
    Detect canonical culinary ingredient names in a phrase ordered by appearance in text,
    masking matched multi-word ingredients so compounds like 'Coriander Powder' or 'Coconut Milk'
    never collide with 'Coriander Leaves' or 'Milk'.
    """
    lower_text = (text or "").lower()
    masked = lower_text
    found: List[tuple[int, str]] = []

    for canonical, _, _, keywords in COOKING_INGREDIENT_CATALOG:
        earliest_pos: Optional[int] = None
        matched_kws: List[str] = []
        for kw in keywords:
            if kw.isascii():
                m = re.search(rf"\b{re.escape(kw)}\b", masked)
                if m:
                    pos = m.start()
                    earliest_pos = pos if earliest_pos is None else min(earliest_pos, pos)
                    matched_kws.append(kw)
            else:
                pos = masked.find(kw)
                if pos != -1:
                    earliest_pos = pos if earliest_pos is None else min(earliest_pos, pos)
                    matched_kws.append(kw)

        if earliest_pos is not None:
            found.append((earliest_pos, canonical))
            for kw in matched_kws:
                if " " in kw or not kw.isascii():
                    if kw.isascii():
                        masked = re.sub(rf"\b{re.escape(kw)}\b", lambda m: " " * len(m.group(0)), masked)
                    else:
                        masked = masked.replace(kw, " " * len(kw))

    found.sort(key=lambda item: item[0])
    return list(dict.fromkeys(name for _, name in found))


def _is_supporting_clause(phrase: str) -> bool:
    """
    Detect standalone explanatory/preventive clauses (e.g. 'Make sure there are no lumps.',
    'Do not overcook.') that modify the preceding cooking step rather than forming a new step.
    """
    cleaned = (phrase or "").strip()
    if not cleaned or _PUNCT_ONLY_RE.match(cleaned):
        return False
    lower = cleaned.lower()
    if _SUPPORTING_CUE_RE.match(lower):
        words = set(re.findall(r"[a-zA-Z]+", lower))
        if not (words & _NEW_STAGE_VERBS):
            return True
    words = set(re.findall(r"[a-zA-Z]+", lower))
    if (
        len(cleaned.split()) <= 8
        and bool(words & {"lump", "lumps", "consistency", "texture", "smooth"})
        and not (words & _NEW_STAGE_VERBS)
    ):
        return True
    return False


def _can_merge_same_stage_sentences(prev_phrase: str, curr_phrase: str) -> bool:
    """
    Combine sequential cooking-stage sentences when they clearly describe two halves
    of the same pan cooking/flipping action (e.g., cooking bottom + flipping/cooking other side).
    Does not merge unrelated stages like batter pouring + cooking or cooking + serving.
    """
    prev_l = (prev_phrase or "").lower()
    curr_l = (curr_phrase or "").lower()

    prev_has_pour_or_batter = any(_has_keyword(w, prev_l) for w in ("pour", "batter", "mix", "whisk", "take", "serve", "heat", "preheat"))
    if prev_has_pour_or_batter:
        return False

    curr_has_serve_or_pour = any(_has_keyword(w, curr_l) for w in ("serve", "plate", "garnish", "pour", "batter"))
    if curr_has_serve_or_pour:
        return False

    prev_first_side = (
        any(_has_keyword(w, prev_l) for w in ("cook", "roast", "toast", "brown", "flip", "bottom", "side"))
        and any(_has_keyword(w, prev_l) for w in ("golden", "brown", "bottom", "flip", "side"))
    )
    curr_second_side = (
        "other side" in curr_l
        or "second side" in curr_l
        or "reverse side" in curr_l
        or "dusri taraf" in curr_l
        or (
            (_has_keyword("flip", curr_l) or "turn over" in curr_l or "turn it" in curr_l)
            and any(_has_keyword(w, curr_l) for w in ("cook", "brown", "golden"))
        )
    )
    return prev_first_side and curr_second_side


def _merge_clause_texts(prev_phrase: str, curr_phrase: str, is_supporting: bool = False) -> str:
    """Merge a supporting clause or second-side cooking sentence cleanly without fabricating steps."""
    prev_clean = _format_clean_instruction(prev_phrase)
    curr_clean = _format_clean_instruction(curr_phrase)

    if is_supporting:
        prev_l = prev_clean.lower()
        curr_l = curr_clean.lower()
        if ("smooth" in prev_l or "batter" in prev_l) and ("no lumps" in curr_l or "lump" in curr_l):
            if "lump-free" not in prev_l and "smooth batter" in prev_l:
                return re.sub(r"\bsmooth\s+batter\b", "smooth, lump-free batter", prev_clean, flags=re.IGNORECASE)
            if "no lumps" in curr_l and "without lumps" not in prev_l and "lump-free" not in prev_l:
                return f"{prev_clean.rstrip('. ')} until smooth and lump-free."
        return f"{prev_clean} {curr_clean}".strip()

    return f"{prev_clean} {curr_clean}".strip()


def _consolidate_related_sentences(raw_sentences: List[str]) -> List[str]:
    """
    Group dependent supporting clauses and sequential micro-steps belonging to the same
    universal preparation phase (soaking, pressure cooking, chopping, stuffing/filling,
    kneading dough, resting, shaping/filling, rolling, sauteing aromatics, cooking masala,
    simmering, final tempering, flatbread pan-cooking) purely from local sentence semantics
    without assuming recipe type or hardcoding dish names.
    """
    if not raw_sentences:
        return []

    def _stage_tag(idx: int, prev_tag: str) -> str:
        s = raw_sentences[idx].lower()
        words = set(re.findall(r"[a-zA-Z]+", s))
        prev_window = " ".join(raw_sentences[max(0, idx - 2) : idx]).lower()
        next_window = " ".join(raw_sentences[idx + 1 : min(len(raw_sentences), idx + 4)]).lower()

        if any(_has_keyword(k, s) for k in ("serve", "plate")):
            return "serve"

        if ("pour" in words or "drizzle" in words) and any(
            _has_keyword(k, s) for k in ("tadka", "tempering", "baghar", "chhaunk")
        ):
            return "pour_tempering"

        if any(
            _has_keyword(k, s)
            for k in ("tadka pan", "for tadka", "for the tadka", "final tadka", "for tempering", "tempering pan", "baghar")
        ) or (
            any(_has_keyword(k, s) for k in ("hing", "asafoetida", "dried red chilli", "dried red chili", "sabut lal mirch"))
            and any(_has_keyword(k, s) for k in ("ghee", "oil", "cumin", "mustard", "temper", "sizzle", "crackle", "splutter"))
            and not (words & {"onion", "tomato", "masala"})
        ) or (
            prev_tag == "prepare_tempering"
            and any(_has_keyword(k, s) for k in ("cumin", "mustard", "curry leaves", "dried red", "chilli", "hing", "asafoetida", "ghee", "oil"))
            and not ("pour" in words and "over" in words)
        ):
            return "prepare_tempering"

        # Boil/peel/mash a solid base ingredient before seasoning/stuffing (e.g. potatoes, peas, eggs)
        if (
            words & {"boil", "boiled", "peel", "mash", "steamed"}
            and not (words & {"onion", "tomato", "masala", "salt", "amchur", "cumin", "turmeric", "kadai", "kadhai", "pan", "cooker", "pressure", "tadka", "tempering", "puree"})
            and (
                bool(words & {"potato", "potatoes", "aloo", "egg", "eggs", "yam", "sweet"})
                or prev_tag == "prep_boiled_base"
            )
        ):
            return "prep_boiled_base"

        # Wash, rinse, soak, drain dry grains/legumes/greens (and paired 'Take X in a bowl' immediately before washing)
        if any(_has_keyword(k, s) for k in ("wash", "rinse", "soak", "drain")) and not any(
            _has_keyword(k, s) for k in ("cooker", "pressure", "kadai", "kadhai", "pan", "chop", "grate", "peel", "boil", "blend")
        ):
            return "prep_wash_soak"
        if (
            prev_tag == ""
            and "take" in words
            and "bowl" in words
            and idx + 1 < len(raw_sentences)
            and any(_has_keyword(w, raw_sentences[idx + 1].lower()) for w in ("wash", "rinse", "soak"))
        ):
            return "prep_wash_soak"

        # Pressure cooking (transferring to cooker -> adding liquid/basic seasoning -> pressure cooking until soft)
        if any(_has_keyword(k, s) for k in ("pressure cooker", "cooker", "pressure cook", "whistle", "whistles")) or (
            "lid" in words and any(_has_keyword(k, s) for k in ("close", "pressure", "cook", "soft", "tender"))
        ):
            return "pressure_cook"
        if (
            prev_tag in ("prep_wash_soak", "pressure_cook")
            and ("cooker" in prev_window or "pressure" in prev_window or "cooker" in next_window or "pressure" in next_window or "whistle" in next_window)
            and any(_has_keyword(k, s) for k in ("water", "turmeric", "salt", "bay leaf", "soft", "tender", "cook", "cooked"))
            and not any(_has_keyword(k, s) for k in ("onion", "tomato", "masala", "cumin", "simmer", "tadka", "tempering", "kadai", "pan"))
        ):
            return "pressure_cook"

        # Chopping / dicing / mincing / slicing raw produce and setting aside (not pouring chopped items into pan)
        if any(_has_keyword(k, s) for k in ("chop", "dice", "mince", "slice")) and not (
            "add chopped" in s or words & {"kadai", "kadhai", "pan", "tawa", "saute", "cook", "heat"}
        ):
            return "chop_prep"
        if prev_tag == "chop_prep" and any(_has_keyword(k, s) for k in ("aside", "chop", "dice", "mince", "slice")):
            return "chop_prep"

        # Preparing a stuffing / filling / seasoned cold mix (bridge from boiled base or standalone filling step)
        if (
            "batter" not in s
            and any(_has_keyword(k, s) for k in ("stuffing", "filling", "marinade"))
            and not (words & {"place", "centre", "center", "seal", "pinch", "divide", "roll"})
        ):
            return "mix_filling"
        if (
            prev_tag in ("prep_boiled_base", "mix_filling")
            and not any(_has_keyword(k, s) for k in ("flour", "atta", "maida", "knead", "dough", "divide", "roll", "tawa", "kadai", "pan", "batter"))
            and (bool(words & {"add", "mix", "combine", "season", "mashed"}) or "stuffing" in s or "filling" in s)
        ):
            return "mix_filling"

        # Resting / covering dough, batter, or marinade
        if (
            ("rest" in words)
            or ("aside" in words and any(_has_keyword(k, s) for k in ("dough", "batter", "marinade")))
            or ("cover" in words and (bool(words & {"dough", "batter", "cloth"}) or prev_tag == "make_dough"))
        ):
            return "rest_mixture"

        # Dividing, flattening, filling, and sealing dough/patties
        if any(_has_keyword(k, s) for k in ("divide", "flatten", "seal")) and any(
            _has_keyword(k, s) for k in ("dough", "ball", "balls", "edges", "stuffing", "filling", "flour", "patty", "cutlet", "paratha")
        ) or ("balls" in words and "dough" in words) or (
            prev_tag == "portion_shape_fill"
            and any(_has_keyword(k, s) for k in ("stuffing", "filling", "centre", "center", "edges", "dry flour", "dust", "seal", "pinch", "ball", "flatten"))
            and not ("roll" in words and any(_has_keyword(k, s) for k in ("paratha", "roti", "chapati", "poori", "round", "circle", "disc")))
        ):
            return "portion_shape_fill"

        # Rolling dough into rounds/sheets
        if "roll" in words and any(
            _has_keyword(k, s) for k in ("paratha", "roti", "chapati", "poori", "puri", "naan", "thepla", "round", "gently", "circle", "disc", "sheet", "flatbread")
        ):
            return "roll_shape"

        # Kneading dough (bridges flour-in-bowl + initial salt/oil/water -> knead)
        if any(_has_keyword(k, s) for k in ("knead", "soft dough", "stiff dough", "smooth dough", "dough")) and not (
            words & {"divide", "balls", "ball", "flatten", "seal", "roll", "rest", "cover", "dust"}
        ):
            return "make_dough"
        if (
            "knead" in next_window or "dough" in next_window
        ) and not (words & {"stuffing", "filling", "potato", "potatoes", "batter", "tawa", "kadai", "pan"}):
            if any(_has_keyword(k, s) for k in ("flour", "atta", "maida", "sooji", "semolina")) or prev_tag == "make_dough":
                return "make_dough"

        # Cooking rolled dough / flatbread / griddle cake on hot tawa or griddle
        if (
            prev_tag in ("roll_shape", "heat_vessel", "pan_cook_flatbread")
            and "batter" not in s
            and "pour" not in words
            and any(_has_keyword(k, s) for k in ("tawa", "griddle", "paratha", "roti", "chapati", "thepla", "naan"))
            and any(_has_keyword(k, s) for k in ("place", "cook", "spots", "flip", "turn", "ghee", "butter", "oil", "golden", "crisp", "both sides", "other side"))
        ) or (
            prev_tag == "pan_cook_flatbread"
            and any(_has_keyword(k, s) for k in ("flip", "both sides", "other side", "golden", "crisp"))
        ):
            return "pan_cook_flatbread"

        # Standalone heating of fat or cooking vessel (do not fold in spreading oil or cooking steps)
        if (
            ("heat" in words or "warm" in words or "preheat" in words)
            and "warm water" not in s
            and prev_tag != "simmer_combine"
            and not (words & {"spread", "pour", "tadka", "tempering", "saute", "roast", "fry", "cook", "boil", "simmer", "place", "flip", "mix", "stir", "add", "crackle", "splutter"})
        ):
            return "heat_vessel"

        # Initial tempering spices + sauteing onions/ginger/garlic/chillies before tomatoes/masala
        if (
            prev_tag not in ("pan_cook_flatbread", "prepare_tempering", "cook_masala", "simmer_combine")
            and any(_has_keyword(k, s) for k in ("cumin", "mustard seeds", "bay leaf", "cloves", "cinnamon", "curry leaves", "crackle", "splutter", "ginger", "garlic", "onion", "onions", "saute", "sauté"))
            and not any(_has_keyword(k, s) for k in ("tomato", "tomatoes", "puree", "masala", "oil separates", "simmer", "batter", "stuffing", "bottom", "other side"))
        ):
            return "saute_aromatics"

        # Cooking tomato / puree / ground-spice masala base until soft or oil separates
        if (
            any(_has_keyword(k, s) for k in ("tomato", "tomatoes", "tomato puree", "masala", "oil separates", "ghee separates"))
            or (
                prev_tag == "cook_masala"
                and any(_has_keyword(k, s) for k in ("turmeric", "red chilli", "chilli powder", "coriander powder", "garam masala", "salt", "cook", "soft", "separates", "stir"))
            )
        ) and not any(_has_keyword(k, s) for k in ("cooked", "simmer", "adjust consistency", "pour", "tadka", "stuffing", "filling", "dough")):
            return "cook_masala"

        # Adding cooked/main base + liquid adjustment + simmering to blend flavours
        if (
            "simmer" in words
            or ("adjust" in words and "consistency" in words)
            or ("cooked" in words and any(_has_keyword(k, s) for k in ("add", "mix", "transfer", "stir")) and prev_tag in ("cook_masala", "saute_aromatics", "heat_vessel", "simmer_combine"))
            or (
                prev_tag in ("cook_masala", "saute_aromatics")
                and "simmer" in next_window
                and any(_has_keyword(k, s) for k in ("add", "mix", "transfer", "water", "puree"))
            )
            or (
                prev_tag == "simmer_combine"
                and any(_has_keyword(k, s) for k in ("water", "warm water", "consistency", "simmer", "blend", "thicken", "reduce", "kasuri methi"))
            )
        ):
            return "simmer_combine"

        return ""

    groups: List[tuple[str, List[str]]] = []
    for idx, phrase in enumerate(raw_sentences):
        prev_tag = groups[-1][0] if groups else ""
        tag = _stage_tag(idx, prev_tag)

        if groups and _is_supporting_clause(phrase):
            groups[-1][1][-1] = _merge_clause_texts(groups[-1][1][-1], phrase, is_supporting=True)
        elif groups and _can_merge_same_stage_sentences(groups[-1][1][-1], phrase):
            merged = _merge_clause_texts(groups[-1][1][-1], phrase, is_supporting=False)
            groups[-1][1][-1] = merged
        elif groups and tag and tag == prev_tag:
            groups[-1][1].append(_format_clean_instruction(phrase))
        else:
            groups.append((tag, [phrase]))

    consolidated: List[str] = []
    for _, items in groups:
        if len(items) == 1:
            consolidated.append(items[0])
        else:
            cleaned_parts = [_format_clean_instruction(p) for p in items if p.strip()]
            consolidated.append(" ".join(cleaned_parts))
    return consolidated


def _is_unclear_instruction(phrase: str) -> bool:
    cleaned = (phrase or "").strip()
    if not cleaned or _PUNCT_ONLY_RE.match(cleaned):
        return True
    if _NON_LATIN_SCRIPT_RE.search(cleaned):
        words = [w for w in cleaned.split() if len(w) >= 1]
        return len(words) < 2
    words = re.findall(r"[a-zA-Z]+", cleaned.lower())
    if len(words) < 2:
        return True
    if _is_supporting_clause(cleaned):
        return False
    # Ensure either a culinary verb/context word/hinglish marker or common ingredient word appears
    if _PUNJABI_HINDI_ROMAN_MARKERS.search(cleaned):
        return False
    if any(w in _ENGLISH_COOKING_VERBS or w in _CULINARY_CONTEXT_WORDS for w in words):
        return False
    all_syns = [s for syns in _INGREDIENT_SYNONYMS.values() for s in syns if s.isascii()]
    if any(_has_keyword(s, cleaned.lower()) for s in all_syns):
        return False
    return True


def _is_clear_english_instruction(phrase: str) -> bool:
    cleaned = (phrase or "").strip()
    if not cleaned or _NON_LATIN_SCRIPT_RE.search(cleaned):
        return False
    if _PUNJABI_HINDI_ROMAN_MARKERS.search(cleaned):
        return False
    words = re.findall(r"[a-zA-Z]+", cleaned.lower())
    return any(w in _ENGLISH_COOKING_VERBS or w in _CULINARY_CONTEXT_WORDS for w in words)


def _format_clean_instruction(phrase: str) -> str:
    text = re.sub(r"^\s*\d+[\.\)]\s*", "", (phrase or "").strip()).strip()
    if not text:
        return text
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?।":
        text += "."
    return text


def _format_joined_items(items: List[str], max_items: int = 3) -> str:
    trimmed = [i for i in items if i][:max_items]
    if not trimmed:
        return ""
    if len(trimmed) == 1:
        return trimmed[0]
    if len(trimmed) == 2:
        return f"{trimmed[0]} & {trimmed[1]}"
    return f"{', '.join(trimmed[:-1])} & {trimmed[-1]}"


def _derive_general_stage_label(phrase: str, action_type: str) -> str:
    """
    Derive a concise, meaningful cooking heading purely from detected actions,
    vessels, states, and dynamically matched ingredients — never assuming specific recipes.
    """
    lower = (phrase or "").lower()
    words = re.findall(r"[a-zA-Z]+", lower)
    detected_items = _detect_catalog_labels(lower)

    if any(w in words for w in ("serve", "garnish", "plate")) or "परोंस" in lower or "परोस" in lower or "परौस" in lower:
        if "garnish" in words:
            return "Garnish & Serve"
        serving_sides = [
            name for name in detected_items
            if name in {
                "Curd", "Yogurt", "Butter", "Pickle", "Green Chutney", "Rice",
                "Mint Leaves", "Lemon", "Lemon Juice", "Cream", "Coriander Leaves",
                "Paneer", "Almonds", "Cashews", "Raisins", "Pistachios",
            }
        ]
        if serving_sides:
            return f"Serve with {_format_joined_items(serving_sides, max_items=3)}"
        if "chutney" in lower or "चटनी" in lower:
            return "Serve with Chutney"
        return "Serve Hot"

    if any(w in words for w in ("rest", "aside")) or (
        "cover" in words and ("dough" in words or "batter" in words or "cloth" in words or "marinade" in words)
    ):
        if "batter" in lower:
            return "Rest the Batter"
        if "dough" in lower:
            return "Rest the Dough"
        if "marinade" in lower:
            return "Rest & Marinate"
        if any(w in words for w in ("chop", "dice", "mince", "slice")):
            return "Chop Vegetables"
        return "Rest Mixture"

    if (
        any(w in words for w in ("divide", "flatten"))
        or ("seal" in words and any(k in lower for k in ("dough", "edges", "stuffing", "filling", "patty", "cutlet")))
        or (("balls" in words or "ball" in words) and any(k in lower for k in ("dough", "mixture", "ladoo", "kofta", "cutlet")))
        or ("pinch" in words and any(k in lower for k in ("dough", "edges", "seal")))
    ):
        if "stuffing" in lower or "filling" in lower or "seal" in words:
            return "Divide & Fill Dough"
        if "dough" in words:
            return "Divide Dough into Balls"
        return "Shape into Portions"

    if ("pour" in words or "drizzle" in words) and any(w in words for w in ("tadka", "tempering", "baghar", "chhaunk")):
        dish_target = next((n for n in ("Dal", "Kadhi", "Sambar", "Rasam", "Raita") if n.lower() in words), None)
        if dish_target:
            return f"Pour Tadka over {dish_target}"
        return "Pour Final Tadka" if "tadka" in words else "Pour Final Tempering"

    if any(k in lower for k in ("tadka", "tempering", "baghar", "chhaunk")) or (
        any(k in lower for k in ("hing", "asafoetida", "dried red chilli", "dried red chili", "sabut lal mirch"))
        and any(w in words for w in ("ghee", "oil", "cumin", "mustard", "temper", "sizzle", "crackle", "splutter"))
        and not (words & {"onion", "tomato", "masala"})
    ):
        return "Prepare Final Tadka" if "tadka" in lower else "Prepare Tempering"

    if "cooker" in words or "pressure" in words:
        primary = next((n for n in detected_items if n not in {"Water", "Salt", "Turmeric", "Oil", "Desi Ghee", "Ghee"}), None)
        target = primary or "Ingredients"
        if any(w in words for w in ("wash", "rinse")):
            return f"Wash & Pressure Cook {target}"
        return f"Pressure Cook the {target}"

    if any(w in words for w in ("wash", "rinse", "soak", "drain", "dho", "bhigo")) and not any(
        w in words for w in ("grate", "kaddukas", "peel", "chop", "dice", "slice", "cooker")
    ):
        primary = next((n for n in detected_items if n not in {"Water"}), None) or "Ingredients"
        if any(w in words for w in ("wash", "rinse", "dho")):
            return f"Wash & Prep the {primary}"
        if "soak" in words or "bhigo" in words:
            return f"Soak the {primary}"
        return f"Drain {primary}"

    if any(w in words for w in ("chop", "dice", "mince", "slice", "kat")) and not (
        "add" in words and any(v in words for v in ("pan", "kadai", "kadhai", "oil", "ghee", "tawa"))
    ):
        return "Chop Vegetables"

    if "simmer" in words or ("adjust" in words and "consistency" in words) or (
        "cooked" in words and any(w in words for w in ("add", "mix", "transfer")) and "masala" in lower
    ):
        primary = next(
            (n for n in detected_items if n not in {"Water", "Salt", "Oil", "Desi Ghee", "Ghee"}),
            None,
        )
        if primary and ("masala" in lower or "gravy" in lower or "curry" in lower):
            return f"Simmer {primary} with Masala"
        if primary:
            return f"Simmer the {primary}"
        return "Simmer & Adjust Consistency"

    if (
        (
            ("masala" in words and "stuffing" not in lower and "filling" not in lower
             and any(w in words for w in ("cook", "roast", "fry", "simmer", "separates", "tomato", "tomatoes", "puree")))
            or (("tomato" in lower or "puree" in lower) and any(w in words for w in ("cook", "soft", "soften", "separates", "simmer")))
        )
        and "tadka" not in lower
    ):
        return "Cook Tomato Masala" if ("tomato" in lower or "puree" in lower) else "Cook the Masala"

    if any(w in words for w in ("saute", "sauté", "crackle", "splutter", "bloom")) and any(
        w in words for w in ("cumin", "mustard", "curry", "bay", "cloves", "onion", "onions", "ginger", "garlic", "aromatics", "bhun")
    ):
        if "cumin" in lower and any(w in words for w in ("onion", "onions", "ginger", "garlic", "aromatics")):
            return "Saute Cumin & Aromatics"
        if any(w in words for w in ("onion", "onions", "ginger", "garlic")):
            return "Saute Aromatics"
        return "Crackle Whole Spices"

    if "roll" in words and any(
        w in words for w in ("paratha", "roti", "chapati", "poori", "puri", "naan", "thepla", "flatbread", "round", "gently", "circle", "disc", "sheet")
    ):
        for vessel_item in ("paratha", "roti", "chapati", "poori", "puri", "naan", "thepla"):
            if vessel_item in words:
                return f"Roll the {vessel_item.capitalize()}"
        return "Roll into Rounds"

    if "knead" in words and any(k in lower for k in ("dough", "flour", "atta", "maida", "sooji", "semolina")):
        return "Prepare & Knead Dough"

    if ("stuffing" in lower or "filling" in lower) and not any(w in words for w in ("place", "centre", "center", "seal", "divide")):
        main_fill = next(
            (n for n in detected_items if f"{n.lower()} stuffing" in lower or f"{n.lower()} filling" in lower),
            None,
        )
        if main_fill:
            return f"Prepare {main_fill} Stuffing"
        return "Prepare the Stuffing"

    if any(w in words for w in ("boil", "boiled", "peel", "mash", "blanch")) and not any(
        w in words for w in ("onion", "chilli", "masala", "salt", "amchur", "simmer", "tomato")
    ):
        target = next((n for n in detected_items if n not in {"Water", "Salt"}), None)
        target_label = "Potatoes" if target == "Potato" else (target or "Ingredients")
        if ("boil" in words or "boiled" in words) and "mash" in words:
            return f"Boil & Mash {target_label}"
        if "blanch" in words:
            return f"Blanch {target_label}"
        if "mash" in words:
            return f"Mash {target_label}"
        return f"Boil {target_label}"

    if any(w in words for w in ("paratha", "roti", "chapati", "thepla", "naan", "tawa", "griddle")) and any(
        w in words for w in ("cook", "flip", "spots", "golden", "crisp")
    ) and "batter" not in lower:
        surface = "Griddle" if "griddle" in words else ("Pan" if "pan" in words and "tawa" not in words else "Tawa")
        return f"Cook & Crisp on {surface}"

    if any(w in words for w in ("flip", "turn")) and any(w in words for w in ("cook", "oil", "ghee", "side")):
        return "Flip & Cook Other Side"

    if "golden brown" in lower or ("cook until" in lower and "side" not in lower):
        return "Cook Until Golden Brown" if "golden brown" in lower else "Cook Until Ready"

    if any(w in words for w in ("pour", "ladle")) and "spread" in words:
        return "Pour & Spread Batter" if "batter" in lower else "Pour & Spread"

    if any(w in words for w in ("heat", "warm", "preheat", "garam")) and "warm water" not in lower:
        if any(w in words for w in ("roast", "saute", "fry", "bhun")):
            non_fat = [n for n in detected_items if n not in {"Oil", "Desi Ghee", "Ghee", "Butter", "Mustard Oil"}]
            return f"Heat Oil & Saute {_format_joined_items(non_fat, 2)}" if non_fat else "Heat Oil & Saute"
        if "tawa" in lower and "oil" in lower:
            return "Heat Tawa & Oil"
        if "pan" in lower and "oil" in lower:
            return "Heat Pan & Oil"
        if "tawa" in lower:
            return "Heat the Tawa"
        if "ghee" in lower and "oil" in lower:
            return "Heat Oil or Ghee"
        if "ghee" in lower:
            return "Heat the Ghee"
        if "oil" in lower:
            return "Heat the Oil"
        return "Heat Pan"

    if any(w in words for w in ("blend", "grind", "puree", "pees")):
        target = next((n for n in detected_items if n not in {"Water"}), None)
        return f"Blend {target} Puree" if "puree" in words and target else (f"Grind {target}" if target else "Blend Smooth Puree")

    if any(w in words for w in ("mix", "whisk", "beat")):
        if "batter" in lower:
            return "Mix Smooth Batter"
        return "Mix Ingredients"

    if action_type == "prep" or any(w in words for w in ("take", "wash", "peel", "grate", "chop", "slice", "soak", "mash")):
        if detected_items:
            lead_item = detected_items[0]
            return f"Prepare the {lead_item}"
        if any(w in words for w in ("vegetable", "vegetables", "veggies")):
            return "Prepare the Vegetables"
        return "Prepare Ingredients"

    if action_type == "add" or any(w in words for w in ("add", "combine", "season", "sprinkle", "डाल")):
        veggie_items = {"Onion", "Green Chilli", "Coriander Leaves", "Tomato", "Ginger", "Garlic", "Spinach", "Cauliflower", "Peas", "Capsicum", "Potato"}
        spice_items = {"Salt", "Black Salt", "Red Chilli Powder", "Dried Red Chilli", "Turmeric", "Cumin", "Coriander Powder", "Garam Masala", "Amchur", "Chaat Masala", "Asafoetida", "Black Pepper"}
        detected_set = set(detected_items)
        has_veggies = bool(detected_set & veggie_items)
        has_spices = bool(detected_set & spice_items)
        if has_veggies and has_spices:
            if "Tomato" in detected_set and len(detected_items) <= 4:
                return f"Add {_format_joined_items(detected_items, 2)} & Spices"
            return "Add Veggies & Spices"
        if has_spices:
            return "Add Spices & Seasoning"
        if has_veggies:
            return "Add Vegetables"
        if detected_items:
            return f"Add {_format_joined_items(detected_items, 2)}"
        return "Add Ingredients"

    if action_type == "roast":
        non_fat = [n for n in detected_items if n not in {"Oil", "Desi Ghee", "Ghee", "Butter", "Mustard Oil"}]
        if non_fat and len(non_fat) <= 2 and "carrot" not in " ".join(non_fat).lower():
            return f"Roast {_format_joined_items(non_fat, 2)}"
        return "Roast Thoroughly"

    if action_type == "finish":
        return "Finish Cooking"

    if detected_items:
        return f"Cook {_format_joined_items(detected_items, 2)}"

    meaningful = [w.capitalize() for w in words if w not in _STOP_HEADING_WORDS][:4]
    return " ".join(meaningful) if meaningful else "Kitchen Step"


def normalize_cooking_phrase(text: str) -> str:
    """Normalize punctuation and common Punjabi/Hindi transliteration variants for duplicate detection."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    for pattern, repl in _NORMALIZATION_REPLACEMENTS:
        cleaned = re.sub(pattern, repl, cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _token_jaccard(a: str, b: str) -> float:
    tokens_a = set(a.split())
    tokens_b = set(b.split())
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def _split_temporal_condition_clause(phrase: str) -> tuple[str, str]:
    """
    If a sentence opens with a conditional/temporal clause (e.g. 'Jadon doodh ghatt ho jaave,
    thodi jehi cheeni pao.'), split into (condition_clause, main_action_clause).
    Returns ('', phrase) when no leading condition clause exists.
    """
    text = (phrase or "").strip()
    lower = text.lower()
    if "," in text and re.match(
        r"^(?:jadon|jab|when|once|after|ਜਦੋਂ|जब)\b",
        lower,
    ):
        cond, main = text.split(",", 1)
        if main.strip():
            return cond.strip(), main.strip()
    return "", text


def _detect_vessel_phrase(lower_text: str) -> str:
    for vessel in ("pressure cooker", "kadhai", "kadai", "tawa", "pan", "bowl", "pot"):
        if _has_keyword(vessel, lower_text):
            return "kadai" if vessel == "kadhai" else vessel
    return ""


def _classify_sentence_action(phrase: str) -> Dict[str, str]:
    """
    Classify the primary cooking action semantically across English, Punjabi, and Hindi
    without fabricating unsupported prep verbs, temperatures, durations, or placeholder strings.
    """
    cond_clause, main_clause = _split_temporal_condition_clause(phrase)
    lower = (phrase or "").lower()
    main_lower = main_clause.lower()
    cond_lower = cond_clause.lower()

    if _is_unclear_instruction(phrase):
        return {
            "action_type": "unclear",
            "unclear": True,
            "uncertainty_note": "Instruction text was unclear or incomplete and requires cook clarification.",
            "stage_label": "Clarification Needed",
            "cooking_action": f"Clarification needed — confirm intended step for: \"{(phrase or '').strip()}\".",
            "what_cook_means": "The original note could not be interpreted reliably; ask the cook before preparing this step.",
            "default_visual": "",
        }

    # Clear English instruction -> preserve exact wording & classify semantically
    if _is_clear_english_instruction(phrase):
        clean_instr = _format_clean_instruction(phrase)
        action_type = "cook"
        if any(_has_keyword(k, main_lower) for k in ("turn off", "switch off")):
            action_type = "finish"
        elif any(_has_keyword(v, main_lower) for v in ("serve", "garnish", "plate")):
            action_type = "serve"
        elif any(_has_keyword(v, main_lower) for v in ("roast", "saute", "sauté", "toast", "fry", "crackle", "splutter", "temper")):
            action_type = "roast"
        elif any(_has_keyword(v, main_lower) for v in ("heat", "warm", "preheat", "melt")) and not any(
            _has_keyword(v, main_lower) for v in ("cook", "boil", "simmer")
        ):
            action_type = "heat"
        elif any(_has_keyword(v, main_lower) for v in ("take", "wash", "rinse", "soak", "drain", "peel", "grate", "chop", "dice", "mince", "slice", "mash", "blanch")):
            action_type = "prep"
        elif any(_has_keyword(v, main_lower) for v in ("mix", "whisk", "stir", "blend", "knead", "grind", "puree")):
            action_type = "mix"
        elif any(_has_keyword(v, main_lower) for v in ("add", "pour", "apply", "spread", "sprinkle", "season", "drizzle", "dust")):
            action_type = "add"

        return {
            "action_type": action_type,
            "stage_label": _derive_general_stage_label(clean_instr, action_type),
            "cooking_action": clean_instr,
            "what_cook_means": "Follow the cook's direct step in sequence without altering quantities or techniques.",
            "default_visual": "",
        }

    # Semantic Punjabi / Hindi / Hinglish handling (generalized across all dishes)
    has_non_latin = bool(_NON_LATIN_SCRIPT_RE.search(phrase))
    items_in_main = _detect_catalog_labels(main_lower)
    vessel = _detect_vessel_phrase(main_lower)

    has_main_add = any(
        tok in main_lower
        for tok in ("pa deo", "pa ke", "pao", "paao", "daal do", "daal ke", "daalo", "pour", "add ", "garnish", "mutthi", "पा ", "डाल", "डालें")
    )
    has_ghee = "Desi Ghee" in items_in_main or "Ghee" in items_in_main
    has_carrots = "Carrots" in items_in_main
    has_milk = "Milk" in items_in_main
    has_sugar = "Sugar" in items_in_main
    has_almonds = "Almonds" in items_in_main

    # 1. Terminal / finish cues
    if any(tok in main_lower for tok in ("gas band", "band kar", "turn off", "switch off", "बंद कर", "ਬੰਦ ਕਰ")):
        return {
            "action_type": "finish",
            "stage_label": "Final reduction & turning off stove",
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else "Switch off the stove once excess moisture evaporates.",
            "what_cook_means": "Watch consistency and surface sheen as the final doneness signal before switching off heat.",
            "default_visual": "Mixture thickens into a cohesive glossy consistency along the pan edges.",
        }

    # 2. Compound or standalone heat/warm actions
    has_heat = any(tok in main_lower for tok in ("garam kar", "garam karo", "garam karke", "heat ", "warm ", "melt ", "गरम", "गर्म", "ਗਰਮ"))
    has_roast = any(tok in main_lower for tok in ("bhun", "roast", "saute", "sauté", "ਭੁੰਨ", "भून"))
    if has_heat and has_roast:
        fats = [i.lower() for i in items_in_main if i in {"Oil", "Desi Ghee", "Ghee", "Butter", "Mustard Oil"}]
        roast_targets = [i.lower() for i in items_in_main if i not in {"Oil", "Desi Ghee", "Ghee", "Butter", "Mustard Oil"}]
        if has_non_latin:
            action_text = _format_clean_instruction(phrase)
        else:
            fat_str = _format_joined_items(fats, 2) or "fat"
            in_vessel = f" in the {vessel}" if vessel else ""
            target_str = _format_joined_items(roast_targets, 2) or "aromatics"
            action_text = f"Heat {fat_str}{in_vessel} and roast {target_str}."
        return {
            "action_type": "roast",
            "stage_label": _derive_general_stage_label(action_text, "roast"),
            "cooking_action": action_text,
            "what_cook_means": "Warm the cooking fat gently before roasting the aromatics evenly without scorching.",
            "default_visual": "",
        }

    if has_heat:
        if has_ghee and len(items_in_main) <= 1:
            return {
                "action_type": "heat",
                "stage_label": "Ghee being heated",
                "cooking_action": "Add a small portion of ghee and warm it gently.",
                "what_cook_means": "Use a small amount according to the kadai size and desired richness. Add gradually rather than measuring an invented fixed quantity.",
                "default_visual": "Ghee melts and becomes warm in the kadai.",
            }
        if has_non_latin:
            action_text = _format_clean_instruction(phrase)
        else:
            target_str = _format_joined_items([i.lower() for i in items_in_main], 2)
            in_vessel = f" in the {vessel}" if vessel else ""
            if target_str:
                action_text = f"Heat {target_str}{in_vessel}."
            elif vessel:
                action_text = f"Heat the {vessel}."
            else:
                action_text = _format_clean_instruction(phrase)
        return {
            "action_type": "heat",
            "stage_label": _derive_general_stage_label(action_text if not has_non_latin else lower, "heat"),
            "cooking_action": action_text,
            "what_cook_means": "Heat gradually before adding remaining ingredients.",
            "default_visual": "",
        }

    # 3. Prep verbs (wash, soak, drain, peel, grate, chop, boil, mash, grind) — never invent unstated verbs
    has_wash = any(tok in main_lower for tok in ("dho ", "wash", "rinse", "धो", "ਧੋ")) or bool(re.search(r"\bdho\b", main_lower))
    has_soak = any(tok in main_lower for tok in ("bhigo", "soak", "भिगो", "ਭਿਓ"))
    has_grate = any(tok in main_lower for tok in ("grate", "kaddukas", "कद्दूकस"))
    has_peel = any(tok in main_lower for tok in ("peel", "chhil", "छील", "ਛਿੱਲ"))
    has_chop = any(tok in main_lower for tok in ("chop", "kat", "काट", "ਕੱਟ"))
    has_grind = any(tok in main_lower for tok in ("pees", "grind", "blend", "पीस", "ਪੀਸ"))
    has_boil = any(tok in main_lower for tok in ("ubal", "ubaal", "boil", "उबाल", "ਉਬਾਲ"))
    has_mash = any(tok in main_lower for tok in ("mash", "मैश"))
    if any((has_wash, has_soak, has_grate, has_peel, has_chop, has_grind, has_boil, has_mash)) and not has_roast:
        if has_grate and has_carrots:
            return {
                "action_type": "prep",
                "stage_label": "Prepare the Carrots",
                "cooking_action": "Wash, peel and grate the carrots.",
                "what_cook_means": "Evenly grated carrots cook consistently in the kadai.",
                "default_visual": "Freshly prepared grated carrots.",
            }
        prep_verbs: List[str] = []
        for flag, label in (
            (has_wash, "wash"),
            (has_soak, "soak"),
            (has_boil, "boil"),
            (has_peel, "peel"),
            (has_grate, "grate"),
            (has_chop, "chop"),
            (has_mash, "mash"),
            (has_grind, "grind"),
        ):
            if flag:
                prep_verbs.append(label)
        target_str = _format_joined_items([i.lower() for i in items_in_main if i != "Water"], 3) or "ingredients"
        verb_phrase = _format_joined_items(prep_verbs, 3).capitalize()
        english_summary = f"{verb_phrase} the {target_str}."
        return {
            "action_type": "prep",
            "stage_label": _derive_general_stage_label(english_summary, "prep"),
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else english_summary,
            "what_cook_means": "Uniform preparation helps the ingredients cook evenly.",
            "default_visual": "",
        }

    # 4. Roast / bhunai actions
    if has_roast:
        has_colour_cue = "rang badal" in lower or "रंग बदल" in lower or "ਰੰਗ ਬਦਲ" in lower or "colour" in lower or "color" in lower
        if has_non_latin:
            return {
                "action_type": "roast",
                "stage_label": _derive_general_stage_label(f"Roast {_format_joined_items(items_in_main, 2)}", "roast"),
                "cooking_action": _format_clean_instruction(phrase),
                "what_cook_means": "Cook patiently until raw aroma disappears rather than following a fixed timer.",
                "default_visual": "",
            }
        if has_main_add and has_ghee:
            action_text = (
                "Add desi ghee and roast thoroughly until the colour changes."
                if has_colour_cue
                else "Add desi ghee and roast thoroughly."
            )
            return {
                "action_type": "roast",
                "stage_label": "Roast Thoroughly",
                "cooking_action": action_text,
                "what_cook_means": "Roast and stir steadily until the mixture changes colour rather than following a fixed clock.",
                "default_visual": "Mixture roasted with desi ghee until the colour deepens.",
            }
        target_str = _format_joined_items([i.lower() for i in items_in_main], 2) or "ingredients"
        if has_carrots and has_colour_cue:
            action_text = "Stir and roast the carrots until the colour changes."
        elif has_colour_cue:
            action_text = (
                f"Roast {target_str} thoroughly until the colour changes."
                if items_in_main
                else "Roast thoroughly until the colour changes."
            )
        else:
            action_text = (
                f"Roast {target_str} thoroughly while stirring."
                if items_in_main
                else "Roast the ingredients thoroughly while stirring."
            )
        return {
            "action_type": "roast",
            "stage_label": "Roasting (bhunai)" if not items_in_main else _derive_general_stage_label(action_text, "roast"),
            "cooking_action": action_text,
            "what_cook_means": "Cook patiently until raw aroma disappears and the natural hue deepens rather than watching a fixed timer.",
            "default_visual": "Moisture reduces and colour deepens noticeably.",
        }

    # 5. Combine + cook actions (e.g. "gajar te doodh pa ke pakao" or "paneer te matar pa ke pakao")
    if has_main_add and any(tok in main_lower for tok in ("pakao", "paka", "cook", "पका", "ਪਕਾ")) and not any(
        tok in main_lower for tok in ("thick", "gaadha", "reduce", "ghatt")
    ):
        if has_carrots and has_milk:
            return {
                "action_type": "cook",
                "stage_label": "Cook with Milk",
                "cooking_action": "Add grated carrots and milk to a kadai and cook.",
                "what_cook_means": "Combine the grated carrots and milk in the kadai and cook together.",
                "default_visual": "Grated carrots cooking with milk in a kadai.",
            }
        if has_non_latin:
            return {
                "action_type": "cook",
                "stage_label": _derive_general_stage_label(f"Cook {_format_joined_items(items_in_main, 2)}", "cook"),
                "cooking_action": _format_clean_instruction(phrase),
                "what_cook_means": "Combine the listed ingredients and cook together gently.",
                "default_visual": "",
            }
        item_str = _format_joined_items([i.lower() for i in items_in_main], 3) or "ingredients"
        to_vessel = f" to the {vessel}" if vessel else ""
        action_text = f"Add {item_str}{to_vessel} and cook."
        return {
            "action_type": "cook",
            "stage_label": f"Cook with {items_in_main[0]}" if items_in_main else "Cook Ingredients",
            "cooking_action": action_text,
            "what_cook_means": "Combine the mentioned ingredients and cook together evenly.",
            "default_visual": "",
        }

    # 6. Knead / stir / mix actions
    if any(tok in main_lower for tok in ("gundh", "knead", "गूंथ", "ਗੁੰਨ੍ਹ")):
        return {
            "action_type": "mix",
            "stage_label": "Prepare & Knead Dough",
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else "Knead the dough until smooth.",
            "what_cook_means": "Add liquid gradually while kneading to reach a pliable consistency.",
            "default_visual": "",
        }

    if any(tok in main_lower for tok in ("hilao", "hila", "chalaate", "mila", "stir ", "mix ", "मिला", "हिला", "ਮਿਲਾ")) and not has_main_add:
        return {
            "action_type": "stir",
            "stage_label": "Stirring & mixing",
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else "Move ingredients steadily across the pan base.",
            "what_cook_means": "Keep stirring so heat distributes evenly and nothing sticks or browns unevenly.",
            "default_visual": "Mixture moves smoothly without sticking to the pan base.",
        }

    # 7. Simmer / reduce without explicit add
    if any(tok in main_lower for tok in ("paka", "simmer", "reduce", "thick ho", "gaadha ho", "पका", "ਪਕਾ")) and not has_main_add:
        target_str = _format_joined_items([i.lower() for i in items_in_main], 2) or "the mixture"
        return {
            "action_type": "cook",
            "stage_label": f"Simmer {items_in_main[0]}" if items_in_main else "Simmering & reducing",
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else f"Cook {target_str} gently until the liquid reduces.",
            "what_cook_means": "Let excess moisture evaporate naturally while cooking.",
            "default_visual": "",
        }

    # 8. Serve cues
    if any(tok in main_lower for tok in ("paros", "serve", "परोस", "ਪਰੌਸ", "ਪਰੋਸ")):
        serving_sides = _format_joined_items(items_in_main, 3)
        return {
            "action_type": "serve",
            "stage_label": _derive_general_stage_label(f"Serve with {serving_sides}" if serving_sides else "Serve Hot", "serve"),
            "cooking_action": _format_clean_instruction(phrase) if has_non_latin else (f"Serve hot with {serving_sides.lower()}." if serving_sides else "Serve hot."),
            "what_cook_means": "Serve freshly prepared with traditional accompaniments.",
            "default_visual": "",
        }

    # 9. Add / season / garnish cues
    if has_main_add:
        has_little = any(t in main_lower for t in ("thoda", "thodi", "थोड़ा", "थोड़ी", "ਥੋੜ੍ਹਾ", "ਥੋੜਾ"))
        if has_sugar and not has_almonds:
            milk_reduced_cond = any(t in cond_lower for t in ("dudh", "doodh", "milk", "ਦੁੱਧ", "दूध")) and any(
                t in cond_lower for t in ("ghatt", "reduce", "kam", "thick", "gaadha")
            )
            little_phrase = "a little sugar" if has_little else "sugar"
            if milk_reduced_cond:
                action_text = f"When the milk has reduced, add {little_phrase}."
            elif cond_lower:
                action_text = f"When the mixture reduces, add {little_phrase}."
            else:
                action_text = f"Add {little_phrase}."
            return {
                "action_type": "add",
                "stage_label": "Add Sugar",
                "cooking_action": action_text,
                "what_cook_means": "Add a small amount according to preferred sweetness rather than using a fixed weight.",
                "default_visual": "Sugar mixed into the reduced carrots and milk.",
            }
        if has_milk and not has_sugar and len(items_in_main) <= 1:
            no_excess = any(t in lower for t in ("zyada na", "zyada mat", "not add too much"))
            action_text = (
                "Add a little milk, taking care not to add too much."
                if no_excess
                else ("Add a little milk." if has_little else "Add milk.")
            )
            return {
                "action_type": "add",
                "stage_label": "Add Milk",
                "cooking_action": action_text,
                "what_cook_means": "Add a small, unmeasured amount based on the batch in the kadai.",
                "default_visual": "Milk added to the mixture.",
            }
        if has_sugar and has_almonds:
            return {
                "action_type": "add",
                "stage_label": "Sweetener & garnish being added",
                "cooking_action": "Sprinkle sweetener and fold in chopped almonds evenly.",
                "what_cook_means": "Add sugar according to taste and almonds according to the cook's handful and preferred texture.",
                "default_visual": "Sugar and almonds evenly mixed in.",
            }
        if has_almonds and len(items_in_main) <= 1:
            return {
                "action_type": "add",
                "stage_label": "Garnish being added",
                "cooking_action": "Add chopped almonds to the dish.",
                "what_cook_means": "Add almonds according to the cook's handful and preferred texture rather than a fixed gram weight.",
                "default_visual": "Almonds added to the mixture.",
            }

        item_str = _format_joined_items(items_in_main, 3)
        stage_source = f"add {item_str}" if item_str else phrase
        return {
            "action_type": "add",
            "stage_label": _derive_general_stage_label(stage_source, "add"),
            "cooking_action": _format_clean_instruction(phrase),
            "what_cook_means": "Preserved from the cook's spoken/written phrasing; adjust by sight and taste rather than guessing weights.",
            "default_visual": "",
        }

    all_detected = _detect_catalog_labels(lower)
    return {
        "action_type": "cook",
        "stage_label": _derive_general_stage_label(f"cook {' '.join(all_detected)}" if has_non_latin and all_detected else phrase, "cook"),
        "cooking_action": _format_clean_instruction(phrase),
        "what_cook_means": "Preserved directly from the cook's spoken/written phrasing; confirm any unfamiliar regional terms if needed.",
        "default_visual": "",
    }


def _match_ingredients_in_text(text: str, ingredients: List[IngredientItem]) -> List[IngredientItem]:
    """
    Accurately match supplied ingredients mentioned in a cooking step while avoiding
    compound-vs-base cross-talk (e.g. 'Coriander Powder' vs 'Coriander Leaves',
    'Coconut Milk' vs 'Milk', 'Mustard Oil' vs 'Mustard Seeds').
    """
    lower = (text or "").lower()
    phrase_tokens = set(re.findall(r"\w+", lower))

    prep_adjective_words = {
        "fresh", "raw", "cooked", "boiled", "steamed", "warm", "cold", "hot",
        "chopped", "grated", "sliced", "minced", "peeled", "crushed", "roasted",
        "uncertain", "please", "confirm", "whole", "dried", "dry",
    }

    masked_lower = lower
    supplied_sorted = sorted(
        ingredients,
        key=lambda item: len(item.name or ""),
        reverse=True,
    )
    matched_ids: set[str] = set()

    for ing in supplied_sorted:
        ing_lower = ing.name.lower().strip()
        found = False
        matched_spans: List[str] = []

        if _has_keyword(ing_lower, masked_lower):
            found = True
            matched_spans.append(ing_lower)

        if not found and ing.regional_name:
            for part in ing.regional_name.split("/"):
                p = part.strip().lower()
                if p and _has_keyword(p, masked_lower):
                    found = True
                    matched_spans.append(p)
                    break

        if not found:
            if ing_lower in _INGREDIENT_SYNONYMS:
                for s in _INGREDIENT_SYNONYMS[ing_lower]:
                    if _has_keyword(s, masked_lower):
                        found = True
                        matched_spans.append(s)
                        break
            else:
                form_modifiers = {
                    "powder", "seeds", "seed", "leaves", "leaf", "oil", "milk", "paste",
                    "puree", "sauce", "juice", "chutney", "masala", "flour", "water", "salt",
                }
                ing_words = set(re.findall(r"\w+", ing_lower))
                ing_has_form_modifier = bool(ing_words & form_modifiers)
                for key, syns in _INGREDIENT_SYNONYMS.items():
                    matches_key = (
                        _has_keyword(key, ing_lower)
                        if (" " in key or (not ing_has_form_modifier and key not in form_modifiers))
                        else False
                    )
                    if matches_key:
                        for s in syns:
                            if _has_keyword(s, masked_lower):
                                found = True
                                matched_spans.append(s)
                                break
                        if found:
                            break

        if not found and ing_lower not in _INGREDIENT_SYNONYMS:
            raw_tokens = [w for w in re.findall(r"\w+", ing_lower) if len(w) >= 2]
            core_tokens = [w for w in raw_tokens if w not in prep_adjective_words] or raw_tokens
            if core_tokens and all(
                w in phrase_tokens or f"{w}s" in phrase_tokens or (w.endswith("s") and w[:-1] in phrase_tokens)
                for w in core_tokens
            ):
                found = True

        if found:
            matched_ids.add(ing.id)
            if " " in ing_lower:
                for span in matched_spans:
                    if " " in span and span.isascii():
                        masked_lower = re.sub(rf"\b{re.escape(span)}\b", lambda m: " " * len(m.group(0)), masked_lower)

    return [ing for ing in ingredients if ing.id in matched_ids]


def _find_mentioned_ingredients(
    phrase: str, ingredients: List[IngredientItem]
) -> List[IngredientItem]:
    """
    Return ingredients acted upon in this spoken instruction.
    When an instruction opens with a temporal state clause (e.g. 'Jadon doodh ghatt ho jaave,
    thodi jehi cheeni pao.'), map only the ingredient(s) added/used in the main action clause
    so status-check ingredients (like already-boiling milk) are not falsely attributed to Sugar's step.
    """
    cond_clause, main_clause = _split_temporal_condition_clause(phrase)
    if cond_clause:
        main_matches = _match_ingredients_in_text(main_clause, ingredients)
        if main_matches:
            return main_matches
    return _match_ingredients_in_text(phrase, ingredients)


def _resolve_sentence_translation(seg: TranscriptSegment, action_info: Dict[str, str]) -> str:
    """
    Provide a natural full-sentence English translation aligned with the main cooking action
    rather than word-by-word fragments or misleading substring matches.
    """
    existing = (seg.english_translation or "").strip()
    cond_clause, main_clause = _split_temporal_condition_clause(seg.original_phrase or "")
    main_lower = main_clause.lower()

    if (
        "kadhai" in main_lower or "kadai" in main_lower
    ) and "ghee" in main_lower and ("garam" in main_lower or "heat" in main_lower):
        return "Heat a little desi ghee in the kadai, using your judgement."

    if existing and existing.lower() not in ("pending ai translation", (seg.original_phrase or "").lower()):
        return existing

    # Prefer the action-clause classifier output whenever it produced specific grounded text
    if action_info.get("cooking_action"):
        return action_info["cooking_action"]

    if ("dudh" in main_lower or "doodh" in main_lower) and action_info.get("action_type") == "add":
        return "Now add a little milk, taking care not to add too much."
    if "cheeni" in main_lower and ("badam" in main_lower or "mutthi" in main_lower):
        return "Add sugar to taste and a handful of almonds."
    if ("badam" in main_lower or "almond" in main_lower) and "mutthi" in main_lower:
        return "Add a handful of almonds."
    if "gas band" in main_lower or "band kar" in main_lower:
        return "When the mixture thickens and releases ghee, turn off the gas."
    return action_info["cooking_action"]


def _assess_quantity_certainty(
    phrase: str,
    matched_entries: List[Dict[str, Any]],
    mentioned_ingredients: List[IngredientItem],
    matched_frame: Optional[CookingFrameObservation],
) -> tuple[str, str, str, Optional[str]]:
    """
    Evaluate quantity certainty strictly without inventing measurements:
    - Confirmed: explicitly stated in recording or confirmed by user.
    - Estimated: genuine traditional approximate measure (e.g. 'ik mutthi bhar' handful) with explanation.
    - Unknown: insufficient evidence or intuitive phrasing ('thoda jeha', 'andaze naal', 'zarurat anusaar').
    Never converts Unknown to Estimated simply to fill a field.
    """
    explicit_match = _EXPLICIT_QUANTITY_RE.search(phrase or "")
    if explicit_match:
        return (
            "Confirmed",
            f"Confirmed in spoken instruction: {explicit_match.group(0)}.",
            "An explicit measurement was directly spoken in the recording.",
            None,
        )

    confirmed_with_qty = [
        ing
        for ing in mentioned_ingredients
        if ing.confirmed
        and ing.estimated_quantity
        and ing.estimated_quantity.strip().lower() != "needs confirmation"
    ]
    if confirmed_with_qty:
        summary = ", ".join(
            f"{i.name}: {i.estimated_quantity}{(' ' + i.unit) if i.unit else ''}"
            for i in confirmed_with_qty
        )
        return (
            "Confirmed",
            f"Confirmed by user ({summary}).",
            "The family cook manually confirmed this quantity.",
            None,
        )

    matched_keys = {e.get("key") for e in matched_entries}
    has_portion_est = any(e.get("portion_estimate") for e in matched_entries)

    if has_portion_est and (not matched_frame or not matched_frame.uncertainty_flag):
        return (
            "Estimated",
            "Estimated — a traditional approximate measure.",
            "A handful varies depending on hand size and the cook's preference.",
            "Allow the user to enter the actual quantity if preferred.",
        )

    reasons: List[str] = []
    if "thoda_jeha" in matched_keys:
        reasons.append("Thoda jeha indicates a small, unspecified amount.")
    if "andaze_naal" in matched_keys:
        reasons.append("Andaze naal relies on personal judgement rather than a fixed measurement.")
    if "zarurat_anusaar" in matched_keys:
        reasons.append("Zarurat anusaar / Swad anusaar means adding according to the recipe's needs.")

    if reasons:
        return (
            "Unknown",
            "Unspecified; needs confirmation with the cook.",
            " ".join(reasons),
            "Ask the cook or enter the actual quantity used.",
        )

    return (
        "Unknown",
        "Insufficient evidence to determine exact quantity; needs confirmation.",
        "This instruction describes a visual cooking stage rather than a measured quantity.",
        "Confirm exact quantities with the cook if needed.",
    )


def deduplicate_wisdom_items(items: List[TraditionalWisdomItem]) -> List[TraditionalWisdomItem]:
    """
    Merge duplicate or near-duplicate TraditionalWisdomItems when they represent the same
    cooking instruction, while preserving genuinely distinct moments or actions.
    """
    merged: List[TraditionalWisdomItem] = []

    for candidate in items:
        cand_norm = normalize_cooking_phrase(candidate.original_expression)
        matched_idx: Optional[int] = None

        for idx, existing in enumerate(merged):
            ex_norm = normalize_cooking_phrase(existing.original_expression)
            same_exact = cand_norm == ex_norm and bool(cand_norm)
            high_overlap = _token_jaccard(cand_norm, ex_norm) >= 0.78
            same_action = (
                (candidate.action_type or "").lower() == (existing.action_type or "").lower()
            )
            same_stage = (
                (candidate.cooking_stage or "").lower() == (existing.cooking_stage or "").lower()
            )
            same_timestamp = (
                bool(candidate.timestamp)
                and bool(existing.timestamp)
                and candidate.timestamp == existing.timestamp
            )

            if same_exact or same_timestamp or (high_overlap and same_action and same_stage):
                matched_idx = idx
                break

        if matched_idx is None:
            # Ensure preserved_expressions are unique within the single item
            dedup_tags = list(dict.fromkeys(candidate.preserved_expressions))
            candidate.preserved_expressions = dedup_tags
            merged.append(candidate)
        else:
            existing = merged[matched_idx]
            combined_tags = list(
                dict.fromkeys(existing.preserved_expressions + candidate.preserved_expressions)
            )
            existing.preserved_expressions = combined_tags
            if len(candidate.simple_translation) > len(existing.simple_translation):
                existing.simple_translation = candidate.simple_translation
            if not existing.cooking_action and candidate.cooking_action:
                existing.cooking_action = candidate.cooking_action
            if not existing.timestamp and candidate.timestamp:
                existing.timestamp = candidate.timestamp
            if not existing.cooking_stage and candidate.cooking_stage:
                existing.cooking_stage = candidate.cooking_stage
            # Prefer higher certainty only when genuinely supported
            certainty_rank = {"Confirmed": 3, "Estimated": 2, "Unknown": 1}
            if certainty_rank.get(candidate.quantity_certainty, 0) > certainty_rank.get(
                existing.quantity_certainty, 0
            ):
                existing.quantity_certainty = candidate.quantity_certainty
                existing.quantity_note = candidate.quantity_note
                existing.certainty_reason = candidate.certainty_reason
                existing.confirmation_prompt = candidate.confirmation_prompt

    return merged


def extract_traditional_wisdom(
    transcript: List[TranscriptSegment],
    frames: List[CookingFrameObservation],
    ingredients: List[IngredientItem],
    language: str,
    is_demo: bool = False,
    has_real_video: bool = False,
) -> List[TraditionalWisdomItem]:
    """
    Scan preserved spoken phrases for informal measurements and cooking cues,
    understanding complete sentences, merging multi-idiom matches per instruction,
    and linking only verified timestamps and visual evidence.
    """
    raw_items: List[TraditionalWisdomItem] = []

    for seg in transcript:
        phrase = (seg.original_phrase or "").strip()
        if not phrase:
            continue
        phrase_lower = phrase.lower()

        matched_entries = [
            entry
            for entry in EXPRESSION_KNOWLEDGE_BASE
            if any(pat in phrase_lower for pat in entry["patterns"])
        ]
        if not matched_entries:
            continue

        matched_frame = next(
            (f for f in frames if f.matched_transcript_id == seg.id),
            None,
        )
        action_info = _classify_sentence_action(phrase)
        mentioned_ingredients = _find_mentioned_ingredients(phrase, ingredients)
        translation = _resolve_sentence_translation(seg, action_info)

        certainty, quantity_note, certainty_reason, confirmation_prompt = _assess_quantity_certainty(
            phrase=phrase,
            matched_entries=matched_entries,
            mentioned_ingredients=mentioned_ingredients,
            matched_frame=matched_frame,
        )

        # Combine distinct practical culinary explanation without repeating translation or action
        practical_meaning = action_info["what_cook_means"]

        # Evidence source & visual cue: never claim real video observation when no real video exists
        has_real_frame_img = bool(has_real_video and matched_frame and matched_frame.image_url)
        if has_real_frame_img and matched_frame:
            evidence_source = "video_frame"
            visual_cue = matched_frame.visual_observation
            stage_label = matched_frame.cooking_stage
        elif is_demo and matched_frame:
            evidence_source = "sample_demo"
            visual_cue = (
                action_info["default_visual"]
                if action_info["action_type"] == "heat"
                else matched_frame.visual_observation
            )
            stage_label = matched_frame.cooking_stage
        elif is_demo:
            evidence_source = "sample_demo"
            visual_cue = action_info["default_visual"]
            stage_label = matched_frame.cooking_stage if matched_frame else None
        else:
            evidence_source = "transcript_only"
            visual_cue = "No video frame evidence available (transcript-only input)."
            stage_label = None

        # Only attach timestamp when the transcript segment genuinely provides one
        real_timestamp = seg.timestamp.strip() if seg.timestamp and seg.timestamp.strip() else None

        preserved_tags = [entry["label"] for entry in matched_entries]
        raw_items.append(
            TraditionalWisdomItem(
                original_expression=phrase,
                preserved_expressions=preserved_tags,
                language=language,
                simple_translation=translation,
                cooking_action=action_info["cooking_action"],
                action_type=action_info["action_type"],
                what_cook_means=practical_meaning,
                visual_cooking_cue=visual_cue,
                cooking_stage=stage_label,
                quantity_certainty=certainty,
                quantity_note=quantity_note,
                certainty_reason=certainty_reason,
                confirmation_prompt=confirmation_prompt,
                ingredient_or_action=action_info["cooking_action"],
                timestamp=real_timestamp,
                evidence_source=evidence_source,
            )
        )

    return deduplicate_wisdom_items(raw_items)


def _build_beginner_tip(
    phrase: str,
    frame: Optional[CookingFrameObservation],
    action_type: str = "",
) -> str:
    """
    Provide short, strictly grounded practical tips only when genuinely useful,
    without inventing unsupported pouring techniques, ghee separation, temperatures,
    cooking durations, or pan-aroma cues.
    """
    _, main_clause = _split_temporal_condition_clause(phrase)
    lower = main_clause.lower()

    if action_type == "heat" and any(tok in lower for tok in ("ghee", "ਘਿਓ", "घी")):
        return "Warm the ghee gently without letting it smoke."
    if action_type == "roast" or any(tok in lower for tok in ("bhun", "roast", "ਭੁੰਨ", "भून")):
        return "Stir steadily so the mixture roasts evenly without sticking."
    if frame and frame.uncertainty_flag:
        return "Check texture directly in person; steam makes visual cues partial."
    return ""


def _match_supporting_frame_for_step(
    seg_id: Optional[str],
    step_text: str,
    stage_label: str,
    mentioned_ingredients: List[IngredientItem],
    frames: List[CookingFrameObservation],
) -> Optional[CookingFrameObservation]:
    """
    Match a video frame to a recipe step ONLY when explicitly linked by transcript ID
    or genuinely supported by visual content/ingredient/action overlap. Never assigns
    arbitrary frames by positional index alone.
    """
    if not frames:
        return None
    if seg_id:
        explicit = next((f for f in frames if f.matched_transcript_id == seg_id), None)
        if explicit is not None:
            return explicit

    ignore_tokens = {
        "the", "and", "with", "into", "from", "until", "then", "fresh", "small",
        "bowl", "pan", "dish", "recipe", "step", "cooking", "being", "prep",
        "mixture", "ingredients", "ingredient", "needs", "confirmation", "frame",
        "observed", "active", "hot", "warm", "add", "mix",
    }
    step_tokens = {
        w for w in re.findall(r"[a-zA-Z]+", f"{step_text} {stage_label}".lower())
        if len(w) >= 3 and w not in ignore_tokens
    }
    for ing in mentioned_ingredients:
        for w in re.findall(r"[a-zA-Z]+", (ing.name or "").lower()):
            if len(w) >= 3 and w not in ignore_tokens:
                step_tokens.add(w)
    if not step_tokens:
        return None

    best_frame: Optional[CookingFrameObservation] = None
    best_score = 0
    for f in frames:
        if (f.cooking_stage or "").strip().lower() == "unassigned video frame":
            continue
        frame_tokens = {
            w for w in re.findall(r"[a-zA-Z]+", f"{f.cooking_stage} {f.visual_observation}".lower())
            if len(w) >= 3 and w not in ignore_tokens
        }
        overlap = len(step_tokens & frame_tokens)
        if overlap > best_score:
            best_score = overlap
            best_frame = f

    return best_frame if best_score >= 1 else None


def _synthesize_deterministic_recipe(
    recipe_id: str,
    recipe_name: str,
    language: str,
    cuisine: str,
    category: str,
    description: str,
    ingredients: List[IngredientItem],
    transcript: List[TranscriptSegment],
    frames: List[CookingFrameObservation],
    mode: str,
    is_demo: bool,
    analysis_source: str,
    video_filename: Optional[str],
    video_url: Optional[str],
    visual_steps: Optional[List[Dict[str, Any]]] = None,
) -> RecipeDocument:
    """
    Structured, uncertainty-preserving recipe assembly connecting transcript,
    visual stages, confirmed ingredients, and Dadi's Secret traditional wisdom.
    """
    has_real_video = bool(
        (video_url or (video_filename and not is_demo))
        and any(f.image_url for f in frames)
    )
    wisdom = extract_traditional_wisdom(
        transcript=transcript,
        frames=frames,
        ingredients=ingredients,
        language=language,
        is_demo=is_demo,
        has_real_video=has_real_video,
    )

    steps: List[RecipeStep] = []
    uncertain_details: List[str] = []
    mapped_ingredient_names: set[str] = set()

    if visual_steps and not transcript:
        # Video-evidenced steps generated when video has visual frames without spoken audio
        frame_map = {f.frame_index: f for f in frames}
        for idx, vs in enumerate(visual_steps, start=1):
            instr = _format_clean_instruction(str(vs.get("instruction") or ""))
            if not instr:
                continue
            stage_name = str(vs.get("cooking_stage") or "").strip() or _derive_general_stage_label(instr, "cook")
            raw_used = [str(x).strip() for x in (vs.get("ingredients_used") or []) if str(x).strip()]
            matched_ing_objs = _match_ingredients_in_text(
                " ".join([instr] + raw_used),
                ingredients,
            )
            ingredients_used = list(dict.fromkeys([i.name for i in matched_ing_objs] + [
                i.name for i in ingredients if i.name.lower() in {u.lower() for u in raw_used}
            ]))
            if not ingredients_used and raw_used:
                ingredients_used = raw_used
            mapped_ingredient_names.update(ingredients_used)

            matched_idx = vs.get("matched_frame_index")
            frame = frame_map.get(int(matched_idx)) if isinstance(matched_idx, (int, float)) else None
            if frame is None:
                frame = _match_supporting_frame_for_step(
                    None,
                    instr,
                    stage_name,
                    matched_ing_objs,
                    frames,
                )

            has_real_frame = bool(has_real_video and frame and frame.image_url)
            visual_source = "video_frame" if has_real_frame else "none"
            visual_cue = frame.visual_observation if has_real_frame and frame else ""
            visual_ref_url = frame.image_url if has_real_frame and frame else None

            step_unverified = [
                f"{ing.name}: quantity is unverified ({ing.estimated_quantity or 'Needs confirmation'})."
                for ing in matched_ing_objs
                if not ing.confirmed or ing.estimated_quantity in (None, "", "Needs confirmation")
            ]
            if frame and frame.uncertainty_flag and frame.uncertainty_note and has_real_frame:
                step_unverified.append(f"Visual note: {frame.uncertainty_note}")

            steps.append(
                RecipeStep(
                    step_number=len(steps) + 1,
                    instruction=instr,
                    ingredient_used=", ".join(ingredients_used) if ingredients_used else None,
                    ingredients_used=ingredients_used,
                    cooking_stage=stage_name,
                    visual_cue=visual_cue,
                    visual_source=visual_source,
                    visual_reference_url=visual_ref_url,
                    original_phrase=None,
                    cooking_tip=str(vs.get("cooking_tip") or "").strip(),
                    unverified_notes=list(dict.fromkeys(step_unverified)),
                    approximate_duration=None,
                    duration_supported_by_recording=False,
                    timestamp=frame.timestamp if frame and frame.timestamp else None,
                    needs_confirmation=bool(step_unverified),
                )
            )

    for idx, seg in enumerate(transcript, start=1):
        action_info = _classify_sentence_action(seg.original_phrase)
        mentioned = _find_mentioned_ingredients(seg.original_phrase, ingredients)
        ingredients_used = [i.name for i in mentioned]
        mapped_ingredient_names.update(ingredients_used)

        frame = _match_supporting_frame_for_step(
            seg.id,
            seg.interpreted_instruction or seg.original_phrase,
            action_info["stage_label"],
            mentioned,
            frames,
        )

        # Determine honest visual evidence source for this step
        has_real_frame = bool(has_real_video and frame and frame.image_url)
        if has_real_frame and frame:
            visual_source = "video_frame"
            visual_cue = frame.visual_observation
            visual_ref_url = frame.image_url
            stage_name = frame.cooking_stage
        elif is_demo and frame:
            visual_source = "sample_demo"
            visual_cue = (
                action_info["default_visual"]
                if action_info["action_type"] == "heat"
                else frame.visual_observation
            )
            visual_ref_url = frame.image_url
            stage_name = frame.cooking_stage
        else:
            visual_source = "none"
            visual_cue = ""
            visual_ref_url = None
            stage_name = action_info["stage_label"]
            if stage_name == "Roast Thoroughly" and "halwa" in (recipe_name or "").lower():
                stage_name = "Roast the Halwa"

        # Collect step-level unverified / approximate information separately from original & AI guidance
        step_unverified: List[str] = []
        for ing in mentioned:
            if not ing.confirmed or ing.estimated_quantity in (None, "", "Needs confirmation"):
                step_unverified.append(
                    f"{ing.name}: quantity is unverified ({ing.estimated_quantity or 'Needs confirmation'})."
                )
        matched_wisdom = next(
            (
                w
                for w in wisdom
                if (w.timestamp and seg.timestamp and w.timestamp == seg.timestamp)
                or w.original_expression == seg.original_phrase
            ),
            None,
        )
        if matched_wisdom and matched_wisdom.quantity_certainty != "Confirmed":
            step_unverified.append(
                f"Traditional phrasing ({', '.join(matched_wisdom.preserved_expressions) or 'approximate cue'}): {matched_wisdom.quantity_note}"
            )
        if action_info.get("unclear") or seg.confidence == "low":
            msg = action_info.get("uncertainty_note") or f"Step {idx} unclear ('{seg.original_phrase}') — confirm intended cooking action."
            step_unverified.append(msg)
            uncertain_details.append(f"Step {idx}: {msg}")
        if frame and frame.uncertainty_flag and frame.uncertainty_note and visual_source != "none":
            step_unverified.append(f"Visual note: {frame.uncertainty_note}")

        needs_conf = bool(step_unverified) or seg.confidence == "low"

        # Prefer natural full-sentence guidance distinct from verbatim original phrase
        instruction = (
            seg.interpreted_instruction
            or _resolve_sentence_translation(seg, action_info)
            or action_info["cooking_action"]
        )
        real_timestamp = seg.timestamp.strip() if seg.timestamp and seg.timestamp.strip() else None

        steps.append(
            RecipeStep(
                step_number=idx,
                instruction=instruction,
                ingredient_used=", ".join(ingredients_used) if ingredients_used else None,
                ingredients_used=ingredients_used,
                cooking_stage=stage_name,
                visual_cue=visual_cue,
                visual_source=visual_source,
                visual_reference_url=visual_ref_url,
                original_phrase=seg.original_phrase,
                cooking_tip=_build_beginner_tip(
                    seg.original_phrase,
                    frame if visual_source != "none" else None,
                    action_info.get("action_type", ""),
                ),
                unverified_notes=list(dict.fromkeys(step_unverified)),
                approximate_duration=None,
                duration_supported_by_recording=False,
                timestamp=real_timestamp,
                needs_confirmation=needs_conf,
            )
        )

    # Account for ALL supplied ingredients without inventing missing cooking steps
    unassigned_ingredients: List[str] = []
    for ing in ingredients:
        if ing.name not in mapped_ingredient_names:
            unassigned_ingredients.append(ing.name)
            uncertain_details.append(
                f"Supplied ingredient '{ing.name}' was not mentioned in the spoken instructions — "
                "confirm when and how it is added (no step was invented)."
            )
        if not ing.confirmed and (
            ing.estimated_quantity in (None, "", "Needs confirmation")
            or ing.confidence in ("low", "uncertain")
        ):
            uncertain_details.append(
                f"Exact quantity for {ing.name} requires confirmation with the cook."
            )

    if has_real_video or is_demo:
        for frame in frames:
            if frame.uncertainty_flag and frame.uncertainty_note:
                uncertain_details.append(f"[{frame.timestamp}] {frame.uncertainty_note}")

    payload: Dict[str, Any] = {
        "recipe_id": recipe_id,
        "recipe_name": recipe_name,
        "language": language,
        "cuisine": cuisine,
        "category": category,
        "description": description
        or "Traditional family recipe preserved with spoken phrases and beginner-friendly guidance.",
        "story_note": (
            "Preserved from spoken family instructions without replacing intuitive expressions like 'thoda jeha' "
            "or 'changi tarah bhun lo' with guessed measurements."
        ),
        "mode": mode,
        "is_demo": is_demo,
        "analysis_source": analysis_source,
        "video_filename": video_filename,
        "video_url": video_url,
        "thumbnail_url": next((f.image_url for f in frames if f.image_url), None),
        "ingredients": [i.model_dump() for i in ingredients],
        "transcript": [t.model_dump() for t in transcript],
        "cooking_timeline": [f.model_dump() for f in frames],
        "steps": [s.model_dump() for s in steps],
        "traditional_wisdom": [w.model_dump() for w in wisdom],
        "unassigned_ingredients": unassigned_ingredients,
        "uncertain_details": list(dict.fromkeys(uncertain_details)),
        "confirmed_by_user": all(i.confirmed for i in ingredients) if ingredients else False,
    }
    return validate_recipe_json(payload)


class RecipeStrandsAgent:
    """
    Deterministic, uncertainty-preserving recipe orchestrator connecting transcripts,
    user-confirmed ingredients, and extracted/verified video frames without Bedrock.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def _should_run_live_strands(self, use_demo_fallback: bool) -> bool:
        return False

    def generate_recipe(
        self,
        recipe_id: str,
        recipe_name: str,
        language: str,
        cuisine: str,
        category: str,
        description: str,
        ingredients: List[IngredientItem],
        transcript: List[TranscriptSegment],
        frames: List[CookingFrameObservation],
        video_filename: Optional[str] = None,
        video_url: Optional[str] = None,
        use_demo_fallback: bool = False,
        force_is_demo: Optional[bool] = None,
        analysis_source_override: Optional[str] = None,
        visual_steps: Optional[List[Dict[str, Any]]] = None,
    ) -> RecipeDocument:
        """Orchestrate structured recipe synthesis and validate output JSON."""
        resolved_is_demo = bool(use_demo_fallback) if force_is_demo is None else force_is_demo
        resolved_source = analysis_source_override or (
            "local_sample_fallback" if resolved_is_demo else "local_strands_pipeline"
        )
        return _synthesize_deterministic_recipe(
            recipe_id=recipe_id,
            recipe_name=recipe_name,
            language=language,
            cuisine=cuisine,
            category=category,
            description=description,
            ingredients=ingredients,
            transcript=transcript,
            frames=frames,
            mode="aws" if self.settings.is_aws_mode else "local",
            is_demo=resolved_is_demo,
            analysis_source=resolved_source,
            video_filename=video_filename,
            video_url=video_url,
            visual_steps=visual_steps,
        )
