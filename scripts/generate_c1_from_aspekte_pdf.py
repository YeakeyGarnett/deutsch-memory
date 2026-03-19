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


MERGES = {
    "7/M1/4abschneiden": "7/M1/4||abschneiden",
    "4/M1/3canheimfallen": "4/M1/3c||anheimfallen",
    "5/M3/5aufgeben": "5/M3/5||aufgeben",
    "9/M3/4ausführen": "9/M3/4||ausführen",
    "4/M2/2cbefremden": "4/M2/2c||befremden",
    "1/M4/6bder Besitzer": "1/M4/6b||der Besitzer",
    "7/M1/1abreiig": "7/M1/1a||breiig",
    "7/M4/1cdie Deutung": "7/M4/1c||die Deutung",
    "2/M1/2aeingehen": "2/M1/2a||eingehen",
    "10/M1/2bentspannen": "10/M1/2b||entspannen",
    "4/M3/2ader Erwerb": "4/M3/2a||der Erwerb",
    "1/M4/6cder Förderunterricht": "1/M4/6c||der Förderunterricht",
    "5/M1/2agefährden": "5/M1/2a||gefährden",
    "1/M3/2bdie Gesetzesflut": "1/M3/2b||die Gesetzesflut",
    "5/Pgut": "5/P||gut",
    "9/M4/2aherumstehen": "9/M4/2a||herumstehen",
    "10/Pdie Illusion": "10/P||die Illusion",
    "7/M4/5kitschig": "7/M4/5||kitschig",
    "6/M2/2ader Kredit": "6/M2/2a||der Kredit",
    "3/M2/2ader Lehrmeister": "3/M2/2a||der Lehrmeister",
    "1/Pdie Millisekunde": "1/P||die Millisekunde",
    "9/M4/5adie Nähmaschine": "9/M4/5a||die Nähmaschine",
    "8/M4/2bder Originaltext": "8/M4/2b||der Originaltext",
    "6/M2/2adas Public-Viewing": "6/M2/2a||das Public-Viewing",
    "1/M1/1bdie Rubrik": "1/M1/1b||die Rubrik",
    "5/Ader Schritt": "5/A||der Schritt",
    "5/M3/2adie Speicherung": "5/M3/2a||die Speicherung",
    "10/M1/2bstehen": "10/M1/2b||stehen",
    "2/Ptechnologieintensiv": "2/P||technologieintensiv",
    "6/M3/1bübersehen": "6/M3/1b||übersehen",
    "1/M3/2bunterscheiden": "1/M3/2b||unterscheiden",
    "6/M3/1bverkürzt": "6/M3/1b||verkürzt",
    "2/M2/1avoll": "2/M2/1a||voll",
    "10/Aweiterführen": "10/A||weiterführen",
    "1/M4/6bziehen": "1/M4/6b||ziehen",
    "1/M2/2bder Zusammenhang": "1/M2/2b||der Zusammenhang",
}

ENTRY_END_RE = re.compile(r"\d+/(?:M\d+(?:/\d+[a-z]?)?|A(?:/\d+[a-z]?)?|P|R)\s*$")
MODULE_RE = re.compile(r"\d+/(?:M\d+(?:/\d+[a-z]?)?|A(?:/\d+[a-z]?)?|P|R)\s*$")
REFLEXIVE_RE = re.compile(r"^(.+?)\s*\(sich\)(?:\s|$)", re.IGNORECASE)
ARTICLE_RE = re.compile(r"^(der|die|das)\s+", re.IGNORECASE)
DUAL_ARTICLE_RE = re.compile(r"^(?:der/die|die/der)\s+(.+)$", re.IGNORECASE)
HAS_GERMAN_RE = re.compile(r"[A-Za-zÄÖÜäöüß]")
PREFIX_NOISE_RE = re.compile(
    r"^(?:Der Wortschatz.*?wiederholt\.\s*|B1plus.*?wiederholt\.\s*)",
    re.IGNORECASE | re.DOTALL,
)

