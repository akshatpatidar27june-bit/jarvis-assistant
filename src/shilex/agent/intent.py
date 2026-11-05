"""What the user's own words ask for, decided locally (no model): stop, or a screen task.

* ``is_stop``: the whole utterance is an emergency stop ("stop", "Jarvis ruk jao",
  "बस बंद करो"). Short and exact on purpose, so "stop the music" stays a media
  command and a long sentence that happens to contain "stop" never cancels work.
* ``is_screen_task``: a goal that needs several steps on the screen ("open ChatGPT
  and find my chat about Recordly", "click the second option and scroll down").
  Used only to decide whether a screen tool the model picked should become a whole
  computer_task; it never starts anything by itself.
"""

from __future__ import annotations

import re

from shilex.branding import WAKE_WORD_PATTERN

_WAKE = re.compile(WAKE_WORD_PATTERN, re.IGNORECASE)
_WORD = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)

# The stop itself, plus words that may come with it ("stop everything now please").
_STOP_CORE = {
    "stop", "cancel", "abort", "halt", "ruk", "ruko", "rukjao", "rukja", "bas", "band",
    "रुको", "रुक", "बस", "बंद", "स्टॉप", "कैंसल",
}  # fmt: skip
_STOP_EXTRA = {
    "everything", "it", "all", "now", "please", "that", "this", "right", "jao", "ja", "jaao",
    "karo", "kar", "do", "sab", "sabkuch", "kuch", "abhi", "hi", "ji", "bhai", "yaar", "ok",
    "जाओ", "करो", "कर", "दो", "सब", "अभी", "सबकुछ", "कुछ", "भी",
}  # fmt: skip
MAX_STOP_WORDS = 5

# Verbs of doing something on the screen, in English, Hinglish and Hindi.
_ACTIONS = {
    "open", "launch", "start", "click", "tap", "press", "select", "choose", "pick", "type",
    "write", "enter", "fill", "search", "find", "look", "scroll", "go", "navigate", "submit",
    "paste", "copy", "close", "switch", "read", "check", "login", "upload", "download",
    "ask", "send", "reply", "tell", "poocho", "pucho", "puchho", "puchiye", "poochho",
    "kholo", "khol", "kholke", "dabao", "dabaa", "likho", "likh", "likhke", "dhundo", "dhoondo",
    "dhundho", "search karo", "scroll karo", "chuno", "padho", "padh", "jao", "bhejo",
    "खोलो", "खोल", "दबाओ", "लिखो", "लिख", "ढूंढो", "ढूँढो", "खोजो", "पढ़ो", "चुनो", "जाओ",
    "पूछो", "भेजो",
    # English verbs as the recogniser writes them in Devanagari ("ChatGPT ओपन करो").
    "ओपन", "क्लिक", "सर्च", "टाइप", "स्क्रॉल", "सेंड", "सेलेक्ट", "फाइंड",
}  # fmt: skip
_JOINERS = {"and", "then", "after", "aur", "phir", "fir", "uske", "baad", "और", "फिर", "बाद"}
_ORDINALS = {
    "first", "second", "third", "fourth", "fifth", "last", "next", "previous", "pehla",
    "doosra", "dusra", "teesra", "tisra", "aakhri", "pehle", "पहला", "दूसरा", "तीसरा", "आखिरी",
}  # fmt: skip
# "in ChatGPT", "my old conversation": a search inside an app, not a web search.
_INSIDE_APP = {"conversation", "chat", "chats", "thread", "project", "folder", "tab", "result"}


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(_WAKE.sub(" ", text))]


def is_stop(text: str, need_name: bool = False) -> bool:
    """The whole utterance asks to stop. ``need_name``: only when addressed by name
    (music is playing, so a lyric can't stop anything)."""
    if need_name and not _WAKE.search(text):
        return False
    found = words(text)
    if not found or len(found) > MAX_STOP_WORDS:
        return False
    if not any(w in _STOP_CORE for w in found):
        return False
    return all(w in _STOP_CORE or w in _STOP_EXTRA for w in found)


def is_screen_task(text: str) -> bool:
    """Several steps on the screen, or a search inside an app."""
    found = words(text)
    if len(found) < 3 or is_stop(text):
        return False
    actions = [i for i, w in enumerate(found) if w in _ACTIONS]
    joined = any(w in _JOINERS for w in found)
    if len(actions) >= 2 and joined:
        return True
    if actions and any(w in _ORDINALS for w in found) and joined:
        return True
    # "open ChatGPT, find my conversation about X" / "ChatGPT mein purani chat dhundo"
    finds = {"find", "search", "dhundo", "dhoondo", "dhundho", "ढूंढो", "ढूँढो", "खोजो"}
    return any(w in finds for w in found) and any(w in _INSIDE_APP for w in found)
