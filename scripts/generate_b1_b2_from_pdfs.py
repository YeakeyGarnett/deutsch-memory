#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

from PyPDF2 import PdfReader


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PROJECT_ROOT / "source"

ASPEKTE_ENTRY_END_RE = re.compile(r"\d+/(?:M\d+(?:/\d+[a-z]?)?|A(?:/\d+[a-z]?)?|P|Gr)\s*$")
ASPEKTE_MODULE_RE = re.compile(r"\d+/(?:M\d+(?:/\d+[a-z]?)?|A(?:/\d+[a-z]?)?|P|Gr)\s*$")
REFLEXIVE_RE = re.compile(r"^(.+?)\s*\(sich\)(?:\s|$)", re.IGNORECASE)
ARTICLE_RE = re.compile(r"^(der|die|das)\s+", re.IGNORECASE)
DUAL_ARTICLE_RE = re.compile(r"^(?:der/die|die/der|der/das|das/der|die/das|das/die)\s+(.+)$", re.IGNORECASE)
ARTICLE_FROM_RAW_RE = re.compile(
    r",\s*((?:d\s*e\s*r|d\s*i\s*e|d\s*a\s*s)(?:\s*/\s*(?:d\s*e\s*r|d\s*i\s*e|d\s*a\s*s))?)\b",
    re.IGNORECASE,
)
HAS_GERMAN_RE = re.compile(r"[A-Za-zÄÖÜäöüß]")
ARTICLE_VARIANTS = {
    "der",
    "die",
    "das",
    "der/die",
    "die/der",
    "der/das",
    "das/der",
    "die/das",
    "das/die",
}

PREPOSITIONS = {
    "ab",
    "an",
    "angesichts",
    "anstatt",
    "anstelle",
    "auf",
    "aufgrund",
    "außer",
    "außerhalb",
    "bei",
    "bis",
    "durch",
    "entlang",
    "für",
    "gegen",
    "gegenüber",
    "hinter",
    "hinsichtlich",
    "in",
    "innerhalb",
    "mit",
    "nach",
    "neben",
    "ohne",
    "pro",
    "seit",
    "seitens",
    "trotz",
    "über",
    "um",
    "unter",
    "unterhalb",
    "von",
    "vor",
    "während",
    "wegen",
    "zu",
    "zwischen",
}

FUNCTION_PHRASES = {
    "als ob",
    "nach wie vor",
    "vor allem",
    "zu Ende",
}

EXAMPLE_DE_OVERRIDES = {
    "absehen": "Im Alltag muss man oft von etwas absehen.",
    "angeben": "Im Formular muss man seine Adresse angeben.",
    "an": "Das Bild hängt an der Wand.",
    "auf": "Das Buch liegt auf dem Tisch.",
    "aus": "Ich komme aus Berlin.",
    "bei": "Ich bin heute bei meiner Freundin.",
    "für": "Das Geschenk ist für dich.",
    "gegen": "Das Medikament hilft gegen die Schmerzen.",
    "in": "Wir wohnen in einer kleinen Stadt.",
    "mit": "Ich fahre mit dem Bus zur Arbeit.",
    "nach": "Morgen fahre ich nach Hamburg.",
    "ohne": "Ohne Wasser kann man nicht leben.",
    "über": "Wir sprechen heute über die Prüfung.",
    "um": "Um acht Uhr beginnt der Kurs.",
    "unter": "Die Katze schläft unter dem Tisch.",
    "von": "Ich habe die Nachricht von meiner Schwester bekommen.",
    "vor": "Vor dem Haus steht ein Fahrrad.",
    "zu": "Ich gehe jetzt zu meiner Oma.",
    "zwischen": "Zwischen den Häusern ist ein kleiner Garten.",
    "als ob": "Er tut so, als ob er alles schon wüsste.",
    "an sich": "An sich ist die Idee gut.",
    "angewiesen sein": "Viele Menschen sind auf öffentliche Verkehrsmittel angewiesen.",
    "sich amüsieren": "Wir haben uns auf der Feier sehr amüsiert.",
    "zwischendurch": "Ich trinke zwischendurch immer wieder Wasser.",
}

