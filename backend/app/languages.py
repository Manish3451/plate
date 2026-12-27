"""Every language Plate can talk in: what Earshot should listen for, which voice speaks, and the lines it says.

To add Tamil, Telugu or Kannada later:
  1. check Earshot's speech models understand and speak it (stt_language / tts_language below)
  2. copy the ENGLISH lines and translate them (Roman script reads best for Earshot's voice, like Hinglish)
  3. add the food words in that script to foods.py (the simple brain), or use the LLM brain (knows them already)
  4. add an entry to LANGUAGES. Nothing else in the app changes.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    label: str  # shown in the app
    stt_language: str  # Earshot /stt "language": steers which language the transcriber expects
    tts_language: str  # Earshot /tts "language"
    voice: str  # Earshot voice name
    lines: dict
    # Who hears and speaks: "earshot" (Earshot's GPU) or "phone" (the phone's own Google speech, free).
    # Earshot's models know only English and Hindi today, so other Indian languages use the phone for now.
    engine: str = "earshot"
    phone_lang: str = "en-IN"  # BCP-47 code for the phone's recognizer and voice


HINGLISH = {
    "open": "Namaste! {meal} mein kya khaya?",
    "meal_names": {"breakfast": "Nashte", "brunch": "Brunch", "lunch": "Lunch", "dinner": "Dinner", "snack": "Snack"},
    "meal_titles": {"breakfast": "Nashte", "brunch": "Brunch", "lunch": "Lunch", "dinner": "Dinner", "snack": "Snack"},
    "added": "Theek hai: {items}. {kcal} calories. Aur kuch?",
    "added_done": "Theek hai, {items} add kar diya. ",
    "closing": "Done! {meal} mein {kcal} calories. {left} Bye!",
    "left": "Aaj {n} calories baaki hain.",
    "over": "Aaj {n} calories zyada ho gaye.",
    "closing_empty": "Koi baat nahi. Jab khana khao, mujhe bata dena. Bye!",
    "silence": "Maaf kijiye, sunai nahi diya. Phir se boliye?",
    "no_food": "Sorry, khana samajh nahi aaya. Jaise boliye: do roti aur dal.",
    "give_up": "Abhi samajh nahi aaya. Aap type karke bhi bata sakte ho. ",
    "half": "aadha {name}",
    "greet": "Namaste! Main Plate hoon, aapka khana yaad rakhne wala AI. "
    "Mujhe bataiye kya khaya, ya photo boliye, main camera khol dungi.",
    "go_photo": "Theek hai, camera khol rahi hoon. Plate ki photo lijiye.",
    "camera": "Plate ko gol ghere mein rakhiye. Bataiye kya hai, ya click boliye.",
    "camera_ok": "Theek hai.",
    "photo_seen": "Photo mein dikh raha hai: {items}. ",
    "ask_which": "Yeh {a} hai ya {b}?",
    "ask_amount": "{name} kitna tha? Lagbhag {amount}?",
    "ask_what": "Photo mil gayi. Plate mein kya kya hai?",
    "photo_bad": "Photo mein khana saaf nahi dikha. Ek aur photo lijiye, ya bol kar bataiye.",
    "units": {"bowl": "katori", "piece": "piece", "plate": "plate", "glass": "glass", "cup": "cup"},
}

ENGLISH = {
    "open": "Hi! What did you have for {meal}?",
    "meal_names": {
        "breakfast": "breakfast",
        "brunch": "brunch",
        "lunch": "lunch",
        "dinner": "dinner",
        "snack": "your snack",
    },
    "meal_titles": {
        "breakfast": "Breakfast",
        "brunch": "Brunch",
        "lunch": "Lunch",
        "dinner": "Dinner",
        "snack": "Snack",
    },
    "added": "Got it: {items}. {kcal} calories. Anything else?",
    "added_done": "Got it, I added {items}. ",
    "closing": "Done! {meal}: {kcal} calories. {left} Bye!",
    "left": "You have {n} calories left today.",
    "over": "You're {n} calories over today.",
    "closing_empty": "No problem. Tell me when you eat. Bye!",
    "silence": "Sorry, I didn't hear that. Could you say it again?",
    "no_food": "Sorry, I didn't catch the food. Try something like: two eggs and a toast.",
    "give_up": "I couldn't get that. You can type it too. ",
    "half": "half a {name}",
    "greet": "Hi! I'm Plate, your AI food assistant. Tell me what you ate, or say photo and I'll open the camera.",
    "go_photo": "Okay, opening the camera. Take a photo of your plate.",
    "camera": "Fit your plate in the ring. Tell me what's on it, or say click.",
    "camera_ok": "Okay.",
    "photo_seen": "I can see {items}. ",
    "ask_which": "Is this {a} or {b}?",
    "ask_amount": "How much {name}? About {amount}?",
    "ask_what": "Got the photo. What's on your plate?",
    "photo_bad": "I couldn't see the food clearly. Take another photo, or just tell me.",
    "units": {"bowl": "bowl", "piece": "piece", "plate": "plate", "glass": "glass", "cup": "cup"},
}

# Telugu lines drafted 2026-12-27 by Claude, in Telugu script (the phone's Telugu voice reads it natively).
# Not yet checked by a native speaker.
TELUGU = {
    "open": "నమస్కారం! {meal} ఏం తిన్నారు?",
    "meal_names": {"breakfast": "టిఫిన్‌కి", "lunch": "మధ్యాహ్న భోజనంలో", "dinner": "రాత్రి భోజనంలో", "snack": "స్నాక్‌గా"},
    "meal_titles": {"breakfast": "టిఫిన్", "lunch": "మధ్యాహ్న భోజనం", "dinner": "రాత్రి భోజనం", "snack": "స్నాక్"},
    "added": "సరే: {items}. {kcal} కేలరీలు. ఇంకా ఏమైనా?",
    "added_done": "సరే, {items} చేర్చాను. ",
    "closing": "అయిపోయింది! {meal}: {kcal} కేలరీలు. {left} బై!",
    "left": "ఈ రోజు ఇంకా {n} కేలరీలు మిగిలి ఉన్నాయి.",
    "over": "ఈ రోజు {n} కేలరీలు ఎక్కువయ్యాయి.",
    "closing_empty": "పర్వాలేదు. తిన్నప్పుడు నాకు చెప్పండి. బై!",
    "silence": "క్షమించండి, వినిపించలేదు. మళ్ళీ చెప్పగలరా?",
    "no_food": "క్షమించండి, ఆహారం అర్థం కాలేదు. ఇలా చెప్పండి: రెండు చపాతీలు, పప్పు.",
    "give_up": "ఇప్పుడు అర్థం కాలేదు. మీరు టైప్ కూడా చేయవచ్చు. ",
    "half": "సగం {name}",
    "greet": "నమస్కారం! నేను ప్లేట్, మీ ఆహారాన్ని గుర్తుంచుకునే AI. ఏం తిన్నారో చెప్పండి, లేదా ఫోటో అనండి, కెమెరా తెరుస్తాను.",
    "go_photo": "సరే, కెమెరా తెరుస్తున్నాను. ప్లేట్ ఫోటో తీయండి.",
    "camera": "ప్లేట్‌ను వృత్తంలో ఉంచండి. అందులో ఏముందో చెప్పండి, లేదా క్లిక్ అనండి.",
    "camera_ok": "సరే.",
    "photo_seen": "ఫోటోలో కనిపిస్తోంది: {items}. ",
    "ask_which": "ఇది {a} లేదా {b}?",
    "ask_amount": "{name} ఎంత తిన్నారు? సుమారు {amount}?",
    "ask_what": "ఫోటో వచ్చింది. ప్లేట్‌లో ఏమేమి ఉన్నాయి?",
    "photo_bad": "ఫోటోలో ఆహారం సరిగ్గా కనిపించలేదు. ఇంకో ఫోటో తీయండి, లేదా చెప్పండి.",
    "units": {"bowl": "కటోరీ", "piece": "ముక్క", "plate": "ప్లేట్", "glass": "గ్లాసు", "cup": "కప్పు"},
}

LANGUAGES: dict[str, Language] = {
    # Nivedita is an Indian voice that reads both Roman Hinglish and English (Earshot speech/tts.py, Maya 2).
    "hinglish": Language("hinglish", "Hinglish", stt_language="Hindi", tts_language="hinglish", voice="Nivedita",
                         lines=HINGLISH),
    "en": Language("en", "English", stt_language="English", tts_language="en", voice="Nivedita", lines=ENGLISH),
    # Telugu: Earshot answered 500 to language="Telugu" and misheard Telugu in Hindi mode (tested 2026-12-27),
    # so the phone hears and speaks it. When Earshot learns Telugu, switch engine to "earshot".
    "te": Language("te", "తెలుగు", stt_language="", tts_language="", voice="", lines=TELUGU,
                   engine="phone", phone_lang="te-IN"),
    # "ta": Tamil, "kn": Kannada → next (see the steps at the top of this file)
}  # fmt: skip

DEFAULT = "hinglish"


def get(code: str | None) -> Language:
    return LANGUAGES.get(code or DEFAULT, LANGUAGES[DEFAULT])
