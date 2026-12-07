"""Generate the fictional hotel-demo knowledge files (PDF, DOCX, CSV) and catalog.yaml.

One-off demo builder: re-running it overwrites tenants/hotel-demo/catalog.yaml (including admin edits).
Usage: python scripts/build_hotel_demo.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1] / "tenants" / "hotel-demo"
KNOW = ROOT / "knowledge"

# ---------------------------------------------------------------------------------------------------
# Source data (fictional)
# ---------------------------------------------------------------------------------------------------
ROOMS = [
    dict(
        id="garden-deluxe",
        size=38,
        price=3600,
        occ_en="2 adults + 1 child",
        occ_ar="شخصان بالغان + طفل",
        en=(
            "Garden Deluxe Room",
            "Garden view",
            "King or twin beds, a shaded terrace opening onto the tropical gardens.",
        ),
        ar=(
            "غرفة ديلوكس بإطلالة على الحديقة",
            "إطلالة على الحديقة",
            "سرير كينج أو سريران منفصلان، وتراس مظلل يطل على الحدائق الاستوائية.",
        ),
    ),
    dict(
        id="deluxe-sea-view",
        size=42,
        price=4200,
        occ_en="2 adults + 1 child",
        occ_ar="شخصان بالغان + طفل",
        en=("Deluxe Sea View Room", "Sea view", "A private balcony overlooking the bay, rain shower and a work desk."),
        ar=("غرفة ديلوكس بإطلالة بحرية", "إطلالة بحرية", "شرفة خاصة تطل على الخليج، ودش مطري ومكتب عمل."),
    ),
    dict(
        id="premier-pool-access",
        size=45,
        price=5400,
        occ_en="2 adults",
        occ_ar="شخصان بالغان",
        en=(
            "Premier Pool Access Room",
            "Lagoon pool view",
            "Step straight from your terrace into the lagoon pool. Adults only.",
        ),
        ar=(
            "غرفة بريمير مع دخول مباشر لحمام السباحة",
            "إطلالة على حمام اللاجون",
            "انزل مباشرة من التراس الخاص إلى حمام سباحة اللاجون. للبالغين فقط.",
        ),
    ),
    dict(
        id="family-suite",
        size=70,
        price=6900,
        occ_en="2 adults + 2 children",
        occ_ar="شخصان بالغان + طفلان",
        en=(
            "Family Suite",
            "Garden or partial sea view",
            "Two bedrooms (one king, one twin), a living area and two bathrooms; kids' amenities on arrival.",
        ),
        ar=(
            "جناح عائلي",
            "إطلالة على الحديقة أو إطلالة جزئية على البحر",
            "غرفتا نوم (سرير كينج وسريران منفصلان) ومنطقة جلوس وحمامان، مع هدايا ترحيبية للأطفال.",
        ),
    ),
    dict(
        id="royal-bay-suite",
        size=110,
        price=12500,
        occ_en="2 adults + 1 child",
        occ_ar="شخصان بالغان + طفل",
        en=(
            "Royal Bay Suite",
            "Panoramic sea view",
            "Separate living and dining room, a wrap-around terrace, freestanding bathtub and butler service.",
        ),
        ar=(
            "جناح رويال باي",
            "إطلالة بانورامية على البحر",
            "غرفة معيشة وطعام منفصلة، وتراس واسع، وحوض استحمام مستقل، وخدمة الخادم الشخصي (بتلر).",
        ),
    ),
    dict(
        id="beach-villa",
        size=160,
        price=18000,
        occ_en="4 adults + 2 children",
        occ_ar="4 بالغين + طفلان",
        en=(
            "Beach Villa",
            "Direct beach access",
            "Two bedrooms, a private heated plunge pool and a garden gate straight onto the sand.",
        ),
        ar=(
            "فيلا الشاطئ",
            "دخول مباشر إلى الشاطئ",
            "غرفتا نوم وحمام سباحة خاص مُدفأ وبوابة حديقة تفتح مباشرة على الرمال.",
        ),
    ),
    dict(
        id="presidential-villa",
        size=280,
        price=35000,
        occ_en="6 adults + 2 children",
        occ_ar="6 بالغين + طفلان",
        en=(
            "Presidential Desert Villa",
            "Sea and desert mountains",
            "Three bedrooms, a 15-metre private pool, an Arabic majlis, private chef on request and a dedicated butler.",
        ),
        ar=(
            "الفيلا الرئاسية الصحراوية",
            "إطلالة على البحر وجبال الصحراء",
            "ثلاث غرف نوم وحمام سباحة خاص بطول 15 متراً ومجلس عربي وطاهٍ خاص عند الطلب وخادم شخصي مخصص.",
        ),
    ),
]

PACKAGES = [
    dict(
        id="honeymoon",
        price=9800,
        dept="reservations",
        en=(
            "Sahar Romance — Honeymoon Package",
            "per night for two, minimum 3 nights",
            "Upgrade to a sea-view suite (subject to availability), sparkling welcome drinks and flowers, a 60-minute couples massage at Ward Spa, one candlelit dinner on the beach, daily breakfast in bed, and late check-out until 4:00 PM.",
        ),
        ar=(
            "رومانسية سحر — باقة شهر العسل",
            "لليلة لشخصين، بحد أدنى 3 ليالٍ",
            "ترقية إلى جناح بإطلالة بحرية (حسب التوفر)، ومشروبات ترحيبية وورود، وجلسة مساج للزوجين لمدة 60 دقيقة في سبا ورد، وعشاء على ضوء الشموع على الشاطئ مرة واحدة، وإفطار يومي في الغرفة، ومغادرة متأخرة حتى الساعة 4:00 عصراً.",
        ),
    ),
    dict(
        id="family",
        price=7500,
        dept="reservations",
        en=(
            "Bay Explorers — Family Package",
            "per night for the family in a Family Suite, minimum 4 nights",
            "Children under 12 stay and eat free (up to 2 children), daily Little Pearls Kids' Club, one family snorkeling boat trip, a welcome treat box, and 20% off kids' spa treatments.",
        ),
        ar=(
            "مستكشفو الخليج — باقة العائلات",
            "لليلة للعائلة في الجناح العائلي، بحد أدنى 4 ليالٍ",
            "إقامة ووجبات مجانية للأطفال أقل من 12 عاماً (حتى طفلين)، ونادي الأطفال يومياً، ورحلة سنوركل عائلية بالقارب مرة واحدة، وصندوق حلوى ترحيبي، وخصم 20% على جلسات السبا للأطفال.",
        ),
    ),
    dict(
        id="weddings",
        price=1250,
        dept="events",
        en=(
            "Weddings & Celebrations",
            "per guest, minimum 80 guests",
            "Venue set-up and décor, a three-course dinner or buffet, wedding cake, sound system and dance floor, a menu tasting for two, and one night in the Royal Bay Suite for the couple.",
        ),
        ar=(
            "الأفراح والمناسبات",
            "للفرد، بحد أدنى 80 ضيفاً",
            "تجهيز وديكور القاعة، وعشاء من ثلاثة أطباق أو بوفيه، وكعكة الزفاف، ونظام صوت وساحة رقص، وتذوق القائمة لشخصين، وليلة في جناح رويال باي للعروسين.",
        ),
    ),
]

VENUES_EN = [
    "Sahar Ballroom: up to 400 guests theatre style or 300 for a seated banquet; pillar-free with LED stage.",
    "Beach Lawn: up to 250 guests for outdoor weddings and sunset receptions.",
    "Al Majlis Boardroom: 16 guests, with video-conferencing.",
]
VENUES_AR = [
    "قاعة سحر الكبرى: حتى 400 ضيف بنظام المسرح أو 300 ضيف لمأدبة جلوس، بدون أعمدة مع مسرح LED.",
    "حديقة الشاطئ: حتى 250 ضيفاً لحفلات الزفاف الخارجية واستقبالات الغروب.",
    "قاعة اجتماعات المجلس: 16 شخصاً مع تجهيزات مؤتمرات الفيديو.",
]

SPA = [  # treatment_en, treatment_ar, minutes, price, notes_en, notes_ar
    (
        "Signature Desert Rose Massage",
        "مساج وردة الصحراء المميز",
        90,
        2400,
        "Warm rose oil, full body",
        "زيت الورد الدافئ للجسم بالكامل",
    ),
    ("Swedish Massage", "مساج سويدي", 60, 1600, "Relaxing, light to medium pressure", "استرخاء بضغط خفيف إلى متوسط"),
    (
        "Deep Tissue Massage",
        "مساج الأنسجة العميقة",
        60,
        1800,
        "Firm pressure for muscle tension",
        "ضغط قوي لتخفيف شد العضلات",
    ),
    ("Hot Stone Massage", "مساج الأحجار الساخنة", 75, 2100, "Basalt stones and warm oil", "أحجار البازلت وزيت دافئ"),
    (
        "Couples Massage",
        "مساج للزوجين",
        60,
        3000,
        "Side by side in the couples suite; price per couple",
        "جنباً إلى جنب في جناح الأزواج؛ السعر للزوجين",
    ),
    (
        "Traditional Hammam",
        "حمام مغربي تقليدي",
        45,
        1200,
        "Black soap, kessa scrub and steam",
        "صابون أسود وتقشير بالكيس وبخار",
    ),
    (
        "Red Sea Minerals Facial",
        "تنظيف بشرة بأملاح البحر الأحمر",
        60,
        1700,
        "Hydrating facial with sea minerals",
        "عناية مرطبة للبشرة بمعادن البحر",
    ),
    (
        "Kids' Mini Manicure",
        "مانيكير صغير للأطفال",
        30,
        450,
        "Ages 6-12, with a parent present",
        "من 6 إلى 12 عاماً بحضور أحد الوالدين",
    ),
]

SPA_INFO_EN = (
    "Ward Spa is open daily from 10:00 AM to 10:00 PM, with 8 treatment rooms, a hammam, sauna and steam room. "
    "Guests must be 16 or older (except the kids' menu). Please book at least 24 hours in advance; cancellations "
    "less than 6 hours before the appointment are charged 50%."
)
SPA_INFO_AR = (
    "سبا ورد مفتوح يومياً من 10:00 صباحاً حتى 10:00 مساءً، ويضم 8 غرف علاج وحماماً مغربياً وساونا وغرفة بخار. "
    "يجب ألا يقل عمر الضيف عن 16 عاماً (باستثناء قائمة الأطفال). يُرجى الحجز قبل 24 ساعة على الأقل؛ ويُحتسب 50% من السعر "
    "عند الإلغاء قبل أقل من 6 ساعات من الموعد."
)


def money(v: int) -> str:
    return f"{v:,}"


# ---------------------------------------------------------------------------------------------------
def build_pdf() -> None:
    import pymupdf

    rows = "".join(
        f"<h3>{r['en'][0]}</h3><p>{r['en'][2]}</p><ul><li>Size: {r['size']} m²</li><li>View: {r['en'][1]}</li>"
        f"<li>Maximum occupancy: {r['occ_en']}</li><li>Rates from {money(r['price'])} EGP per night, "
        f"bed and breakfast for two</li></ul>"
        for r in ROOMS
    )
    packages = "".join(
        f"<h3>{p['en'][0]}</h3><p>{p['en'][2]}</p><p><b>From {money(p['price'])} EGP {p['en'][1]}.</b></p>"
        for p in PACKAGES
    )
    venues = "".join(f"<li>{v}</li>" for v in VENUES_EN)
    html = f"""
    <h1>Sahar Bay Resort &amp; Spa — Rooms, Villas &amp; Packages</h1>
    <p><i>Fictional resort created for demonstration purposes.</i></p>
    <h2>About the Resort</h2>
    <p>Sahar Bay Resort &amp; Spa is a five-star beachfront resort on the Red Sea Riviera, 35 minutes from Hurghada
    International Airport. It offers 148 rooms, suites and private villas, three restaurants, a café, a rooftop lounge,
    Ward Spa, three pools, two padel courts and a 600-metre private beach with a house reef.</p>
    <h2>Rooms, Suites and Villas</h2>
    <p>All rates are per night, include breakfast, and are subject to availability and season. Our reservations team
    confirms the final rate when booking.</p>
    {rows}
    <h2>Packages</h2>
    {packages}
    <h2>Events and Weddings Venues</h2>
    <ul>{venues}</ul>
    <p>Our events team prepares tailored proposals for weddings, engagements, conferences and private parties.</p>
    """
    css = (
        "body {font-family: sans-serif; font-size: 10.5pt;} h1 {font-size: 18pt; color: #16324F;} h2 {color: #16324F;}"
    )
    path = KNOW / "rooms-packages.en.pdf"
    story = pymupdf.Story(html=html, user_css=css)
    writer = pymupdf.DocumentWriter(str(path))
    page = pymupdf.paper_rect("a4")
    area = page + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(area)
        story.draw(dev)
        writer.end_page()
    writer.close()
    doc = pymupdf.open(path)
    doc.set_metadata({"title": "Sahar Bay Resort & Spa — Rooms, Villas & Packages", "author": "Sahar Bay (fictional)"})
    doc.saveIncr()
    doc.close()


def build_docx() -> None:
    import docx
    from docx.oxml import OxmlElement

    def rtl(paragraph) -> None:  # noqa: ANN001
        ppr = paragraph._p.get_or_add_pPr()
        bidi = OxmlElement("w:bidi")
        ppr.append(bidi)
        for run in paragraph.runs:
            rpr = run._r.get_or_add_rPr()
            rpr.append(OxmlElement("w:rtl"))

    d = docx.Document()
    d.core_properties.title = "منتجع سحر باي والسبا — الغرف والفلل والباقات"
    d.core_properties.author = "Sahar Bay (fictional)"

    def h(text: str, level: int) -> None:
        rtl(d.add_heading(text, level))

    def p(text: str, style: str | None = None) -> None:
        rtl(d.add_paragraph(text, style=style))

    rtl(d.add_heading("منتجع سحر باي والسبا — الغرف والفلل والباقات", 0))
    p("منتجع افتراضي تم إنشاؤه لأغراض العرض.")
    h("عن المنتجع", 1)
    p(
        "منتجع سحر باي والسبا منتجع خمس نجوم على شاطئ ريفييرا البحر الأحمر، على بعد 35 دقيقة من مطار الغردقة الدولي. "
        "يضم 148 غرفة وجناحاً وفيلا خاصة، وثلاثة مطاعم ومقهى وصالة على السطح، وسبا ورد، وثلاثة حمامات سباحة، "
        "وملعبي بادل، وشاطئاً خاصاً بطول 600 متر مع شعاب مرجانية."
    )
    h("الغرف والأجنحة والفلل", 1)
    p("جميع الأسعار لليلة الواحدة وتشمل الإفطار، وتخضع للتوفر والموسم. يؤكد فريق الحجوزات السعر النهائي عند الحجز.")
    for r in ROOMS:
        h(r["ar"][0], 2)
        p(r["ar"][2])
        for line in (
            f"المساحة: {r['size']} متر مربع",
            f"الإطلالة: {r['ar'][1]}",
            f"الحد الأقصى للإشغال: {r['occ_ar']}",
            f"الأسعار تبدأ من {money(r['price'])} جنيه مصري لليلة، مع الإفطار لشخصين",
        ):
            p(line, "List Bullet")
    h("الباقات", 1)
    for pk in PACKAGES:
        h(pk["ar"][0], 2)
        p(pk["ar"][2])
        p(f"تبدأ من {money(pk['price'])} جنيه مصري {pk['ar'][1]}.")
    h("قاعات المناسبات والأفراح", 1)
    for v in VENUES_AR:
        p(v, "List Bullet")
    p("يُعد فريق المناسبات عروضاً مخصصة لحفلات الزفاف والخطوبة والمؤتمرات والحفلات الخاصة.")
    d.save(KNOW / "rooms-packages.ar.docx")


def build_spa_csv() -> None:
    with (KNOW / "spa-menu.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Treatment", "العلاج", "Duration (minutes)", "Price (EGP)", "Details", "التفاصيل"])
        for en, ar, mins, price, n_en, n_ar in SPA:
            w.writerow([en, ar, mins, price, n_en, n_ar])
    (KNOW / "spa-info.txt").write_text(
        f"Ward Spa — Sahar Bay Resort & Spa\n\n{SPA_INFO_EN}\n\nسبا ورد — منتجع سحر باي والسبا\n\n{SPA_INFO_AR}\n",
        encoding="utf-8",
    )


def L(en: str, ar: str) -> dict[str, str]:  # noqa: N802
    return {"en": en, "ar": ar}


def build_catalog() -> None:
    img = "assets/{}.svg"
    items: list[dict] = []
    for r in ROOMS:
        items.append(
            dict(
                id=r["id"],
                category="rooms",
                title=L(r["en"][0], r["ar"][0]),
                description=L(r["en"][2], r["ar"][2]),
                image=img.format("room"),
                price_from=r["price"],
                currency="EGP",
                price_unit=L("per night", "لليلة"),
                department="reservations",
                tags=["room"],
                attributes={"Size / المساحة": f"{r['size']} m²", "View / الإطلالة": f"{r['en'][1]} / {r['ar'][1]}"},
            )
        )
    for pk in PACKAGES:
        items.append(
            dict(
                id=pk["id"],
                category="packages",
                title=L(pk["en"][0], pk["ar"][0]),
                description=L(pk["en"][2], pk["ar"][2]),
                image=img.format(pk["id"]),
                price_from=pk["price"],
                currency="EGP",
                price_unit=L(pk["en"][1], pk["ar"][1]),
                department=pk["dept"],
                tags=["package"],
            )
        )
    dining = [
        (
            "marjan",
            "Marjan — Mediterranean Seafood",
            "مطعم مرجان — مأكولات بحرية متوسطية",
            "Beachfront seafood restaurant. Dinner 7–11 PM, closed Mondays.",
            "مطعم مأكولات بحرية على الشاطئ. العشاء من 7 حتى 11 مساءً، مغلق يوم الاثنين.",
        ),
        (
            "zafaran",
            "Zafaran — Levantine & Egyptian Grill",
            "مطعم زعفران — مشويات شامية ومصرية",
            "Charcoal grills and Egyptian classics. Lunch 12:30–4 PM, dinner 7–11 PM.",
            "مشويات على الفحم وأطباق مصرية. الغداء 12:30–4 عصراً والعشاء 7–11 مساءً.",
        ),
        (
            "al-nakhla",
            "Al Nakhla — All-Day Dining",
            "مطعم النخلة — طوال اليوم",
            "Buffet breakfast 6:30–10:30 AM, lunch and themed dinners.",
            "إفطار بوفيه 6:30–10:30 صباحاً وغداء وعشاء بليالٍ مميزة.",
        ),
        (
            "qahwa-cafe",
            "Qahwa Café",
            "مقهى قهوة",
            "Specialty coffee and date cake in the lobby, 8 AM–8 PM.",
            "قهوة مختصة وكيك التمر في البهو من 8 صباحاً حتى 8 مساءً.",
        ),
        (
            "sunset-lounge",
            "Sunset Lounge",
            "صالة الغروب",
            "Rooftop mocktails and shisha, 5 PM–1 AM; live oud Thu & Fri.",
            "مشروبات وشيشة على السطح من 5 مساءً حتى 1 صباحاً؛ عود حي الخميس والجمعة.",
        ),
    ]
    for i, en, ar, den, dar in dining:
        items.append(
            dict(
                id=i,
                category="dining",
                title=L(en, ar),
                description=L(den, dar),
                image=img.format("dining"),
                department="restaurant",
                tags=["dining"],
            )
        )
    for en, ar, mins, price, n_en, n_ar in SPA[:5]:
        items.append(
            dict(
                id="spa-" + en.lower().replace("'", "").replace(" ", "-"),
                category="spa",
                title=L(en, ar),
                description=L(f"{n_en}. {mins} minutes.", f"{n_ar}. {mins} دقيقة."),
                image=img.format("spa"),
                price_from=price,
                currency="EGP",
                price_unit=L("per treatment", "للجلسة"),
                department="spa",
                tags=["spa"],
            )
        )
    items.append(
        dict(
            id="padel",
            category="leisure",
            title=L("Padel Courts", "ملاعب البادل"),
            description=L(
                "Two floodlit panoramic courts, 7 AM–11 PM. Rackets free.",
                "ملعبان بانوراميان مضاءان من 7 صباحاً حتى 11 مساءً. المضارب مجانية.",
            ),
            image=img.format("padel"),
            price_from=600,
            currency="EGP",
            price_unit=L("per court per hour", "للملعب في الساعة"),
            department="front-desk",
            tags=["sport"],
        )
    )
    items.append(
        dict(
            id="pools-beach",
            category="leisure",
            title=L("Pools & Private Beach", "حمامات السباحة والشاطئ الخاص"),
            description=L(
                "Lagoon pool, adults-only infinity pool, kids' splash pool and a 600 m beach with house reef.",
                "حمام اللاجون وحمام إنفينيتي للبالغين وحمام الأطفال وشاطئ بطول 600 متر مع شعاب مرجانية.",
            ),
            image=img.format("pool"),
            department="front-desk",
            tags=["pool", "beach"],
        )
    )
    catalog = {
        "categories": {
            "rooms": L("Rooms, Suites & Villas", "الغرف والأجنحة والفلل"),
            "packages": L("Packages", "الباقات"),
            "dining": L("Dining", "المطاعم"),
            "spa": L("Ward Spa", "سبا ورد"),
            "leisure": L("Leisure", "الترفيه"),
        },
        "items": items,
    }
    header = "# Generated by scripts/build_hotel_demo.py, then editable from the admin panel. Fictional data.\n"
    (ROOT / "catalog.yaml").write_text(
        header + yaml.safe_dump(catalog, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8"
    )


if __name__ == "__main__":
    KNOW.mkdir(parents=True, exist_ok=True)
    build_pdf()
    build_docx()
    build_spa_csv()
    build_catalog()
    print("hotel-demo knowledge + catalog generated in", ROOT)