PREPOSITIONS = {
    "abseits",
    "anhand",
    "angesichts",
    "anstatt",
    "anstelle",
    "aufgrund",
    "außerhalb",
    "bezüglich",
    "dank",
    "entgegen",
    "fern",
    "gemäß",
    "halber",
    "hinsichtlich",
    "inmitten",
    "infolge",
    "innerhalb",
    "jenseits",
    "kraft",
    "längs",
    "laut",
    "mangels",
    "mittels",
    "nahe",
    "nächst",
    "oberhalb",
    "seitens",
    "statt",
    "trotz",
    "ungeachtet",
    "unterhalb",
    "vermittels",
    "während",
    "wegen",
    "zugunsten",
    "zulasten",
}

ADVERBS = {
    "ab und zu",
    "allererst",
    "allermeist",
    "anderswo",
    "anderweitig",
    "ansonsten",
    "ansatzweise",
    "bestenfalls",
    "beziehungsweise",
    "demnach",
    "ebenfalls",
    "folglich",
    "gegebenenfalls",
    "gleichermaßen",
    "infolgedessen",
    "insgesamt",
    "insofern",
    "mittlerweile",
    "rundum",
    "scheinbar",
    "zweifellos",
    "zuvor",
    "zwischendurch",
}

POS_OVERRIDES = {
    "abgelegen": "adj",
    "abgeschlossen": "adj",
    "abgestorben": "adj",
    "angeboren": "adj",
    "angemessen": "adj",
    "angesehen": "adj",
    "ansonsten": "adv",
    "aufgedunsen": "adj",
    "aufgehoben": "adj",
    "ausgeglichen": "adj",
    "belesen": "adj",
    "bescheiden": "adj",
    "erlesen": "adj",
    "firmeneigen": "adj",
    "infolgedessen": "adv",
    "umstritten": "adj",
    "ungebrochen": "adj",
    "vollkommen": "adj",
    "zweckgebunden": "adj",
}

ZH_OVERRIDES = {
    "abarbeiten": "处理完",
    "abdecken": "涵盖",
    "abgeben": "提交",
    "abgelegen": "偏远的",
    "abgeschlossen": "完成的",
    "abgestorben": "枯死的",
    "ablesen": "读取",
    "abverlangen": "要求",
    "abwägen": "权衡",
    "der Akademiker": "学者",
    "die Aktie": "股票",
    "Amok": "疯狂失控",
    "Anbetracht": "考虑",
    "anbauen": "种植",
    "die Aneignung": "掌握",
    "anführen": "举出",
    "angeboren": "天生的",
    "angemessen": "恰当的",
    "angerannt kommen": "跑过来",
    "angesehen": "知名的",
    "anketten": "锁住",
    "der Anklang": "共鸣",
    "die Anlage": "设施",
    "der Anlauf": "尝试",
    "anlegen": "投资",
    "anmelden": "申报",
    "anmuten": "显得",
    "anpacken": "动手做",
    "ansiedeln": "定居",
    "ansonsten": "除此之外",
    "ansprechen": "提及",
    "der Anteil": "比例",
    "das Arbeitszimmer": "书房",
    "das Areal": "区域",
    "die Asche": "灰烬",
    "aufbewahren": "保存",
    "aufbringen": "筹集",
    "aufgedunsen": "浮肿的",
    "die Auflösung": "解散",
    "die Bemerkung": "评论",
    "die Bereitstellung": "提供",
    "die Einrichtung": "机构",
    "sich entpuppen": "露出真面目",
    "die Erstellung": "编制",
    "erfahren": "得知",
    "erlassen": "颁布",
    "erlesen": "精选的",
    "die Filiale": "分店",
    "firmeneigen": "公司自有的",
    "die Folge": "后果",
    "führen": "导致",
    "herangehen": "着手",
    "infolgedessen": "因此",
    "die Konsequenz": "后果",
    "die Laufzeit": "期限",
    "das Los": "命运",
    "die Niederlassung": "分店",
    "recht haben": "有道理",
    "rund um": "围绕",
    "rundum": "四周",
    "das Sabbatical": "停薪休假",
    "schillern": "闪耀",
    "sich aneignen": "掌握",
    "sich tummeln": "聚集",
    "übersehen": "忽视",
    "umstritten": "有争议的",
    "ungebrochen": "不减的",
    "verantworten": "对...负责",
    "verarbeiten": "处理",
    "verzweigen": "分叉",
    "vollkommen": "完全",
    "weichen": "让步",
    "zusammenhängen": "相关",
    "zweckgebunden": "专款专用的",
    "der Zweig": "分支",
    "zwischendurch": "间或",
}

