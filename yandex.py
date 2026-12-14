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
14.12.2026 (по «да» Натальи, бэкап yandex.before-tovary-2026-12-14.py):
- name: «Вечернее» платьям (cat 183), если в описании сайта есть «вечерн»;
  материал (атласное/кружевное/шелковое/сатиновое/бархатное, «с пайетками», «с люрексом»)
  только если это ткань изделия по описанию/составу; длина не больше 65, иначе не добавляем.
- param: «Материал» из «Состав:» (без подкладки), «Пол» = «Женский»,
  «Размер» M-44 -> unit="RU" 44 + unit="INT" M, «Цвет» с заглавной буквы.
id, url, цены, фото, категории, available, состав офферов — не меняются.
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


# ---- 14.12.2026: сезонные/материальные слова в name и param ----
MAXLEN = 65
EVENING_RE = re.compile(r"вечерн")
# род слова-типа для согласования прилагательного (n, f, m, pl); других типов не трогаем
GENDER = {
    "платье": "n", "мини-платье": "n", "миди-платье": "n", "бюстье": "n", "боди": "n", "пальто": "n",
    "юбка": "f", "мини-юбка": "f", "блуза": "f", "блузка": "f", "рубашка": "f", "кофта": "f",
    "сорочка": "f", "пижама": "f", "комбинация": "f", "накидка": "f", "водолазка": "f",
    "жакет": "m", "топ": "m", "комбинезон": "m", "костюм": "m", "корсет": "m", "жилет": "m",
    "халат": "m", "комплект": "m", "бомбер": "m", "кейп": "m", "палантин": "m", "лонгслив": "m",
    "брюки": "pl", "шорты": "pl", "перчатки": "pl", "леггинсы": "pl",
}
ADJ = {  # основа -> окончания n, f, m, pl
    "атласн": ("ое", "ая", "ый", "ые"), "кружевн": ("ое", "ая", "ой", "ые"),
    "шелков": ("ое", "ая", "ый", "ые"), "сатинов": ("ое", "ая", "ый", "ые"),
    "бархатн": ("ое", "ая", "ый", "ые"),
}
GIDX = {"n": 0, "f": 1, "m": 2, "pl": 3}
NOUN2ADJ = {"атлас": "атласн", "сатин": "сатинов", "бархат": "бархатн", "кружев": "кружевн",
            "шелк": "шелков", "шёлк": "шелков"}
# слова, при которых материал относится к детали, а не к изделию
DETAIL_RE = re.compile(r"(?i)(панел|чашк|вставк|отделк|пояс|бант|лент|пуговиц|манжет|ворот|кант|ручк|"
                       r"резинк|покрыт|рукав|лиф|кайм|подклад|юбк|верх|низ|бретел|воланы|волан|оборк|деталь|кружевом)")
# материал уже есть в названии (или другая ткань) — ничего не добавляем
HAS_MAT_RE = re.compile(r"(?i)(атлас|сатин|бархат|кружев|шелк|шёлк|пайет|люрекс|блест|металлик|шифон|трикотаж|"
                        r"велюр|кожан|кожа|твид|букле|замш|вельвет|сетк|органз|фатин|тюл|шерст|вязан|джинс|деним|\bлен\b|льнян|хлопк)")
SKIP_CATS = {"154"}  # аксессуары: материал часто у одного цвета/детали


def _type_word(name):
    words = name.split()
    for i, w in enumerate(words[:4]):
        wl = w.lower().strip(",.:;()")
        if wl in GENDER:
            return i, wl
        if is_type(w):
            return i, None
    return None, None


def material_of(offer, name, type_word):
    """('adj', основа) или ('with', 'с пайетками') или None."""
    if offer.findtext("categoryId") in SKIP_CATS or not type_word:
        return None
    if HAS_MAT_RE.search(name):
        return None
    d = (offer.findtext("description") or "")
    dl = d.lower().replace("ё", "е")
    # 1) «Атласное платье ...» — прилагательное прямо при слове-типе изделия
    m = re.search(r"(атласн|сатинов|бархатн|кружевн|шелков)\w{1,3}\s+" + re.escape(type_word.replace("ё", "е")) + r"\b", dl)
    if m:
        return ("adj", m.group(1))
    # 2) «из атласной ткани», «из атласного материала»
    for m in re.finditer(r"\bиз\s+(атласн|сатинов|бархатн|кружевн|шелков)\w*\s+(ткан|материал)", dl):
        if not DETAIL_RE.search(dl[max(0, m.start() - 40):m.start()]):
            return ("adj", m.group(1))
    # 3) «из (плотного) атласа/сатина/бархата/кружева/шелка»
    for m in re.finditer(r"\bиз\s+(?:[а-я]+\s+){0,2}?(атласа|сатина|бархата|кружева|шелка)\b", dl):
        before = dl[max(0, m.start() - 40):m.start()]
        if DETAIL_RE.search(before) or re.search(r"по типу|блеск", dl[m.start() - 15:m.end() + 15]):
            continue
        return ("adj", NOUN2ADJ[m.group(1)[:-1]])
    # 4) пайетки по всему изделию
    if re.search(r"(расшит\w*|покрыт\w*|полностью)\s+(?:[а-я]+\s+)?пайетками|\bиз\s+пайеток", dl):
        return ("with", "с пайетками")
    # 5) состав основной ткани: шелк от 50%, люрекс любой %
    comp = composition_pairs(d)
    if comp:
        for mat, pct in comp:
            if mat.startswith("шелк") and pct >= 50:
                return ("adj", "шелков")
        if any(mat.startswith("люрекс") for mat, _ in comp):
            return ("with", "с люрексом")
    return None


