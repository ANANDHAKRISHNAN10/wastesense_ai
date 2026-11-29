from dataclasses import dataclass
from typing import Dict, Tuple

# Confidence thresholds
HIGH_CONF_THRESHOLD = 0.65   # Accept & trigger automatic sorting
MED_CONF_THRESHOLD = 0.42    # Request another image / additional inspection
# Below MED_CONF_THRESHOLD   -> Classify as Other/Unknown & block auto-sort

@dataclass(frozen=True)
class WasteInfo:
    category: str
    bin_id: int
    bin_name: str
    color_bgr: Tuple[int, int, int]

# Map YOLO class names -> (Category, Bin ID, Bin Name, BGR Color)
OBJECT_TO_WASTE: Dict[str, WasteInfo] = {
    # Unified 9-Class Model Names (1-to-1 with Hardware Bins)
    "biodegradable": WasteInfo("Biodegradable", 1, "Bin 1 - Green (Biodegradable)", (60, 190, 60)),
    "paper_cardboard": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "plastic": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "metal": WasteInfo("Metal", 4, "Bin 4 - Grey (Metal)", (160, 160, 160)),
    "glass": WasteInfo("Glass", 5, "Bin 5 - Teal (Glass)", (180, 180, 0)),
    "e_waste": WasteInfo("E-waste", 6, "Bin 6 - Purple (E-waste)", (190, 80, 190)),
    "hazardous": WasteInfo("Hazardous", 7, "Bin 7 - Red (Hazardous)", (0, 0, 220)),
    "sanitary": WasteInfo("Sanitary", 8, "Bin 8 - Pink (Sanitary)", (180, 105, 255)),
    "cloth": WasteInfo("Other/Unknown", 9, "Bin 9 - Black (Manual Check)", (60, 60, 60)),

    # Legacy / Granular Aliases (Paper)
    "Match_Box": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "cardboard": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "cigarette_packet": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "newspaper": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "paper": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),
    "paper_cup": WasteInfo("Paper", 2, "Bin 2 - Blue (Paper)", (200, 120, 0)),

    # Plastic
    "nylon": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "plastic carry": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "plastic_carry": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "plastic_bottle": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "plastic_container": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "plastic_sack": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),
    "thermocol": WasteInfo("Plastic", 3, "Bin 3 - Yellow (Plastic)", (0, 200, 255)),

    # Metal
    "aluminium_foil": WasteInfo("Metal", 4, "Bin 4 - Grey (Metal)", (160, 160, 160)),

    # Glass
    "glass_bottle": WasteInfo("Glass", 5, "Bin 5 - Teal (Glass)", (180, 180, 0)),

    # Biodegradable
    "banana": WasteInfo("Biodegradable", 1, "Bin 1 - Green (Biodegradable)", (60, 190, 60)),
    "apple": WasteInfo("Biodegradable", 1, "Bin 1 - Green (Biodegradable)", (60, 190, 60)),
    "orange": WasteInfo("Biodegradable", 1, "Bin 1 - Green (Biodegradable)", (60, 190, 60)),
    "food_scraps": WasteInfo("Biodegradable", 1, "Bin 1 - Green (Biodegradable)", (60, 190, 60)),

    # E-waste
    "cell_phone": WasteInfo("E-waste", 6, "Bin 6 - Purple (E-waste)", (190, 80, 190)),
    "keyboard": WasteInfo("E-waste", 6, "Bin 6 - Purple (E-waste)", (190, 80, 190)),
    "mouse": WasteInfo("E-waste", 6, "Bin 6 - Purple (E-waste)", (190, 80, 190)),
    "electronic_waste": WasteInfo("E-waste", 6, "Bin 6 - Purple (E-waste)", (190, 80, 190)),

    # Hazardous
    "medicine_wrapper": WasteInfo("Hazardous", 7, "Bin 7 - Red (Hazardous)", (0, 0, 220)),

    # Other/Unknown (Textiles & Rubber)
    "cotton": WasteInfo("Other/Unknown", 9, "Bin 9 - Black (Manual Check)", (60, 60, 60)),
    "rubber": WasteInfo("Other/Unknown", 9, "Bin 9 - Black (Manual Check)", (60, 60, 60)),
}

UNKNOWN_WASTE = WasteInfo("Other/Unknown", 9, "Bin 9 - Black (Manual Check)", (60, 60, 60))

_NORMALIZED_WASTE: Dict[str, WasteInfo] = {
    k.strip().lower().replace(" ", "_"): v for k, v in OBJECT_TO_WASTE.items()
}


def lookup_waste_info(object_name: str) -> WasteInfo:
    """Finds WasteInfo for a YOLO class name, tolerating case and space/underscore differences."""
    if object_name in OBJECT_TO_WASTE:
        return OBJECT_TO_WASTE[object_name]
    normalized = object_name.strip().lower().replace(" ", "_")
    return _NORMALIZED_WASTE.get(normalized, UNKNOWN_WASTE)


def resolve_decision(object_name: str, confidence: float) -> dict:
    """Applies 3-tier confidence gating and returns structured sorting instructions."""
    if confidence >= HIGH_CONF_THRESHOLD:
        info = lookup_waste_info(object_name)
        return {
            "object_name": object_name.replace("_", " ").title(),
            "category": info.category,
            "bin_id": info.bin_id,
            "bin_name": info.bin_name,
            "color_bgr": info.color_bgr,
            "status": "ACCEPT",
            "allow_auto_sort": info.bin_id != 9,
            "action_note": "Auto-Sort Ready",
        }
    elif confidence >= MED_CONF_THRESHOLD:
        info = lookup_waste_info(object_name)
        return {
            "object_name": object_name.replace("_", " ").title(),
            "category": info.category,
            "bin_id": info.bin_id,
            "bin_name": info.bin_name,
            "color_bgr": (0, 165, 255),  # Orange warning
            "status": "REINSPECT",
            "allow_auto_sort": False,
            "action_note": "Medium Conf: Capture Another Angle",
        }
    else:
        return {
            "object_name": "Unknown Object",
            "category": UNKNOWN_WASTE.category,
            "bin_id": UNKNOWN_WASTE.bin_id,
            "bin_name": UNKNOWN_WASTE.bin_name,
            "color_bgr": UNKNOWN_WASTE.color_bgr,
            "status": "UNKNOWN",
            "allow_auto_sort": False,
            "action_note": "Low Conf: Auto-Sort Blocked",
        }