EXAMPLE_DE_OVERRIDES = {
    "ab und zu": "Ich gehe ab und zu nach der Arbeit schwimmen.",
    "allererst": "Er verstand den Zusammenhang allererst nach dem zweiten Versuch.",
    "allermeist": "Allermeist hilft mir ein kurzer Spaziergang.",
    "anderswo": "Wenn es hier zu laut ist, arbeite ich anderswo.",
    "anderweitig": "Das Geld wurde anderweitig verwendet.",
    "ansonsten": "Ich lerne am Morgen, ansonsten arbeite ich.",
    "demnach": "Die Zahlen steigen, demnach war die Maßnahme erfolgreich.",
    "gegebenenfalls": "Wir passen den Plan gegebenenfalls noch an.",
    "infolgedessen": "Er hat lange kaum geschlafen und war infolgedessen sehr erschöpft.",
    "rundum": "Rundum hörte man Musik und Stimmen.",
    "scheinbar": "Die Aufgabe ist scheinbar einfach, aber in Wirklichkeit schwierig.",
    "zuvor": "Sie hatte das Thema schon zuvor erklärt.",
    "zweifellos": "Das war zweifellos die beste Entscheidung.",
    "zwischendurch": "Ich trinke zwischendurch immer wieder Wasser.",
    "anhand": "Anhand der Zahlen kann man den Trend gut erkennen.",
    "anstelle": "Anstelle eines Autos fährt er heute mit dem Fahrrad.",
    "aufgrund": "Aufgrund des Regens bleiben wir heute zu Hause.",
    "hinsichtlich": "Hinsichtlich der Kosten müssen wir noch sprechen.",
    "längs": "Wir gingen längs des Flusses bis zur alten Brücke.",
    "laut": "Laut dem Bericht ist die Lage stabil.",
    "mithilfe": "Mithilfe eines Plans fanden wir den Weg sofort.",
    "mitsamt": "Er warf die alten Unterlagen mitsamt dem Ordner weg.",
    "zulasten": "Die Einsparungen gingen zulasten der Qualität.",
    "bis hin zu": "Die Preise reichen von fünf bis hin zu fünfzig Euro.",
    "hoch qualifiziert": "Die Firma sucht hoch qualifizierte Fachkräfte.",
    "im Grunde": "Im Grunde haben wir beide dasselbe Ziel.",
    "immer wieder": "Er liest diesen Absatz immer wieder.",
    "nicht enden wollend": "Wir standen vor einer nicht enden wollenden Schlange.",
    "nicht sonderlich": "Der Film war nicht sonderlich spannend.",
    "per se": "Technik ist per se weder gut noch schlecht.",
    "rund um": "Sie vermittelt Wissen rund um das Thema Bewerbung.",
    "so genannt": "Das ist ein so genanntes Pilotprojekt.",
    "über … hinaus": "Diese Aufgabe geht weit über das Übliche hinaus.",
    "über … hinweg": "Sie half ihm über die schwere Zeit hinweg.",
    "um … herum": "Um das Haus herum stehen alte Bäume.",
    "von … aus": "Ich arbeite heute von zu Hause aus.",
    "Amok": "Nach der Nachricht lief der Täter plötzlich Amok.",
    "Anbetracht": "In Anbetracht der Lage verschieben wir den Termin.",
    "sich absetzen": "Das Start-up konnte sich klar von der Konkurrenz absetzen.",
    "sich abspielen": "Die Handlung spielt sich in einem kleinen Dorf ab.",
    "sich aneignen": "Man kann sich neue Kenntnisse Schritt für Schritt aneignen.",
    "sich anfühlen": "Der Stoff fühlt sich angenehm auf der Haut an.",
    "sich anlehnen": "Nach dem langen Weg lehnte er sich an die Wand an.",
    "sich anstellen": "Vor dem Konzert mussten wir uns lange anstellen.",
    "sich auskennen": "Sie kennt sich mit deutscher Grammatik gut aus.",
    "sich beschäftigen": "Er beschäftigt sich seit Jahren mit Sprachlernen.",
    "sich einig sein": "Wir sind uns in diesem Punkt völlig einig.",
    "sich entpuppen": "Die gute Idee entpuppte sich am Ende als Fehler.",
    "sich einsetzen": "Viele Menschen setzen sich für bessere Bildung ein.",
    "sich lustig machen": "Er machte sich über den Fehler seines Freundes lustig.",
    "sich positionieren": "Die Firma muss sich am Markt klar positionieren.",
    "sich spezialisieren": "Die Klinik hat sich auf seltene Krankheiten spezialisiert.",
    "sich verschaffen": "Zuerst sollte man sich einen Überblick verschaffen.",
    "sich wenden": "Bei Fragen kannst du dich an deine Lehrerin wenden.",
}


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="从 Aspekte neu C1 PDF 生成 deutsch-memory 的 C1 词库。"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("/Users/ruirui/Library/Mobile Documents/com~apple~CloudDocs/Downloads/aspekte-neu-c1-lb-wortliste.pdf"),
        help="输入 PDF 路径",
    )
    parser.add_argument(
        "--js-out",
        type=Path,
        default=project_root / "words-c1.js",
        help="输出 JS 词库路径",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=project_root / "source" / "aspekte-neu-c1-extracted.json",
        help="输出审计 JSON 路径",
    )
    parser.add_argument(
        "--skipped-out",
        type=Path,
        default=project_root / "source" / "aspekte-neu-c1-skipped.json",
        help="输出跳过条目 JSON 路径",
    )
    parser.add_argument(
        "--cache-out",
        type=Path,
        default=project_root / "source" / "aspekte-neu-c1-translation-cache.json",
        help="输出翻译缓存 JSON 路径",
    )
    parser.add_argument(
        "--no-translate",
        action="store_true",
        help="只提取词条，不请求中文翻译",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=30,
        help="批量翻译时每批词条数量",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.2,
        help="批量翻译之间的等待秒数",
    )
    return parser.parse_args()