def add_material(name, offer):
    pos, tw = _type_word(name)
    if pos is None or tw is None:
        return name
    words = name.split()
    if len(words) <= pos + 1 or " ".join(words[pos + 1:pos + 3]) != BRAND:
        return name  # бренд не сразу после типа — не трогаем
    mat = material_of(offer, name, tw)
    if not mat:
        return name
    head, sep, color = name.partition(", ")
    if mat[0] == "adj":
        adj = mat[1] + ADJ[mat[1]][GIDX[GENDER[tw]]]
        hw = head.split()
        out_head = " ".join(hw[:pos + 3] + [adj] + hw[pos + 3:])
    else:
        if re.search(r"(?i)\sс\s", head):
            return name  # уже «с чем-то» — второе «с ...» звучит плохо
        out_head = f"{head} {mat[1]}"
    out = out_head + sep + color
    return out if len(out) <= MAXLEN else name


def evening_name(name, offer):
    if offer.findtext("categoryId") != DRESS_CAT or not name:
        return name
    low = name.lower()
    if "вечерн" in low or "коктейл" in low:
        return name
    if not EVENING_RE.search((offer.findtext("description") or "").lower()):
        return name
    words = name.split()
    i = next((k for k, w in enumerate(words) if "платье" in w.lower()), None)
    if i is None:
        return name
    if i == 0:
        words = ["Вечернее", words[0][0].lower() + words[0][1:]] + words[1:]
    else:
        words = words[:i] + ["вечернее"] + words[i:]
    out = " ".join(words)
    return out if len(out) <= MAXLEN else name


PAIR_RE = re.compile(r"(\d{1,3})\s*%\s*([а-яёa-z]+)|([а-яёa-z]+)\s*(\d{1,3})\s*%", re.I)


def _comp_segment(desc):
    m = re.search(r"Состав\s*:\s*(.+)", desc or "", re.S)
    if not m:
        return ""
    seg = re.split(r"(?i)подклад", m.group(1))[0]
    seg = re.split(r"\.\s+(?=[А-ЯA-Z])", seg)[0]
    seg = re.sub(r"(?i)^\s*ткань\s*:", "", seg)
    return seg.strip(" \t\n.,;:")


def composition_pairs(desc):
    """[(материал, %), ...] основной ткани, если состав разобран целиком и сумма = 100."""
    seg = _comp_segment(desc)
    if not seg:
        return None
    pairs = []
    for m in PAIR_RE.finditer(seg):
        if m.group(1):
            pairs.append((m.group(2).lower().replace("ё", "е"), int(m.group(1))))
        else:
            pairs.append((m.group(3).lower().replace("ё", "е"), int(m.group(4))))
    rest = PAIR_RE.sub("", seg)
    if not pairs or re.search(r"[^\s,.;/]", rest) or sum(p for _, p in pairs) != 100:
        return None
    return pairs


def material_param(desc):
    pairs = composition_pairs(desc)
    if pairs:
        return ", ".join(f"{m} {p}%" for m, p in pairs)
    seg = _comp_segment(desc)
    if seg and len(seg) <= 40 and re.fullmatch(r"[А-Яа-яЁё/ ,\-]+", seg):
        return re.sub(r"\s*/\s*", "/", seg.lower()).strip()
    return None


SIZE_RE = re.compile(r"^(XXS|XS|S|M|L|XL|XXL|3XL)\s*-\s*(\d{2})$")


def fix_params(offer):
    params = offer.findall("param")
    last = params[-1] if params else None
    children = list(offer)
    for p in params:
        name, val = p.get("name"), (p.text or "").strip()
        if name == "Цвет" and val:
            p.text = val[0].upper() + val[1:]
        elif name == "Размер" and val:
            m = SIZE_RE.match(val)
            if m:
                p.text = m.group(2)
                p.set("unit", "RU")
                intp = ET.Element("param", {"name": "Размер", "unit": "INT"})
                intp.text = m.group(1)
                intp.tail = p.tail
                offer.insert(list(offer).index(p) + 1, intp)
                if p is last:
                    last = intp
    new = []
    mat = material_param(offer.findtext("description") or "")
    if mat and not any(p.get("name") == "Материал" for p in params):
        new.append(("Материал", mat))
    if not any(p.get("name") == "Пол" for p in params):
        new.append(("Пол", "Женский"))
    idx = list(offer).index(last) + 1 if last is not None else len(list(offer))
    for k, v in new:
        el = ET.Element("param", {"name": k})
        el.text = v
        el.tail = "\n"
        offer.insert(idx, el)
        idx += 1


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
            nm = new_name(occasion_name(n.text, offer), color_of(offer))
            nm = evening_name(nm, offer)
            n.text = add_material(nm, offer)
        fix_params(offer)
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
