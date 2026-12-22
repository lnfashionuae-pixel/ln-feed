#!/usr/bin/env python3
# Makes a Yandex Business (Яндекс Карты, «Товары и услуги» бутиков) copy of feed.xml.
# Read-only for the site.
# - one offer per model + colour (sizes are merged), only what is in stock (count > 0);
# - stable offer id = model id + colour code, so Yandex keeps the same card when a size sells out;
# - the colour is added to the name when a model has several colours;
# - description is cut to 90 characters and only the first photo is kept (14.12): Yandex Maps shows
#   at most ~300 KB of products per card; with 250-char descriptions and 5 photos only ~300 of
#   750 items fitted and the Maps chose which ones (novelties were missing);
# - if the list is still bigger than MAPS_BUDGET, the oldest models are left out (novelties stay);
# - newest models go first (Maps shows only part of the list);
# - product links get UTM tags so visits from the Maps are visible in Metrika.
# Usage: maps.py feed.xml feed-maps.xml
import re, sys, zlib, collections, xml.dom.minidom

UTM = "utm_source=yandex_maps&amp;utm_medium=business&amp;utm_campaign=boutique_catalog"
OFFER = re.compile(r"(<offer\b[^>]*>)(.*?)</offer>", re.S)
MAXDESC = 90
MAXPICS = 1
MAPS_BUDGET = 290 * 1024  # bytes of name + description + photo link (Maps limit ~300 KB)
# model+colour ids whose pages are gone from the site (404 in every size, checked 22.12.2026);
# delete an id from this list when its page is back
DEAD_PAGES = {"2817868394", "2737990383", "2284896122", "2265622396", "1798896122"}
# size pages that are gone (404, checked 22.12.2026): the link of another size in stock is used instead
DEAD_SIZES = ("/bryuki-terri-s-42-chernyy/", "/plate-byanka-ny6-xs-40-chernyy/",
              "/yubka-valensiya-xs-40-molochnyy/", "/zhaket-anna-ny-2025-s-42-molochnyy/",
              "/bodi-asbent-fw24-xs-40-krasnyy/", "/bodi-asbent-fw24-m-44-krasnyy/",
              "/bodi-asbent-2-korotkiy-rukav-m-44-chernyy/")


def tag(body, name):
    m = re.search(r"<%s>(.*?)</%s>" % (name, name), body, re.S)
    return m.group(1).strip() if m else ""


def param(body, name):
    m = re.search(r'<param name="%s"[^>]*>(.*?)</param>' % name, body, re.S)
    return m.group(1).strip() if m else ""


def dead(body):
    return any(p in tag(body, "url") for p in DEAD_SIZES)


def cut(text):
    if len(text) <= MAXDESC:
        return text
    t = text[:MAXDESC - 1]
    t = t[:t.rfind(" ")] if " " in t else t
    t = t.rstrip(" ,.;:—-")
    while re.search(r"&[a-zA-Z#0-9]*$", t):  # do not cut an XML entity in half
        t = t[:t.rfind("&")].rstrip()
    return t + "…"


def main():
    src, dst = sys.argv[1], sys.argv[2]
    text = open(src, encoding="utf-8").read()
    start, end = text.find("<offers>"), text.find("</offers>")
    if start < 0 or end < 0:
        sys.exit("ERROR: no <offers>")
    offers = OFFER.findall(text)
    if len(offers) < 1000:
        sys.exit("ERROR: only %d offers" % len(offers))

    groups = collections.OrderedDict()
    colours = collections.defaultdict(set)
    for head, body in offers:
        g = re.search(r'group_id="([^"]+)"', head)
        oid = re.search(r'\bid="([^"]+)"', head).group(1)
        gid = g.group(1) if g else oid
        colour = param(body, "Цвет")
        colours[gid].add(colour.lower())
        key = (gid, colour.lower())
        try:
            count = int(tag(body, "count") or "1")
        except ValueError:
            count = 1
        if 'available="false"' in head or count <= 0:
            groups.setdefault(key, None)
            continue
        if groups.get(key) is None or (dead(groups[key][2]) and not dead(body)):
            groups[key] = (gid, colour, body)

    out = []
    used = skipped = 0
    # newest models first (higher model id = newer): Yandex Maps shows only part of a long list
    def newest(kv):
        digits = re.sub(r"\D", "", kv[0][0])
        return -int(digits) if digits else 0
    for (gid, _), item in sorted(groups.items(), key=newest):
        if item is None:
            continue
        gid, colour, body = item
        new_id = "%s%05d" % (re.sub(r"\D", "", gid)[:12] or "0", zlib.crc32(colour.lower().encode()) % 100000)
        if new_id in DEAD_PAGES:
            continue
        name = tag(body, "name")
        if len(colours[gid]) > 1 and colour:
            name = "%s, %s" % (name, colour.lower())
        url = tag(body, "url")
        url += ("&amp;" if "?" in url else "?") + UTM
        parts = ['<offer id="%s" available="true">' % new_id,
                 "<url>%s</url>" % url,
                 "<price>%s</price>" % tag(body, "price")]
        old = tag(body, "oldprice")
        if old:
            parts.append("<oldprice>%s</oldprice>" % old)
        parts.append("<currencyId>RUB</currencyId>")
        parts.append("<categoryId>%s</categoryId>" % tag(body, "categoryId"))
        for pic in re.findall(r"<picture>(.*?)</picture>", body)[:MAXPICS]:
            parts.append("<picture>%s</picture>" % pic.strip())
        parts.append("<vendor>LN Family</vendor>")
        parts.append("<name>%s</name>" % name)
        desc = tag(body, "description")
        if desc:
            parts.append("<description>%s</description>" % cut(desc))
        if colour:
            parts.append('<param name="Цвет">%s</param>' % colour)
        parts.append("</offer>")
        weight = len((name + cut(desc) + "".join(re.findall(r"<picture>(.*?)</picture>", body)[:MAXPICS])).encode("utf-8")) + 60
        if used + weight > MAPS_BUDGET:
            skipped += 1
            continue
        used += weight
        out.append("\n".join(parts))

    if len(out) < 150:
        sys.exit("ERROR: only %d models in stock" % len(out))
    result = text[:start] + "<offers>\n" + "\n".join(out) + "\n" + text[end:]
    xml.dom.minidom.parseString(result.encode("utf-8"))  # must stay valid XML
    open(dst, "w", encoding="utf-8").write(result)
    print("maps: %d models+colours in stock (from %d offers), ~%d KB for Maps, %d oldest left out by size"
          % (len(out), len(offers), used // 1024, skipped))


if __name__ == "__main__":
    main()