def read_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        text = text.replace("\xa0", " ")
        text = text.replace("\u00ad", "")
        text = text.replace("Alphabetische Wortliste", "")
        text = text.replace("Alphabetische W ortliste", "")
        text = text.replace("Aspekte neu C1", "")
        text = re.sub(r"Seite\s+\d+", "", text)
        pages.append(text)

    full_text = "\n".join(pages)
    for source, target in MERGES.items():
        full_text = full_text.replace(source, target)
    full_text = full_text.replace("||", "\n")
    return full_text


def extract_entries(text: str) -> list[str]:
    entries: list[str] = []
    buffer: list[str] = []
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue
        buffer.append(line)
        joined = " ".join(buffer).strip()
        if ENTRY_END_RE.search(joined):
            joined = PREFIX_NOISE_RE.sub("", joined).strip()
            if joined:
                entries.append(joined)
            buffer = []
    return entries


def extract_head(raw_body: str) -> str:
    reflexive_match = REFLEXIVE_RE.match(raw_body)
    if reflexive_match:
        return f"sich {reflexive_match.group(1).strip()}"

    head = raw_body
    for separator in [",", "("]:
        if separator in head:
            head = head.split(separator, 1)[0].strip()

    head = head.strip(" -–,;:")

    if head == "laufen)" and "Amok" in raw_body:
        return "Amok"
    if head == "praktizieren)":
        return "praktizieren"
    if head == "Gelegenheit nutzen)":
        return "die Gelegenheit"

    return head.rstrip(")").strip()


