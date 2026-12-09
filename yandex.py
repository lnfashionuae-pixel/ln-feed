#!/usr/bin/env python3
"""Фид для Яндекс Товаров (merchants.yandex.ru) из зеркала feed.xml.

python3 -I yandex.py public/feed.xml public/feed-yandex.xml

Что меняет (по справке Яндекса, yandex.ru/support/merchants/ru/elements/name):
- name: «тип + бренд + модель + особенности (цвет)»:
  «Платье миди с драпировкой» -> «Платье LN Family миди с драпировкой, черный».
  Бренд ставится сразу после слова-типа (платье, юбка, жакет ...); если тип
  не найден в первых 4 словах — бренд в конце, как раньше.
  Слова капсом (CHIC WHITE) -> «Chic White»; слова «новинка/скидка/хит/sale» убираются.
- оставляет только available=true с остатком > 0 (в зеркале распроданные
  «в наличии» для ВК/KIT, а на сайте их страницы 404).
Не меняет: id, url, цены, фото (порядок: основное фото сайта первым), описания,
категории — чтобы товары в Яндексе остались теми же самыми (id = id в фиде сайта).
09.12.2026: бренд после типа, капс, стоп-слова, available. Бэкап: yandex.before-name-2026-12-09.py
"""
import re
import sys
import xml.etree.ElementTree as ET

BRAND = "LN Family"

# слова-типы (именительный падеж); для «Платье-мини», «Юбка-карандаш» берётся часть до дефиса
TYPES = set("""
платье юбка жакет трусы брюки топ серьги бюстгалтер бюстгальтер чокер корсет жилет
перчатки боди пояс туфли блуза браслет сумка джинсы стринги бралетт кейп фата
комплект рубашка ремень бомбер бюстье колготки комбинезон халат комбинация костюм
манжеты шорты ободок палантин пальто сорочка бант бра кофта кроп леггинсы лонгслив
маска колье набор накидка наушники пижама повязка бокс тренч пуховик резинка
стикеры клатч куртка джинсовка вуаль чулки кольцо шуба бюст танга бразильяно
мини-юбка мини-платье миди-платье водолазка блузка шарф экошуба шлейф цепочка тика чепчик аксессуар
""".split())
STOP_RE = re.compile(r"(?i)(?<![\w-])(новинка|новинки|new|скидка|скидки|sale|хит|распродажа|акция)(?![\w-])")
CAPS_RE = re.compile(r"(?<![\w-])([A-ZА-ЯЁ]{3,})(?![\w-])")


def color_of(offer):
    for p in offer.findall("param"):
        if p.get("name") == "Цвет" and (p.text or "").strip():
            return p.text.strip().lower()
    return ""


def is_type(word):
    w = word.lower().strip(",.:;()")
    return w in TYPES or w.split("-")[0] in TYPES or w.split("+")[0] in TYPES


def new_name(name, color):
    name = (name or "").strip().rstrip(".,")
    if not name:
        return name
    name = STOP_RE.sub("", name)
    name = CAPS_RE.sub(lambda m: m.group(1).capitalize(), name)
    name = re.sub(r"\s{2,}", " ", name).strip(" ,.-")
    if BRAND.lower() in name.lower():
        out = name
    else:
        words = name.split()
        pos = next((i for i, w in enumerate(words[:4]) if is_type(w)), None)
        if pos is None:
            out = f"{name} {BRAND}"
        else:
            out = " ".join(words[:pos + 1] + [BRAND] + words[pos + 1:])
    if color and color not in name.lower():
        out = f"{out}, {color}"
    return out[:150]


DRESS_CAT = "183"
OCCASION_RE = re.compile(r"(вечернее|коктейльное) платье")


def occasion_name(name, offer):
    """Если сайт сам называет платье вечерним/коктейльным в описании, ставим это слово
    в название: «Платье макси ...» -> «Вечернее платье макси ...». Только для платьев."""
    if offer.findtext("categoryId") != DRESS_CAT or not name:
        return name
    m = OCCASION_RE.search((offer.findtext("description") or "").lower())
    if not m or m.group(1)[:5] in name.lower():
        return name
    word = m.group(1)
    out, n = re.subn(r"(?i)\bплатье\b", lambda x: (word.capitalize() + " платье") if x.start() == 0 else (word + " платье"), name, count=1)
    return out if n else name


def in_stock(offer):
    if offer.get("available", "true").lower() != "true":
        return False
    c = (offer.findtext("count") or "").strip()
    return not (c.lstrip("-").isdigit() and int(c) <= 0)


def main(src, dst):
    tree = ET.parse(src)
    root = tree.getroot()
    offers_el = root.find("./shop/offers")
    kept = dropped = 0
    for offer in list(offers_el):
        if not in_stock(offer):
            offers_el.remove(offer)
            dropped += 1
            continue
        n = offer.find("name")
        if n is not None:
            n.text = new_name(occasion_name(n.text, offer), color_of(offer))
        if offer.find("vendor") is None:
            v = ET.SubElement(offer, "vendor")
            v.text = BRAND
        kept += 1
    if kept < 500:  # защита: не публиковать пустой/битый фид
        sys.exit(f"too few offers: {kept}")
    tree.write(dst, encoding="utf-8", xml_declaration=True)
    print(f"feed-yandex: {kept} offers, dropped sold-out {dropped}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
