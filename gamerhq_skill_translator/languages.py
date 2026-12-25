"""Languages a member can choose: the most frequent first, the others by English name.

The codes are those of the translator service (service/models.lock.json).
"""

# Discord shows at most 25 entries in one list; one is reserved for "More languages".
FREQUENT = 24

LANGUAGES = (
    # code, English name, own name
    ("en", "English", "English"),
    ("de", "German", "Deutsch"),
    ("es", "Spanish", "Español"),
    ("fr", "French", "Français"),
    ("tr", "Turkish", "Türkçe"),
    ("vi", "Vietnamese", "Tiếng Việt"),
    ("pl", "Polish", "Polski"),
    ("pt", "Portuguese", "Português"),
    ("ru", "Russian", "Русский"),
    ("it", "Italian", "Italiano"),
    ("nl", "Dutch", "Nederlands"),
    ("ar", "Arabic", "العربية"),
    ("uk", "Ukrainian", "Українська"),
    ("ro", "Romanian", "Română"),
    ("id", "Indonesian", "Bahasa Indonesia"),
    ("hi", "Hindi", "हिन्दी"),
    ("ja", "Japanese", "日本語"),
    ("ko", "Korean", "한국어"),
    ("zh", "Chinese (Simplified)", "简体中文"),
    ("sv", "Swedish", "Svenska"),
    ("cs", "Czech", "Čeština"),
    ("el", "Greek", "Ελληνικά"),
    ("hu", "Hungarian", "Magyar"),
    ("tl", "Filipino", "Filipino"),
    ("af", "Afrikaans", "Afrikaans"),
    ("sq", "Albanian", "Shqip"),
    ("eu", "Basque", "Euskara"),
    ("be", "Belarusian", "Беларуская"),
    ("bn", "Bengali", "বাংলা"),
    ("bg", "Bulgarian", "Български"),
    ("ca", "Catalan", "Català"),
    ("zh_hant", "Chinese (Traditional)", "繁體中文"),
    ("da", "Danish", "Dansk"),
    ("et", "Estonian", "Eesti"),
    ("fi", "Finnish", "Suomi"),
    ("gl", "Galician", "Galego"),
    ("gu", "Gujarati", "ગુજરાતી"),
    ("he", "Hebrew", "עברית"),
    ("is", "Icelandic", "Íslenska"),
    ("kn", "Kannada", "ಕನ್ನಡ"),
    ("lv", "Latvian", "Latviešu"),
    ("lt", "Lithuanian", "Lietuvių"),
    ("ms", "Malay", "Bahasa Melayu"),
    ("ml", "Malayalam", "മലയാളം"),
    ("mr", "Marathi", "मराठी"),
    ("nb", "Norwegian", "Norsk"),
    ("fa", "Persian", "فارسی"),
    ("sk", "Slovak", "Slovenčina"),
    ("sl", "Slovenian", "Slovenščina"),
    ("ta", "Tamil", "தமிழ்"),
    ("te", "Telugu", "తెలుగు"),
    ("th", "Thai", "ไทย"),
    ("ur", "Urdu", "اردو"),
    ("ug", "Uyghur", "ئۇيغۇرچە"),
)

CODES = frozenset(code for code, _, _ in LANGUAGES)