def normalize_head(head: str) -> str:
    head = re.sub(r"\s+", " ", head).strip()
    dual_article_match = DUAL_ARTICLE_RE.match(head)
    if dual_article_match:
        head = dual_article_match.group(1).strip()
    return head


def guess_pos(raw_body: str, head: str) -> str:
    lowered = head.lower()

    if ARTICLE_RE.match(head):
        return "n"
    if head and head[0].isupper():
        return "n"
    if lowered in PREPOSITIONS:
        return "prep"
    if lowered in ADVERBS:
        return "adv"
    if lowered.startswith("sich ") or lowered.endswith(" sein"):
        return "v"
    if re.search(r",\s*[^,]+,\s*[^,]+,\s*(?:hat|ist)\s", raw_body):
        return "v"
    if re.search(r"(ieren|eln|ern|en)$", lowered) and not re.search(r"(ung|keit|heit|schaft|ion|ik|ie|enz|anz|tät|tum)$", lowered):
        return "v"
    if " " in lowered:
        return "phr"
    if re.search(r"\(\+ [ADG]\.\)", raw_body):
        return "prep"
    return "adj"


def is_valid_head(head: str) -> bool:
    if not head:
        return False
    if not HAS_GERMAN_RE.search(head):
        return False
    if re.search(r"\d", head):
        return False
    if any(marker in head for marker in ["/", "[", "]", "{", "}", "<", ">", "||"]):
        return False
    if "  " in head:
        return False
    if PREFIX_NOISE_RE.search(head):
        return False
    return True