LOWERCASE_STOP_STARTS = {
    "hat",
    "haben",
    "habe",
    "hast",
    "hatte",
    "hatten",
    "ist",
    "sind",
    "bin",
    "bist",
    "seid",
    "war",
    "waren",
    "wird",
    "wurde",
    "wurden",
    "würde",
    "würden",
    "kann",
    "können",
    "konnte",
    "konnten",
    "muss",
    "müssen",
    "musste",
    "mussten",
    "soll",
    "sollen",
    "sollte",
    "sollten",
    "darf",
    "dürfen",
    "durfte",
    "durften",
    "will",
    "wollen",
    "wollte",
    "wollten",
    "schrieb",
    "sprach",
    "sprachst",
    "sagte",
    "sagten",
    "fing",
    "nahm",
    "kam",
    "gab",
    "hob",
    "hing",
    "lief",
    "trat",
    "stand",
    "zog",
    "rief",
    "bog",
    "wusch",
    "fuhr",
    "fiel",
    "hielt",
    "sah",
    "ließ",
    "bot",
    "ging",
    "zeigt",
    "zeigte",
}

CAPITALIZED_STOP_HEADS = {
    "Ich",
    "Du",
    "Er",
    "Sie",
    "Wir",
    "Es",
    "Ihr",
    "Heute",
    "Morgen",
    "Bitte",
    "Nein",
    "Ja",
    "Dort",
    "Dann",
    "Jetzt",
    "Lasst",
    "Setzen",
    "Ali",
    "Mario",
    "Carola",
    "Gregor",
    "Oleg",
    "Natascha",
}

B1_SENTENCE_STARTERS = {
    "Der",
    "Die",
    "Das",
    "Ein",
    "Eine",
    "Ich",
    "Du",
    "Er",
    "Sie",
    "Wir",
    "Es",
    "Bitte",
    "Wo",
    "Wie",
    "Was",
    "Wann",
    "Warum",
    "Wieso",
    "Heute",
    "Morgen",
    "Mein",
    "Meine",
    "Meine",
    "Unser",
    "Unsere",
    "Darf",
    "Hast",
    "Haben",
    "Hat",
    "Brauchen",
    "Gibt",
    "Setzen",
    "Lassen",
    "Kommen",
    "Nehmen",
    "Bring",
    "Bringen",
    "Füllen",
    "Machen",
    "Mach",
    "Holen",
    "Holt",
}

ASPEKTE_B2_MERGES = {
    "Arbeitsklima, das (Sg.)": "Arbeitsklima, das (Sg.)",
    "angebot en": "angeboten",
    "manche Irrtümer": "manche Irrtümer",
}

ASPEKTE_B2_ARTICLE_OVERRIDES = {
    "Bedarf": "der",
    "Umgang": "der",
    "Wut": "die",
}

ASPEKTE_B2_HEAD_OVERRIDES = {
    "abgesehen": "absehen",
}

ZH_OVERRIDES = {
    "absehen": "放弃",
    "angeben": "填写",
}

EXAMPLE_ZH_OVERRIDES = {
    "absehen|||Im Alltag muss man oft von etwas absehen.": "在日常生活中，人们常常不得不放弃某些事。",
    "angeben|||Im Formular muss man seine Adresse angeben.": "在表格里要填写自己的地址。",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从 B1/B2 PDF 生成 deutsch-memory 词库。")
    parser.add_argument("--level", choices=["B1", "B2"], required=True, help="要生成的等级")
    parser.add_argument("--input", type=Path, help="输入 PDF 路径")
    parser.add_argument("--js-out", type=Path, help="输出 JS 路径")
    parser.add_argument("--json-out", type=Path, help="输出审计 JSON 路径")
    parser.add_argument("--skipped-out", type=Path, help="输出跳过 JSON 路径")
    parser.add_argument("--cache-out", type=Path, help="输出翻译缓存 JSON 路径")
    parser.add_argument("--no-translate", action="store_true", help="只提取词条，不翻译中文")
    parser.add_argument("--batch-size", type=int, default=40, help="每批翻译词数")
    parser.add_argument("--sleep", type=float, default=0.15, help="批间等待秒数")
    return parser.parse_args()


def resolve_defaults(args: argparse.Namespace) -> dict[str, Path]:
    level = args.level.lower()
    if level == "b1":
        return {
            "input": args.input or Path("/Users/ruirui/Downloads/Goethe-Zertifikat_B1_Wortliste.pdf"),
            "js_out": args.js_out or PROJECT_ROOT / "words-b1.js",
            "json_out": args.json_out or SOURCE_ROOT / "goethe-b1-extracted.json",
            "skipped_out": args.skipped_out or SOURCE_ROOT / "goethe-b1-skipped.json",
            "cache_out": args.cache_out or SOURCE_ROOT / "goethe-b1-translation-cache.json",
        }
    return {
        "input": args.input or Path("/Users/ruirui/Downloads/aspekte-neu-b2-lb-wortliste.pdf"),
        "js_out": args.js_out or PROJECT_ROOT / "words-b2.js",
        "json_out": args.json_out or SOURCE_ROOT / "aspekte-neu-b2-extracted.json",
        "skipped_out": args.skipped_out or SOURCE_ROOT / "aspekte-neu-b2-skipped.json",
        "cache_out": args.cache_out or SOURCE_ROOT / "aspekte-neu-b2-translation-cache.json",
    }


def load_translation_cache(cache_path: Path) -> dict[str, str]:
    if not cache_path.exists():
        return {}
    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def translate_batch(words: list[str]) -> list[str]:
    query = urllib.parse.quote("\n".join(words), safe="")
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=de&tl=zh-CN&dt=t&q={query}"
    )
    output = subprocess.check_output(["curl", "--http1.1", "-L", url], text=True)
    payload = json.loads(output)
    joined = "".join(part[0] for part in payload[0] if part and part[0])
    translations = joined.splitlines()
    if len(translations) != len(words):
        raise RuntimeError(f"翻译结果数量不匹配，期望 {len(words)}，实际 {len(translations)}")
    return translations


