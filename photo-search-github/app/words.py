"""Word forms for search. Works for Ukrainian and English at the same time, whatever language is chosen."""

import functools
import re

WORD = re.compile(r"[^\W_]+(?:['’ʼ][^\W_]+)*")
STOP = set(
    "і й та а але або у в на з із зі до від для по за під над при про що як це цей ця ці той та те є не ні чи де коли хто мій моя мої моє біля о об "
    "a an the and or of in on at to for with by from is are was were be this that these those it its my his her their our your where when who what".split()
)

IRREGULAR = {
    "people": "person", "children": "child", "men": "man", "women": "woman", "feet": "foot", "teeth": "tooth",
    "mice": "mouse", "geese": "goose", "leaves": "leaf", "knives": "knife", "wolves": "wolf", "shelves": "shelf",
    "loaves": "loaf", "wives": "wife", "lives": "life", "ran": "run", "ate": "eat", "eaten": "eat", "sat": "sit",
    "stood": "stand", "swam": "swim", "slept": "sleep", "held": "hold", "wore": "wear", "drove": "drive", "rode": "ride",
}  # fmt: skip
UNCHANGED = set("news lens bus gas christmas always perhaps during king ring wing spring string thing morning evening ceiling hundred".split())
VOWEL = re.compile("[aeiouy]")


def english(w):
    """The word and its possible base forms. Extra forms that are not real words do no harm: nothing matches them."""
    o = {w}
    if w in IRREGULAR:
        o.add(IRREGULAR[w])
    if w in UNCHANGED or len(w) < 4 or not w.isascii():
        return o
    if w.endswith("'s"):
        return o | english(w[:-2])
    if w.endswith("ies") and len(w) > 4:
        o |= {w[:-3] + "y", w[:-1]}
    elif w.endswith("es") and w[:-2].endswith(("s", "x", "z", "ch", "sh", "o")):
        o |= {w[:-2], w[:-1]}
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")):
        o.add(w[:-1])
    for end in ("ing", "ed"):
        base = w[: -len(end)]
        if not w.endswith(end) or len(base) < 3 or not VOWEL.search(base):
            continue
        if base[-1] == base[-2] and base[-1] not in "lsz":
            o.add(base[:-1])  # running -> run
        else:
            o |= {base, base + "e"}  # walking -> walk, smiling -> smile
            if base[-1] == base[-2]:
                o.add(base[:-1])  # travelling -> travel
            if end == "ed" and base.endswith("i"):
                o.add(base[:-1] + "y")  # carried -> carry
    return o


@functools.lru_cache(None)
def _morph():
    import pymorphy3

    return pymorphy3.MorphAnalyzer(lang="uk")


@functools.lru_cache(200000)
def lemmas(w):
    if re.search("[а-яіїєґ]", w):
        return frozenset([w] + [p.normal_form for p in _morph().parse(w)])
    return frozenset(english(w))


def words(s):
    return [w.replace("’", "'").replace("ʼ", "'") for w in WORD.findall((s or "").lower())]


# Words that find each other.
GROUPS = [
    set(g.split())
    for g in [
        "квітка квіти квіт квітник букет",
        "кіт кішка котик кошеня котеня",
        "собака пес песик цуценя щеня",
        "дитина діти малюк немовля",
        "автомобіль машина авто",
        "скріншот скрін знімок",
        "їжа страва",
        "фото фотографія світлина",
        "телефон смартфон",
        "будинок дім будівля",
        "малюнок рисунок",
        "хлопець хлопчик",
        "дівчина дівчинка",
        "flower blossom bouquet",
        "cat kitten kitty",
        "dog puppy",
        "child kid baby toddler",
        "car automobile vehicle",
        "screenshot screengrab",
        "food meal dish",
        "photo photograph picture",
        "phone smartphone cellphone",
        "house home building",
        "drawing sketch illustration",
        "bicycle bike",
        "sea ocean",
    ]
]


def query_lemmas(w):
    o = set(lemmas(w))
    for g in GROUPS:
        if o & g:
            o |= g
    return o