def dedupe_entries(entries: list[str]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    items: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    seen: set[str] = set()

    for entry in entries:
        raw_body = MODULE_RE.sub("", entry).strip()
        raw_body = PREFIX_NOISE_RE.sub("", raw_body).strip()
        raw_body = re.sub(r"\s+", " ", raw_body)
        head = normalize_head(extract_head(raw_body))

        if not is_valid_head(head):
            skipped.append({"raw": entry, "reason": "invalid_head", "head": head})
            continue

        key = head.lower()
        if key in seen:
            skipped.append({"raw": entry, "reason": "duplicate_head", "head": head})
            continue

        seen.add(key)
        items.append({"de": head, "pos": POS_OVERRIDES.get(head, guess_pos(raw_body, head)), "raw": entry})

    return items, skipped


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


def extract_meaningful_hints(raw: str) -> list[str]:
    hints: list[str] = []
    for segment in re.findall(r"\(([^()]*)\)", raw):
        hint = re.sub(r"\s+", " ", segment).strip()
        if not hint:
            continue
        lower_hint = hint.lower()
        if lower_hint in {"sg.", "pl.", "sich", "ohne artikel", "sg., ohne artikel"}:
            continue
        if re.fullmatch(r"\+ [adg]\.", lower_hint):
            continue
        if re.fullmatch(
            r"(?:[a-zäöüß.]+(?:/[a-zäöüß.]+)?\s*\+\s*[adg]\.?)(?:\s*/\s*[a-zäöüß.]+\s*\+\s*[adg]\.?)*",
            lower_hint,
        ):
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


def looks_plural_noun(de_word: str) -> bool:
    return bool(re.search(r"(ende|igte|ende|leute|eltern|kräfte|personen)$", de_word, re.IGNORECASE))


def generate_noun_example(item: dict[str, str], hint: str) -> str:
    de_word = item["de"]
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    if ARTICLE_RE.match(de_word):
        return normalize_sentence(f"{de_word} spielt heute eine wichtige Rolle")
    if looks_plural_noun(de_word):
        return normalize_sentence(f"{de_word} spielen heute eine wichtige Rolle")
    return normalize_sentence(f"{de_word} spielt heute eine wichtige Rolle")


def generate_verb_example(item: dict[str, str], hint: str) -> str:
    de_word = item["de"]
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    if hint:
        return normalize_sentence(f"Man kann {hint}")
    return normalize_sentence(f"Man kann {de_word}")


def generate_adjective_example(item: dict[str, str], hint: str) -> str:
    de_word = item["de"]
    if hint and is_full_sentence(hint):
        return normalize_sentence(hint)
    if hint:
        if re.match(r"^(ein|eine|einen|einem|einer|kein|keine|keinen|der|die|das)\b", hint, re.IGNORECASE):
            return normalize_sentence(f"Für diese Stelle braucht man oft {hint}")
        return normalize_sentence(f"Das wirkt {de_word}")
    if de_word.endswith(("bar", "frei")):
        return normalize_sentence(f"Das Material ist {de_word}")
    if de_word.endswith(("ig", "lich", "isch", "sam", "los", "voll", "haft", "arm", "reich", "fähig")):
        return normalize_sentence(f"Die Situation ist {de_word}")
    return normalize_sentence(f"Das ist {de_word}")


def generate_misc_example(item: dict[str, str]) -> str:
    de_word = item["de"]
    if item["pos"] == "adv":
        return normalize_sentence(f"Wir hören {de_word} Musik zusammen")
    if item["pos"] == "prep":
        return normalize_sentence(f"{de_word.capitalize()} des Plans handeln wir jetzt")
    return normalize_sentence(f"Wir verwenden {de_word} heute im Gespräch")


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
        raise RuntimeError(
            f"翻译结果数量不匹配，期望 {len(words)}，实际 {len(translations)}。"
        )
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
        print(f"saved cache entries: {len(cache)}", flush=True)
        time.sleep(sleep_seconds)

    for item in items:
        item["zh"] = simplify_translation(cache.get(item["de"], ""), item["pos"])
        if item["de"] in ZH_OVERRIDES:
            item["zh"] = ZH_OVERRIDES[item["de"]]


def attach_examples(
    items: list[dict[str, str]],
    cache_path: Path,
    batch_size: int,
    sleep_seconds: float,
) -> None:
    example_cache = load_translation_cache(cache_path)

    for item in items:
        item["example_de"] = generate_example_de(item)

    missing = [item["de"] for item in items if item["de"] not in example_cache]
    total_batches = (len(missing) + batch_size - 1) // batch_size if missing else 0

    for start in range(0, len(missing), batch_size):
        batch_words = missing[start : start + batch_size]
        batch_sentences = [next(item["example_de"] for item in items if item["de"] == de_word) for de_word in batch_words]
        batch_no = start // batch_size + 1
        print(
            f"translating examples {batch_no}/{total_batches} ({start + 1}-{start + len(batch_words)} / {len(missing)})",
            flush=True,
        )
        translated = translate_batch(batch_sentences)
        for de_word, zh_text in zip(batch_words, translated):
            example_cache[de_word] = re.sub(r"\s+", " ", zh_text).strip()
        save_json(cache_path, example_cache)
        print(f"saved example cache entries: {len(example_cache)}", flush=True)
        time.sleep(sleep_seconds)

    for item in items:
        item["example_zh"] = example_cache.get(item["de"], "")


def to_js_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_js(items: list[dict[str, str]], js_path: Path) -> None:
    lines = [
        "const WC1 = [",
        '  // 由 scripts/generate_c1_from_aspekte_pdf.py 基于 Aspekte neu C1 词表生成',
    ]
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


def main() -> int:
    args = parse_args()
    text = read_pdf_text(args.input)
    entries = extract_entries(text)
    items, skipped = dedupe_entries(entries)
    example_cache_out = args.cache_out.with_name("aspekte-neu-c1-example-translation-cache.json")

    if not args.no_translate:
        attach_translations(items, args.cache_out, args.batch_size, args.sleep)
        attach_examples(items, example_cache_out, args.batch_size, args.sleep)
    else:
        for item in items:
            item["zh"] = ""
            item["example_de"] = generate_example_de(item)
            item["example_zh"] = ""

    save_json(args.json_out, items)
    save_json(args.skipped_out, skipped)
    write_js(items, args.js_out)

    print(f"raw entries: {len(entries)}")
    print(f"unique items: {len(items)}")
    print(f"skipped items: {len(skipped)}")
    empty_zh = sum(1 for item in items if not item["zh"])
    print(f"empty zh: {empty_zh}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
