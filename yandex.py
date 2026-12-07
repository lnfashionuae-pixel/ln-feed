#!/usr/bin/env python3
"""Фид для Яндекс Товаров (merchants.yandex.ru) из зеркала feed.xml.

python3 -I yandex.py public/feed.xml public/feed-yandex.xml

Что меняет (по справке Яндекса, yandex.ru/support/merchants/ru/elements/name):
- name: «тип + бренд + особенности (цвет)» -> «Платье миди ... LN Family, черный».
- убирает товары с остатком 0 (в зеркале они «в наличии» для ВК/KIT,
  а на сайте их страницы 404).
Не меняет: id, url, цены, фото, описания, категории — чтобы товары
в Яндексе остались теми же самыми (id = id в фиде сайта).
"""
import sys
import xml.etree.ElementTree as ET

BRAND = "LN Family"


def color_of(offer):
    for p in offer.findall("param"):
        if p.get("name") == "Цвет" and (p.text or "").strip():
            return p.text.strip().lower()
    return ""


def new_name(name, color):
    name = (name or "").strip().rstrip(".,")
    if not name:
        return name
    out = name if BRAND.lower() in name.lower() else f"{name} {BRAND}"
    if color and color not in name.lower():
        out = f"{out}, {color}"
    return out[:150]


def main(src, dst):
    tree = ET.parse(src)
    root = tree.getroot()
    offers_el = root.find("./shop/offers")
    kept = dropped = 0
    for offer in list(offers_el):
        if (offer.findtext("count") or "").strip() == "0":
            offers_el.remove(offer)
            dropped += 1
            continue
        n = offer.find("name")
        if n is not None:
            n.text = new_name(n.text, color_of(offer))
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