def simplify_translation(text: str, pos: str) -> str:
    value = re.sub(r"\s+", " ", text).strip()
    value = re.split(r"[；;、,，/（(]", value, maxsplit=1)[0].strip()
    value = value.rstrip("。；;，, ")
    if pos == "n" and value.startswith("该") and len(value) > 1:
        value = value[1:]
    if pos == "n" and value.endswith("的") and len(value) > 1:
        value = value[:-1]
    return value or text.strip()


def attach_translations(
    items: list[dict[str, str]],
    cache_path: Path,
    batch_size: int,
    sleep_seconds: float,
) -> None:
    cache = load_translation_cache(cache_path)
    for de_word, zh_text in ZH_OVERRIDES.items():
        cache[de_word] = zh_text
    missing = [item["de"] for item in items if item["de"] not in cache]
    total_batches = (len(missing) + batch_size - 1) // batch_size if missing else 0

    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        batch_no = start // batch_size + 1
        print(
            f"translating batch {batch_no}/{total_batches} ({start + 1}-{start + len(batch)} / {len(missing)})",
            flush=True,
        )
        translated = translate_batch(batch)
        batch_pos = {item["de"]: item["pos"] for item in items if item["de"] in batch}
        for de_word, zh_text in zip(batch, translated):
            cache[de_word] = simplify_translation(zh_text, batch_pos.get(de_word, "adj"))
        save_json(cache_path, cache)
        time.sleep(sleep_seconds)

    for item in items:
        item["zh"] = simplify_translation(cache.get(item["de"], ""), item["pos"])


def extract_meaningful_hints(raw: str) -> list[str]:
    hints: list[str] = []
    for segment in re.findall(r"\(([^()]*)\)", raw):
        hint = re.sub(r"\s+", " ", segment).strip()
        if not hint:
            continue
        lower_hint = hint.lower()
        if lower_hint in {"sg.", "pl.", "plural", "d", "a", "ch"}:
            continue
        if " + " in lower_hint:
            continue
        if re.fullmatch(r"[a-z, ]+:", lower_hint):
            continue
        hints.append(hint)
    return hints


def is_full_sentence(text: str) -> bool:
    return bool(re.search(r"[.!?]", text))


def normalize_sentence(text: str) -> str:
    sentence = re.sub(r"\s+", " ", text).strip()
    sentence = sentence.replace("…", "...")
    sentence = sentence.strip(' "\'')
    if not sentence:
        return ""
    sentence = sentence[0].upper() + sentence[1:]
    if sentence[-1] not in ".!?":
        sentence += "."
    return sentence


CASE_ONLY_HINT_RE = re.compile(r"^[A-Za-zÄÖÜäöüß./-]+\s*\+\s*[ADG]\.?$", re.IGNORECASE)
PREP_PHRASE_RE = re.compile(r"^(?:im|in|am|an|auf|unter|vor|nach|bei|mit|ohne|für|aus|zu|vom|von|über|um)\b", re.IGNORECASE)
DETERMINER_PHRASE_RE = re.compile(
    r"^(?:der|die|das|dem|den|des|ein|eine|einen|einem|einer|kein|keine|keinen|keinem|"
    r"mein|meine|dein|deine|sein|seine|ihr|ihre|unser|unsere|dieser|diese|dieses|"
    r"jeder|jede|jedes|solche|solcher|solches)\b",
    re.IGNORECASE,
)
COMMON_INFINITIVE_RE = re.compile(
    r"(?:en|ern|eln|ieren|sein|haben|werden|kommen|gehen|machen|geben|sehen|finden|"
    r"nehmen|leisten|tragen|versetzen|sagen|stehen|erregen|schieben)$",
    re.IGNORECASE,
)


