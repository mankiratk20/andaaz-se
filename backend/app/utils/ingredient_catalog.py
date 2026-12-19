"""
Shared culinary ingredient catalog for Andaaz Se.

Single source of truth for transcript ingredient extraction (wispr_service) and
per-step ingredient mapping / semantic stage labelling (recipe_agent).
Supports English, Hindi, and Punjabi terminology without colliding on compound
vs. base ingredient names (e.g. 'Coriander Leaves' vs 'Coriander Powder').
"""

from __future__ import annotations

from typing import Dict, List, Tuple

# Ordered with multi-word compound items prioritized cleanly before shorter bases
# Tuple format: (canonical_name, regional_name, category, keywords)
COOKING_INGREDIENT_CATALOG: List[Tuple[str, str, str, List[str]]] = [
    ("Carrots", "Gajar / Gajrela", "Vegetable", ["carrot", "carrots", "gajar", "gajrela", "गाजर", "ਗਾਜਰ"]),
    ("Milk", "Dudh / Doodh", "Dairy", ["milk", "dudh", "doodh", "दूध", "ਦੁੱਧ"]),
    ("Desi Ghee", "Desi Ghee", "Cooking fat", ["desi ghee", "ghee", "घी", "ਘਿਓ"]),
    ("Sugar", "Cheeni / Shakkar", "Sweetener", ["sugar", "cheeni", "shakkar", "चीनी", "शक्कर", "ਖੰਡ"]),
    ("Jaggery", "Gud / Gur", "Sweetener", ["jaggery", "gud", "gur", "गुड़", "ਗੁੜ"]),
    ("Honey", "Shahad", "Sweetener", ["honey", "shahad", "शहद", "ਸ਼ਹਿਦ"]),
    ("Almonds", "Badam", "Dry fruit", ["almond", "almonds", "badam", "बादाम", "ਬਦਾਮ"]),
    ("Green Cardamom", "Chhoti Elaichi", "Spice / Aromatic", ["green cardamom", "cardamom", "elaichi", "chhoti elaichi", "इलायची", "ਇਲਾਇਚੀ"]),
    ("Black Cardamom", "Badi Elaichi", "Spice / Aromatic", ["black cardamom", "badi elaichi", "moti elaichi", "बड़ी इलायची"]),
    ("Khoya", "Mawa", "Dairy", ["khoya", "mawa", "खोया", "मावा", "ਖੋਆ"]),
    ("Cream", "Malai / Fresh Cream", "Dairy", ["fresh cream", "cream", "malai", "मलाई", "ਮਲਾਈ"]),
    ("Cashews", "Kaju", "Dry fruit", ["cashew", "cashews", "kaju", "काजू", "ਕਾਜੂ"]),
    ("Raisins", "Kishmish", "Dry fruit", ["raisin", "raisins", "kishmish", "किशमिश", "ਕਿਸ਼ਮਿਸ਼"]),
    ("Pistachios", "Pista", "Dry fruit", ["pistachio", "pistachios", "pista", "पिस्ता", "ਪਿਸਤਾ"]),
    ("Coconut Milk", "Nariyal Ka Dudh", "Dairy / Liquid", ["coconut milk", "nariyal ka dudh", "नारियल का दूध"]),
    ("Coconut", "Nariyal / Khopra", "Fruit / Nut", ["coconut", "nariyal", "khopra", "नारियल", "ਨਾਰੀਅਲ"]),
    ("Saffron", "Kesar", "Spice / Aromatic", ["saffron", "kesar", "केसर", "ਕੇਸਰ"]),
    ("Besan", "Gram Flour / Besan", "Flour / Grain", ["besan", "gram flour", "chickpea flour", "बेसन", "ਵੇਸਣ"]),
    ("Wheat Flour", "Atta / Whole Wheat Flour", "Flour / Grain", ["whole wheat flour", "wheat flour", "atta", "आटा", "ਆਟਾ"]),
    ("Dry Flour", "Sukha Atta", "Flour / Grain", ["dry flour", "sukha atta"]),
    ("Maize Flour", "Makki Ka Atta", "Flour / Grain", ["maize flour", "makki atta", "makki ka atta", "cornmeal"]),
    ("Semolina", "Sooji / Rava", "Flour / Grain", ["semolina", "sooji", "suji", "rava", "सूजी", "ਰਵਾ"]),
    ("Poha", "Chivda / Flattened Rice", "Grain", ["poha", "flattened rice", "beaten rice", "चिवड़ा", "पोहा"]),
    ("Rice", "Chawal", "Grain", ["steamed rice", "basmati rice", "rice", "chawal", "basmati", "चावल", "ਚੌਲ"]),
    ("Dal", "Lentils / Dal", "Lentils / Legume", ["toor dal", "arhar dal", "moong dal", "masoor dal", "chana dal", "urad dal", "yellow dal", "dal", "lentils", "lentil", "दाल", "ਦਾਲ"]),
    ("Chickpeas", "Chole / Kabuli Chana", "Lentils / Legume", ["chickpeas", "chickpea", "chole", "chhole", "kabuli chana", "chana", "छोले", "चना"]),
    ("Kidney Beans", "Rajma", "Lentils / Legume", ["kidney beans", "kidney bean", "rajma", "राजमा", "ਰਾਜਮਾ"]),
    ("Paneer", "Paneer", "Dairy", ["paneer", "cottage cheese", "पनीर", "ਪਨੀਰ"]),
    ("Tofu", "Tofu", "Plant Protein", ["tofu"]),
    ("Eggs", "Anda / Ande", "Protein", ["eggs", "egg", "anda", "ande", "अंडा", "ਅੰਡਾ"]),
    ("Onion", "Pyaaz", "Vegetable", ["onion", "onions", "pyaaz", "pyaz", "प्याज", "प्याज़", "ਪਿਆਜ਼"]),
    ("Tomato Puree", "Tamatar Puree", "Vegetable / Base", ["tomato puree", "tomato paste", "tamatar puree"]),
    ("Tomato", "Tamatar", "Vegetable", ["tomato", "tomatoes", "tamatar", "टमाटर", "ਟਮਾਟਰ"]),
    ("Potato", "Aloo", "Vegetable", ["potato", "potatoes", "aloo", "आलू", "ਆਲੂ"]),
    ("Spinach", "Palak", "Vegetable / Greens", ["spinach", "palak", "पालक", "ਪਾਲਕ"]),
    ("Cauliflower", "Gobi / Phool Gobi", "Vegetable", ["cauliflower", "gobi", "gobhi", "phool gobi", "गोभी", "ਗੋਭੀ"]),
    ("Peas", "Matar", "Vegetable", ["green peas", "peas", "matar", "मटर", "ਮਟਰ"]),
    ("Capsicum", "Shimla Mirch", "Vegetable", ["capsicum", "bell pepper", "shimla mirch", "शिमला मिर्च"]),
    ("Okra", "Bhindi", "Vegetable", ["okra", "bhindi", "ladyfinger", "भिंडी", "ਭਿੰਡੀ"]),
    ("Brinjal", "Baingan / Eggplant", "Vegetable", ["brinjal", "eggplant", "aubergine", "baingan", "बैंगन", "ਬੈਂਗਣ"]),
    ("Cabbage", "Patta Gobi", "Vegetable", ["cabbage", "patta gobi", "bandh gobi", "पत्ता गोभी"]),
    ("Green Chilli", "Hari Mirch", "Herb / Spice", ["green chilli", "green chillies", "green chili", "green chilies", "hari mirch", "हरी मिर्च", "ਹਰੀ ਮਿਰਚ"]),
    ("Dried Red Chilli", "Sabut Lal Mirch", "Spice", ["dried red chilli", "dried red chillies", "dried red chili", "dried red chilies", "whole red chilli", "dry red chilli", "sabut lal mirch", "सूखी लाल मिर्च"]),
    ("Coriander Leaves", "Hara Dhaniya", "Herb", ["coriander leaves", "fresh coriander", "chopped coriander", "hara dhaniya", "dhaniya leaves", "cilantro", "हरा धनिया", "ਧਨੀਆ"]),
    ("Coriander Powder", "Dhaniya Powder", "Spice", ["coriander powder", "dhaniya powder", "धनिया पाउडर"]),
    ("Coriander Seeds", "Sabut Dhaniya", "Spice", ["coriander seeds", "sabut dhaniya", "साबुत धनिया"]),
    ("Mint Leaves", "Pudina", "Herb", ["mint leaves", "fresh mint", "pudina", "पुदीना", "ਪੁਦੀਨਾ"]),
    ("Curry Leaves", "Kadi Patta", "Herb", ["curry leaves", "curry leaf", "kadi patta", "kari patta", "करी पत्ता"]),
    ("Fenugreek Leaves", "Methi", "Herb / Greens", ["fenugreek leaves", "fresh methi", "methi leaves", "methi", "मेथी", "ਮੇਥੀ"]),
    ("Kasuri Methi", "Dried Fenugreek Leaves", "Herb / Spice", ["kasuri methi", "kasoori methi", "dried fenugreek", "कसूरी मेथी"]),
    ("Ginger", "Adrak", "Aromatic", ["ginger", "adrak", "अदरक", "ਅਦਰਕ"]),
    ("Garlic", "Lehson", "Aromatic", ["garlic", "lehson", "lasan", "लहसुन", "ਲਸਣ"]),
    ("Red Chilli Powder", "Lal Mirch Powder", "Spice", ["red chilli powder", "red chili powder", "lal mirch powder", "lal mirch", "लाल मिर्च पाउडर"]),
    ("Turmeric", "Haldi", "Spice", ["turmeric powder", "turmeric", "haldi", "हल्दी", "ਹਲਦੀ"]),
    ("Salt", "Namak", "Seasoning", ["salt", "namak", "नमक", "ਨਮਕ"]),
    ("Black Salt", "Kala Namak", "Seasoning", ["black salt", "kala namak", "काला नमक"]),
    ("Cumin", "Jeera", "Spice", ["cumin seeds", "cumin", "jeera", "जीरा", "ਜੀਰਾ"]),
    ("Mustard Oil", "Sarson Ka Tel", "Cooking fat", ["mustard oil", "sarson ka tel", "sarson oil", "सरसों का तेल"]),
    ("Mustard Seeds", "Rai / Sarson", "Spice", ["mustard seeds", "black mustard seeds", "rai", "sarson", "राई"]),
    ("Fennel Seeds", "Saunf", "Spice", ["fennel seeds", "fennel", "saunf", "सौंफ", "ਸੌਂਫ"]),
    ("Bay Leaf", "Tej Patta", "Spice", ["bay leaf", "bay leaves", "tej patta", "तेज पत्ता"]),
    ("Cloves", "Laung", "Spice", ["cloves", "clove", "laung", "लौंग"]),
    ("Cinnamon", "Dalchini", "Spice", ["cinnamon", "dalchini", "दालचीनी"]),
    ("Black Pepper", "Kali Mirch", "Spice", ["black pepper", "peppercorns", "kali mirch", "काली मिर्च"]),
    ("Asafoetida", "Hing", "Spice", ["asafoetida", "hing", "heeng", "हींग", "ਹਿੰਗ"]),
    ("Garam Masala", "Garam Masala", "Spice", ["garam masala", "गरम मसाला"]),
    ("Chole Masala", "Chole Masala", "Spice", ["chole masala", "chana masala powder"]),
    ("Amchur", "Dry Mango Powder", "Spice", ["amchur", "aamchur", "dry mango powder", "अमचूर"]),
    ("Chaat Masala", "Chaat Masala", "Spice", ["chaat masala", "चाट मसाला"]),
    ("Ajwain", "Carom Seeds / Ajwain", "Spice", ["ajwain", "carom seeds", "अजवाइन"]),
    ("Tamarind", "Imli", "Souring agent", ["tamarind", "imli", "इमली", "ਇਮਲੀ"]),
    ("Lemon Juice", "Nimbu Ras", "Citrus", ["lemon juice", "lime juice", "nimbu ras", "नींबू का रस"]),
    ("Lemon", "Nimbu", "Citrus", ["lemon", "lemons", "nimbu", "नींबू", "ਨਿੰਬੂ"]),
    ("Tea Leaves", "Chai Patti", "Beverage / Colour", ["tea leaves", "tea bag", "chai patti", "चाय पत्ती"]),
    ("Baking Soda", "Meetha Soda", "Leavening", ["baking soda", "cooking soda", "meetha soda"]),
    ("Water", "Paani", "Liquid", ["water", "paani", "pani", "पानी", "ਪਾਣੀ"]),
    ("Oil", "Tel", "Cooking fat", ["cooking oil", "vegetable oil", "oil", "tel", "तेल", "ਤੇਲ"]),
    ("Butter", "Makkhan", "Dairy / Fat", ["white butter", "butter", "makkhan", "makhan", "मक्खन", "ਮੱਖਣ"]),
    ("Curd", "Dahi / Yogurt", "Dairy", ["curd", "dahi", "yogurt", "yoghurt", "दही", "ਦਹੀਂ"]),
    ("Pickle", "Achaar", "Condiment", ["pickle", "achaar", "achar", "अचार", "ਅਚਾਰ"]),
    ("Green Chutney", "Hari Chutney", "Condiment", ["green chutney", "hari chutney", "mint chutney", "chutney", "चटनी", "ਚਟਨੀ"]),
]


def build_ingredient_synonyms() -> Dict[str, List[str]]:
    """Build singular/canonical synonym dictionary from COOKING_INGREDIENT_CATALOG without duplicate keys."""
    synonyms: Dict[str, List[str]] = {}
    for canonical, _, _, keywords in COOKING_INGREDIENT_CATALOG:
        synonyms[canonical.lower()] = list(keywords)

    # Common singular aliases used across existing callers & custom ingredient names
    aliases = {
        "carrot": synonyms["carrots"],
        "ghee": synonyms["desi ghee"],
        "almond": synonyms["almonds"],
        "cardamom": synonyms["green cardamom"],
        "yogurt": synonyms["curd"],
        "potato": synonyms["potato"],
    }
    synonyms.update(aliases)
    return synonyms
