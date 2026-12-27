"""A small table of common foods: one typical serving each, with calories and protein.

Values are rounded typical figures from common nutrition tables (Indian home cooking, with some oil).
Aliases include Hindi and Telugu script, because Earshot writes Hindi words that way ("2 रोटी and दाल").
They are estimates, not lab numbers: a roti can be 70 or 150 kcal depending on size and ghee.
The simulated brain only knows these foods; the LLM brain knows everything (and guesses).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Food:
    name: str
    unit: str  # what "1" means: 1 piece, 1 bowl (~150 g), 1 glass (250 ml)…
    kcal: float
    protein_g: float
    aliases: tuple[str, ...] = ()


FOODS: list[Food] = [
    # Indian staples
    Food(
        "Roti",
        "piece",
        120,
        3,
        (
            "roti",
            "rotis",
            "chapati",
            "chapatis",
            "phulka",
            "phulkas",
            "रोटी",
            "रोटियां",
            "रोटियाँ",
            "चपाती",
            "फुलका",
            "చపాతీ",
            "చపాతీలు",
            "రోటీ",
            "రొట్టె",
            "రొట్టెలు",
        ),
    ),
    Food("Paratha", "piece", 260, 5, ("paratha", "parathas", "parantha", "पराठा", "पराठे", "పరాటా")),
    Food("Aloo paratha", "piece", 300, 6, ("aloo paratha", "aloo parathas", "आलू पराठा", "आलू पराठे")),
    Food("Rice", "bowl", 200, 4, ("rice", "chawal", "चावल", "అన్నం")),
    Food("Dal", "bowl", 180, 9, ("dal", "daal", "दाल", "పప్పు")),
    Food("Rajma", "bowl", 210, 11, ("rajma", "राजमा", "రాజ్మా")),
    Food("Chole", "bowl", 230, 10, ("chole", "chana", "छोले", "चना", "శనగలు")),
    Food("Sabzi", "bowl", 120, 3, ("sabzi", "sabji", "subzi", "सब्जी", "सब्ज़ी", "కూర")),
    Food("Paneer", "serving (100 g)", 265, 18, ("paneer", "पनीर", "పనీర్")),
    Food("Curd", "bowl", 90, 5, ("curd", "dahi", "yogurt", "yoghurt", "दही", "పెరుగు")),
    Food("Idli", "piece", 58, 2, ("idli", "idlis", "इडली", "ఇడ్లీ", "ఇడ్లీలు")),
    Food("Dosa", "piece", 170, 4, ("dosa", "dosas", "डोसा", "దోశ", "దోసె", "దోశలు")),
    Food("Sambar", "bowl", 130, 6, ("sambar", "सांभर", "सांबर", "సాంబార్")),
    Food("Poha", "plate", 250, 5, ("poha", "पोहा", "అటుకులు")),
    Food("Upma", "plate", 250, 6, ("upma", "उपमा", "ఉప్మా")),
    Food("Biryani", "plate", 500, 20, ("biryani", "बिरयानी", "బిర్యానీ")),
    Food("Samosa", "piece", 260, 4, ("samosa", "samosas", "समोसा", "समोसे", "సమోసా")),
    Food("Chicken curry", "bowl", 250, 25, ("chicken curry", "चिकन करी")),
    Food("Chicken breast", "serving (100 g)", 165, 31, ("chicken breast", "chicken", "चिकन", "చికెన్")),
    Food("Chai", "cup", 80, 2, ("chai", "tea", "चाय", "టీ", "చాయ్")),
    # Everyday / Western
    Food(
        "Egg",
        "piece",
        78,
        6,
        ("egg", "eggs", "anda", "ande", "omelette", "अंडा", "अंडे", "ऑमलेट", "గుడ్డు", "గుడ్లు", "ఆమ్లెట్"),
    ),
    Food("Toast", "slice", 80, 3, ("toast", "toasts", "bread", "टोस्ट", "ब्रेड", "టోస్ట్", "బ్రెడ్")),
    Food("Peanut butter", "tablespoon", 95, 4, ("peanut butter",)),
    Food("Oats", "bowl", 150, 5, ("oats", "oatmeal", "porridge", "ओट्स", "ఓట్స్")),
    Food("Milk", "glass", 150, 8, ("milk", "doodh", "दूध", "పాలు")),
    Food("Coffee", "cup", 60, 2, ("coffee", "कॉफी", "कॉफ़ी", "కాఫీ")),
    Food("Banana", "piece", 105, 1.3, ("banana", "bananas", "kela", "केला", "केले", "అరటిపండు", "అరటిపండ్లు")),
    Food("Apple", "piece", 95, 0.5, ("apple", "apples", "seb", "सेब", "ఆపిల్")),
    Food("Almonds", "handful (10)", 70, 2.6, ("almonds", "badam", "बादाम", "బాదం")),
    Food("Salad", "plate", 80, 3, ("salad", "सलाद", "సలాడ్")),
    Food("Protein shake", "scoop", 120, 24, ("protein shake", "whey", "shake")),
    Food("Pizza", "slice", 285, 12, ("pizza", "पिज्जा", "पिज़्ज़ा", "పిజ్జా")),
    Food("Burger", "piece", 350, 17, ("burger", "बर्गर", "బర్గర్")),
]