def strip_article_prefix(text: str) -> str:
    return re.sub(
        r"^(?:der/die|die/der|der/das|das/der|die/das|das/die|der|die|das)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()


def normalize_hint_for_example(hint: str, *, allow_sich: bool = False) -> str:
    hint = re.sub(r"\s+", " ", hint).strip(" ,;:")
    hint = hint.replace("jmd./etw.", "jemanden oder etwas")
    hint = hint.replace("jmd./jmdm.", "jemandem")
    hint = hint.replace("jmd./jmdn.", "jemanden")
    hint = hint.replace("jmdm.", "jemandem")
    hint = hint.replace("jmdn.", "jemanden")
    hint = hint.replace("jmd.", "jemanden")
    hint = hint.replace("etw.", "etwas")
    hint = hint.replace("etwa s", "etwas")
    hint = re.sub(r"\s*/\s*", " / ", hint)
    hint = re.sub(r"\s+", " ", hint).strip()
    lower_hint = hint.lower()
    if lower_hint in {"sg.", "sg .", "pl.", "plural", "ohne artikel"}:
        return ""
    if not allow_sich and lower_hint == "sich":
        return ""
    if CASE_ONLY_HINT_RE.fullmatch(hint):
        return ""
    return hint


def choose_primary_hint(hint: str) -> str:
    if " / " in hint:
        return hint.split(" / ", 1)[0].strip()
    return hint


def looks_plural_subject(text: str) -> bool:
    words = strip_article_prefix(text).split()
    if not words:
        return False
    first = words[0]
    return bool(re.search(r"(en|e|er|n|s)$", first))


def is_plural_item(item: dict[str, str]) -> bool:
    raw = item["raw"].lower()
    if "(pl.)" in raw or "(plural)" in raw:
        return True
    return looks_plural_subject(item["de"])


def looks_like_infinitive_phrase(hint: str) -> bool:
    if hint.startswith("sich "):
        return True
    last_token = hint.rstrip(".!?").split()[-1].lower()
    return bool(COMMON_INFINITIVE_RE.search(last_token))


def looks_like_verb_infinitive(de_word: str) -> bool:
    word = strip_article_prefix(de_word).lower()
    if word.startswith("sich "):
        word = word[5:].strip()
    return bool(re.search(r"(?:en|ern|eln|ieren|sein|haben|werden|tun)$", word))


def hint_contains_headword(hint: str, de_word: str) -> bool:
    word = strip_article_prefix(de_word).lower()
    if word.startswith("sich "):
        word = word[5:].strip()
    return bool(re.search(rf"\b{re.escape(word)}\b", hint.lower()))


def noun_default_example(item: dict[str, str]) -> str:
    de_word = item["de"]
    if DUAL_ARTICLE_RE.match(de_word):
        return normalize_sentence(f'Der Begriff "{strip_article_prefix(de_word)}" ist in diesem Zusammenhang wichtig')
    if ARTICLE_RE.match(de_word):
        verb = "spielen" if is_plural_item(item) else "spielt"
        return normalize_sentence(f"{de_word} {verb} in diesem Zusammenhang eine wichtige Rolle")
    return normalize_sentence(f'Der Begriff "{strip_article_prefix(de_word)}" ist in diesem Zusammenhang wichtig')


def looks_plural_noun(de_word: str) -> bool:
    return bool(re.search(r"(en|e|er|n|s)$", de_word) and not ARTICLE_RE.match(de_word))


def generate_noun_example(item: dict[str, str], hint: str) -> str:
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    hint = normalize_hint_for_example(choose_primary_hint(hint))
    if hint:
        if looks_like_infinitive_phrase(hint):
            return normalize_sentence(f"Man kann {hint}")
        if PREP_PHRASE_RE.match(hint):
            return noun_default_example(item)
        phrase = hint[0].upper() + hint[1:]
        if DETERMINER_PHRASE_RE.match(phrase) or " " in phrase:
            verb = "spielen" if is_plural_item(item) else "spielt"
            return normalize_sentence(f"{phrase} {verb} dabei eine wichtige Rolle")
    return noun_default_example(item)


def generate_verb_example(item: dict[str, str], hint: str) -> str:
    de_word = item["de"]
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    hint = normalize_hint_for_example(choose_primary_hint(hint), allow_sich=True)
    if hint:
        if hint.lower() == "sich":
            hint = ""
        elif hint:
            if DETERMINER_PHRASE_RE.match(hint) and not hint_contains_headword(hint, de_word):
                phrase = hint[0].upper() + hint[1:]
                return normalize_sentence(f"{phrase} ist oft hilfreich")
            return normalize_sentence(f"Man kann {hint}")
    if de_word.startswith("sich "):
        return normalize_sentence(f"{de_word.capitalize()} kann im Alltag wichtig sein")
    return normalize_sentence(f"Im Alltag muss man oft {de_word}")


def generate_adjective_example(item: dict[str, str], hint: str) -> str:
    de_word = item["de"]
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    if hint:
        if re.match(r"^(ein|eine|einen|einem|einer|kein|keine|keinen|der|die|das)\b", hint, re.IGNORECASE):
            return normalize_sentence(f"Das ist {hint}")
        return normalize_sentence(f"Die Situation wirkt {de_word}")
    return normalize_sentence(f"Die Situation ist {de_word}")


def generate_misc_example(item: dict[str, str]) -> str:
    de_word = item["de"]
    if item["pos"] == "prep":
        return normalize_sentence(f'Man benutzt "{de_word}" oft in einem Satz')
    if item["pos"] == "adv":
        return normalize_sentence(f'Im Alltag hört man "{de_word}" oft')
    if item["pos"] == "phr":
        return normalize_sentence(f'Im Alltag sagt man oft "{de_word}"')
    return normalize_sentence(f'Wir benutzen "{de_word}" oft im Alltag')


def generate_example_de(item: dict[str, str]) -> str:
    de_word = item["de"]
    if de_word in EXAMPLE_DE_OVERRIDES:
        return EXAMPLE_DE_OVERRIDES[de_word]

    hints = extract_meaningful_hints(item["raw"])
    full_sentence_hint = next((hint for hint in hints if is_full_sentence(hint)), "")
    phrase_hint = next((hint for hint in hints if not is_full_sentence(hint)), "")

    if item["pos"] == "n":
        return generate_noun_example(item, full_sentence_hint or phrase_hint)
    if item["pos"] == "v":
        return generate_verb_example(item, full_sentence_hint or phrase_hint)
    if item["pos"] == "adj":
        return generate_adjective_example(item, full_sentence_hint or phrase_hint)
    return generate_misc_example(item)


def build_example_cache_key(item: dict[str, str]) -> str:
    return f'{item["de"]}|||{item["example_de"]}'


def attach_examples(
    items: list[dict[str, str]],
    cache_path: Path,
    batch_size: int,
    sleep_seconds: float,
) -> None:
    cache = load_translation_cache(cache_path)

    for item in items:
        item["example_de"] = generate_example_de(item)
        override = EXAMPLE_ZH_OVERRIDES.get(build_example_cache_key(item))
        if override:
            cache[build_example_cache_key(item)] = override

    missing = [item for item in items if build_example_cache_key(item) not in cache]
    total_batches = (len(missing) + batch_size - 1) // batch_size if missing else 0

    for start in range(0, len(missing), batch_size):
        batch_items = missing[start : start + batch_size]
        batch_sentences = [item["example_de"] for item in batch_items]
        batch_no = start // batch_size + 1
        print(
            f"translating examples {batch_no}/{total_batches} ({start + 1}-{start + len(batch_items)} / {len(missing)})",
            flush=True,
        )
        translated = translate_batch(batch_sentences)
        for item, zh_text in zip(batch_items, translated):
            cache[build_example_cache_key(item)] = re.sub(r"\s+", " ", zh_text).strip()
        save_json(cache_path, cache)
        time.sleep(sleep_seconds)

    for item in items:
        item["example_zh"] = cache.get(build_example_cache_key(item), "")


def to_js_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_js(items: list[dict[str, str]], js_path: Path, array_name: str, comment: str) -> None:
    lines = [f"const {array_name} = [", f"  // {comment}"]
    for item in items:
        parts = [
            f"de:{to_js_string(item['de'])}",
            f"zh:{to_js_string(item['zh'])}",
            f"pos:{to_js_string(item['pos'])}",
        ]
        if item.get("example_de"):
            parts.append(f"example_de:{to_js_string(item['example_de'])}")
        if item.get("example_zh"):
            parts.append(f"example_zh:{to_js_string(item['example_zh'])}")
        lines.append(f"  {{{','.join(parts)}}},")
    lines.append("];")
    js_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def normalize_space(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = text.replace("\u00ad", "")
    text = text.replace("¡", " ! ")
    text = text.replace("“", '"')
    text = text.replace("”", '"')
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def guess_pos(head: str, raw: str) -> str:
    lowered = head.lower()
    if ARTICLE_RE.match(head):
        return "n"
    if head and head[0].isupper():
        return "n"
    if lowered in PREPOSITIONS:
        return "prep"
    if lowered in FUNCTION_PHRASES:
        return "phr"
    if lowered.startswith("sich "):
        return "v"
    if re.search(r",\s*[^,]+,\s*[^,]+,\s*(?:hat|ist)\s", raw):
        return "v"
    if re.search(r"(ieren|eln|ern|en)$", lowered):
        return "v"
    if " " in lowered:
        return "phr"
    return "adj"


def normalize_article_variants(head: str) -> str:
    dual_article_match = DUAL_ARTICLE_RE.match(head)
    if dual_article_match:
        head = dual_article_match.group(1).strip()
    return re.sub(r"\s+", " ", head).strip()


def restore_aspekte_head_override(head: str) -> str:
    return ASPEKTE_B2_HEAD_OVERRIDES.get(head, head)


def extract_article_from_raw(raw: str) -> str | None:
    match = ARTICLE_FROM_RAW_RE.search(raw)
    if not match:
        return None
    article = re.sub(r"\s+", "", match.group(1).lower())
    if article not in ARTICLE_VARIANTS:
        return None
    return article


def restore_aspekte_noun_article(head: str, raw: str, pos: str) -> str:
    if pos != "n":
        return head
    if ARTICLE_RE.match(head) or DUAL_ARTICLE_RE.match(head):
        return head
    if head in ASPEKTE_B2_ARTICLE_OVERRIDES:
        return f"{ASPEKTE_B2_ARTICLE_OVERRIDES[head]} {head}"
    article = extract_article_from_raw(raw)
    if not article:
        return head
    return f"{article} {head}"


def read_aspekte_b2_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        text = text.replace("\xa0", " ")
        text = text.replace("\u00ad", "")
        text = text.replace("Alphabetische Wortliste", "")
        text = text.replace("Alphabetische W ortliste", "")
        text = text.replace("Aspekte neu B2", "")
        text = re.sub(r"Seite\s+\d+", "", text)
        pages.append(text)
    full_text = "\n".join(pages)
    for source, target in ASPEKTE_B2_MERGES.items():
        full_text = full_text.replace(source, target)
    return full_text


def extract_aspekte_entries(text: str) -> list[str]:
    entries: list[str] = []
    buffer: list[str] = []
    for raw_line in text.splitlines():
        line = normalize_space(raw_line)
        if not line:
            continue
        buffer.append(line)
        joined = " ".join(buffer).strip()
        if ASPEKTE_ENTRY_END_RE.search(joined):
            entries.append(joined)
            buffer = []
    return entries


def extract_aspekte_head(raw_body: str) -> str:
    reflexive_match = REFLEXIVE_RE.match(raw_body)
    if reflexive_match:
        return f"sich {reflexive_match.group(1).strip()}"

    head = raw_body
    for separator in [",", "("]:
        if separator in head:
            head = head.split(separator, 1)[0].strip()
    head = head.strip(" -–,;:")
    head = head.replace(" / ", "/")
    head = re.sub(r"\s*/\s*in$", "", head)
    head = re.sub(r"\s+", " ", head).strip()
    return normalize_article_variants(head)


def is_valid_aspekte_head(head: str) -> bool:
    if not head or not HAS_GERMAN_RE.search(head):
        return False
    if re.search(r"\d", head):
        return False
    if any(marker in head for marker in ["[", "]", "{", "}", "<", ">", "||"]):
        return False
    if head.endswith("-"):
        return False
    return True


def dedupe_aspekte_entries(entries: list[str]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    items: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    seen: set[str] = set()

    for entry in entries:
        raw_body = ASPEKTE_MODULE_RE.sub("", entry).strip()
        raw_body = normalize_space(raw_body)
        head = extract_aspekte_head(raw_body)
        head = restore_aspekte_head_override(head)
        if not is_valid_aspekte_head(head):
            skipped.append({"raw": entry, "reason": "invalid_head", "head": head})
            continue

        pos = guess_pos(head, raw_body)
        head = restore_aspekte_noun_article(head, raw_body, pos)
        key = head.lower()
        if key in seen:
            skipped.append({"raw": entry, "reason": "duplicate_head", "head": head})
            continue

        seen.add(key)
        items.append({"de": head, "pos": pos, "raw": entry})

    return items, skipped


def find_b1_start_page(reader: PdfReader) -> int:
    for idx, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if "2 Alphabetischer Wortschatz" in text:
            return idx
    return 8


def clean_b1_line(raw_line: str) -> str:
    line = normalize_space(raw_line)
    line = re.sub(r"^\d+\s+", "", line)
    line = re.sub(r"^(?:ZERTIFIKAT B1|WORTLISTE|WORTSCHATZ)\s*", "", line, flags=re.IGNORECASE)
    line = re.sub(r"^VS_03", "", line)
    line = line.replace("2 Alphabetischer Wortschatz", "")
    line = re.sub(r"^\d+\s*(?:WORTLISTE|WORTSCHATZ)?\s*", "", line)
    line = re.sub(r"^VS_03", "", line)
    return line.strip()


def split_b1_compound_line(line: str) -> list[str]:
    expanded = re.sub(
        r"(,\s*-[A-Za-zÄÖÜäöüß/]+)(?=(?:der|die|das)\s+[A-ZÄÖÜ])",
        r"\1\n",
        line,
    )
    return [segment.strip() for segment in expanded.splitlines() if segment.strip()]


def strip_b1_example_tail(line: str) -> str:
    if not line:
        return ""
    if re.match(r"^[.!?]", line):
        return ""
    line = re.split(r"(?<!^)\d+\.\s+[A-ZÄÖÜ]", line, maxsplit=1)[0].strip()
    line = re.split(
        r"(?<=[a-zäöüß\)])(?=(?:Der|Die|Das|Ein|Eine|Ich|Du|Er|Sie|Wir|Es|Bitte|Wo|Wie|Was|Wann|Warum|Wieso|Mein|Meine|Unser|Unsere|Darf|Hast|Haben|Hat|Brauchen|Gibt|Setzen|Lassen|Kommen|Nehmen|Bring|Bringen|Füllen|Machen|Mach|Holen|Holt)\b)",
        line,
        maxsplit=1,
    )[0].strip()
    return line


def is_b1_example_line(line: str) -> bool:
    if not line:
        return False
    if line == "Achtung!":
        return False
    first = line.split()[0]
    if "," in line and first.lower() in LOWERCASE_STOP_STARTS:
        return False
    if re.match(r"^[.!?]", line):
        return True
    if line.endswith("?"):
        return True
    if line.endswith("!") and not line.endswith(" !") and " ! " not in line and line != "Achtung!":
        return True
    if re.match(r"^\d+\.", line):
        return True
    if first in B1_SENTENCE_STARTERS and "," not in line and not line.endswith(":"):
        return True
    return False


def normalize_b1_head(head: str, raw_line: str) -> str:
    head = head.strip(" -–,;:.!?")
    head = re.sub(r"\s+", " ", head).strip()
    if not head:
        return ""

    if head.startswith("(") and ")" in head:
        inner, rest = head.split(")", 1)
        if "sich" in inner.lower():
            head = rest.strip()
    if head.startswith("sich "):
        head = head
    head = head.replace(" / ", "/")

    if ARTICLE_RE.match(head):
        article, rest = head.split(" ", 1)
        if "/" in rest:
            rest = rest.split("/", 1)[0].strip()
        head = f"{article} {rest}"
    elif re.search(r",\s*(?:der|die|das)/(?:der|die|das)\b", raw_line):
        base = re.sub(r"/in$", "", head)
        if "der/die" in raw_line:
            head = f"der {base}"
        elif "die/der" in raw_line:
            head = f"die {base}"
    elif "/in" in head:
        head = re.sub(r"/in$", "", head)
    elif "/" in head and " " not in head:
        head = head.split("/", 1)[0].strip()

    return normalize_article_variants(head)


def extract_b1_head(line: str) -> str:
    if not line:
        return ""
    if line.startswith(("!", "-", "?", ".")):
        return ""
    if line in {"WORTLISTE", "WORTSCHATZ"}:
        return ""
    if re.fullmatch(r"[A-ZÄÖÜ]", line):
        return ""
    if line.startswith(("D:", "A:", "CH:", "Deutschland", "Österreich", "Schweiz")):
        return ""
    head = line.split(" ! ", 1)[0].strip()
    if re.search(r"\s\d+\.", head):
        head = re.split(r"\s\d+\.", head, maxsplit=1)[0].strip()
    if "," in head:
        head = head.split(",", 1)[0].strip()
    elif " (" in head:
        head = head.split(" (", 1)[0].strip()
    return normalize_b1_head(head, line)


def is_valid_b1_head(head: str, raw_line: str) -> bool:
    if not head or not HAS_GERMAN_RE.search(head):
        return False
    if re.search(r"\d", head):
        return False
    if re.fullmatch(r"[A-ZÄÖÜ]{1,3}\)", head):
        return False
    if any(marker in head for marker in ["@", "http", "=", "%", "…", "„", "“", "”"]):
        return False
    if head.endswith("-"):
        return False

    tokens = head.split()
    if not tokens:
        return False

    if ARTICLE_RE.match(head):
        body = tokens[1:]
        if not body or len(body) > 3:
            return False
        allowed_small = {"von", "und", "am", "im", "zu", "zur", "zum"}
        return all(token[0].isupper() or token.lower() in allowed_small for token in body)

    if head[0].isupper():
        if tokens[0] in CAPITALIZED_STOP_HEADS:
            return False
        if len(tokens) > 3:
            return False
        allowed_small = {"von", "und"}
        return all(token[0].isupper() or token.lower() in allowed_small for token in tokens[1:])

    if any(ch in raw_line for ch in ".?!") and "," not in raw_line:
        return False
    if len(tokens) == 1:
        lowered = tokens[0].lower()
        if lowered in LOWERCASE_STOP_STARTS:
            return False
        if "," in raw_line:
            return bool(re.search(r"(ieren|eln|ern|en)$", lowered))
        return True

    lowered_head = head.lower()
    if tokens[0].lower() in LOWERCASE_STOP_STARTS:
        return False
    if lowered_head in FUNCTION_PHRASES:
        return True
    if tokens[0].lower() == "sich":
        return True
    if re.search(r"(ieren|eln|ern|en)$", tokens[0].lower()):
        return True
    return False


def parse_b1(pdf_path: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    reader = PdfReader(str(pdf_path))
    start_page = find_b1_start_page(reader)
    items: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    seen: set[str] = set()

    for page in reader.pages[start_page:]:
        text = page.extract_text() or ""
        in_examples = False
        skip_alias_line = False
        for raw_line in text.splitlines():
            cleaned = clean_b1_line(raw_line)
            if not cleaned:
                continue
            for candidate in split_b1_compound_line(cleaned):
                line = strip_b1_example_tail(candidate)
                if not line:
                    continue

                if in_examples:
                    continue
                if is_b1_example_line(line):
                    in_examples = True
                    continue

                if skip_alias_line:
                    if "," not in line and len(line.split()) <= 3:
                        skip_alias_line = False
                        skipped.append({"raw": raw_line, "reason": "regional_alias"})
                        continue
                    skip_alias_line = False

                head = extract_b1_head(line)
                if not is_valid_b1_head(head, line):
                    skipped.append({"raw": raw_line, "reason": "invalid_head", "head": head})
                    if " ! " in line or re.search(r"\([A-Z, ]+\)\s*!?$", line):
                        skip_alias_line = True
                    continue

                key = head.lower()
                if key in seen:
                    skipped.append({"raw": raw_line, "reason": "duplicate_head", "head": head})
                    if " ! " in line or re.search(r"\([A-Z, ]+\)\s*!?$", line):
                        skip_alias_line = True
                    continue

                seen.add(key)
                items.append({"de": head, "pos": guess_pos(head, line), "raw": line})
                if " ! " in line or re.search(r"\([A-Z, ]+\)\s*!?$", line):
                    skip_alias_line = True

    return items, skipped


def parse_b2(pdf_path: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    text = read_aspekte_b2_text(pdf_path)
    entries = extract_aspekte_entries(text)
    return dedupe_aspekte_entries(entries)


def main() -> int:
    args = parse_args()
    paths = resolve_defaults(args)

    if args.level == "B1":
        items, skipped = parse_b1(paths["input"])
        comment = "由 scripts/generate_b1_b2_from_pdfs.py 基于 Goethe Zertifikat B1 词表生成"
        array_name = "WB1"
        example_cache_out = paths["cache_out"].with_name("goethe-b1-example-translation-cache.json")
    else:
        items, skipped = parse_b2(paths["input"])
        comment = "由 scripts/generate_b1_b2_from_pdfs.py 基于 Aspekte neu B2 词表生成"
        array_name = "WB2"
        example_cache_out = paths["cache_out"].with_name("aspekte-neu-b2-example-translation-cache.json")

    if args.no_translate:
        for item in items:
            item["zh"] = ""
            item["example_de"] = generate_example_de(item)
            item["example_zh"] = ""
    else:
        attach_translations(items, paths["cache_out"], args.batch_size, args.sleep)
        attach_examples(items, example_cache_out, args.batch_size, args.sleep)

    save_json(paths["json_out"], items)
    save_json(paths["skipped_out"], skipped)
    write_js(items, paths["js_out"], array_name, comment)

    print(f"unique items: {len(items)}")
    print(f"skipped items: {len(skipped)}")
    print(f"empty zh: {sum(1 for item in items if not item['zh'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
