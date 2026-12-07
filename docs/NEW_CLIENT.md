# Onboarding a new client (≈ 30 minutes)

A client (a "tenant") is a folder under `tenants/<id>/`. Nothing in the code knows about any specific client.

**Before you start, collect from the client** (send them this list):

- [ ] Business name in English and Arabic, a one-line tagline, logo, and one wide photo for the page header
- [ ] Brand colours (two or three hex codes; or pick them from the logo)
- [ ] Teams that receive requests (e.g. Reservations, Restaurant, Spa), with an email and WhatsApp number for each
- [ ] Products and services with "from" prices and a photo each (rooms, packages, menu items, treatments…)
- [ ] Documents with the facts guests ask about: hours, policies, location, FAQ, menus, price lists. PDF, Word, Markdown, TXT and CSV all work, in Arabic, English or both.

---

## 1. Scaffold the folder (2 min)

```bash
python src/manage.py new-tenant blue-lagoon --name "Blue Lagoon Hotel"      # add --lang ar for Arabic-first clients
```

This creates:

```
tenants/blue-lagoon/
  tenant.yaml          business info, branding, teams        ← edit
  catalog.yaml         products / services shown as cards     ← edit
  prompts/system.md    optional extra instructions for the assistant
  knowledge/           the client's documents                 ← drop files here
  assets/              logo, hero photo, catalog images
  eval/                optional golden questions (step 6)
```

The `id` appears in the guest URL `/t/blue-lagoon`. Use lowercase letters, digits and dashes.

## 2. Business info and teams: `tenant.yaml` (8 min)

Replace every `TODO`. Notes:

- **`name`, `tagline`, `greeting`:** give both `en` and `ar`. If the client serves only one language, set `languages: [ar]` and fill only that language.
- **`tone`:** a few words that set the assistant's voice, e.g. `warm, elegant, concise — like a five-star concierge`.
- **`branding`:** `primary_color` is used for the header, buttons and QR code; `accent_color` for highlights. Put the logo and header photo in `assets/` and reference them as `assets/logo.png`.
- **`departments`:** one entry per team that receives requests.
  - **`keywords`:** words (any language) that tell the assistant a message is for this team, e.g. `[table, dinner, حجز طاولة, عشاء]`.
  - **`channels.email`:** where new requests are emailed. This needs the SMTP settings in `src/.env`.
  - **`channels.whatsapp`:** the full international number, digits only. The guest gets a WhatsApp button with the request pre-filled.
  - **`channels.webhook`:** optional URL that receives a signed JSON POST (e.g. Zapier/Make → Google Sheets or Slack).
  - **`required_fields`:** what to collect before sending. Choose from `name, phone, email, date, time, check_in, check_out, guests, notes`.
- **`default_department`:** the team that gets requests that match no keyword (usually reception).

> You can also do this whole step later in the **admin panel**, under Business & teams.

## 3. Catalog: `catalog.yaml` (8 min)

```yaml
categories:
  rooms: {en: Rooms & Suites, ar: الغرف والأجنحة}
  dining: {en: Dining, ar: المطاعم}
items:
  - id: sea-view-suite                 # unique, no spaces
    category: rooms
    title: {en: Sea View Suite, ar: جناح بإطلالة على البحر}
    description: {en: 60 m², king bed, balcony over the bay., ar: ٦٠ م²، سرير كينج، شرفة على الخليج.}
    image: assets/sea-view-suite.jpg   # or a full https:// URL
    price_from: 5200
    currency: EGP
    price_unit: {en: per night, ar: لليلة}
    department: reservations           # the "Request" button on the card goes to this team
    tags: [suite, sea view]
```

The catalog is indexed together with the documents, so the assistant can answer "how much is the suite?" and recommend items. Prices are always presented as "from" prices that staff will confirm.

> The admin panel's **Catalog** tab edits the same file, with image upload, and re-indexes automatically when you save.

## 4. Documents: `knowledge/` (5 min)

Drop the client's files in. Supported: `.pdf .docx .md .txt .csv`, plus `.urls` (one web page URL per line).

Tips for good answers:

- **Headings matter.** Answers are found by section, so a "Pool hours" heading beats one long paragraph.
- **One topic per file** is easiest to maintain: `policies.en.md`, `policies.ar.md`, `menu.pdf`.
- **Bilingual clients:** Arabic and English documents both work. The assistant answers in the guest's language even when only one version exists, but a native Arabic version gives better Arabic answers.
- **Scanned PDFs** (images of text) need OCR first. Check that you can select the text in the PDF.
- **Leave out** card numbers, internal staff notes and anything private. Everything here can be quoted to guests.

## 5. Validate, index and look (5 min)

```bash
python src/manage.py validate blue-lagoon        # schema check with clear error messages
python src/manage.py index blue-lagoon           # incremental; also runs automatically when the server starts
python src/manage.py run                       # then open http://localhost:8000/t/blue-lagoon
```

Ask 5–10 real guest questions in both languages, and include one the documents can't answer: the assistant should say it doesn't know and offer the team. Then try one booking ("I want to book a table for 4 tomorrow at 8") and check that the email or WhatsApp arrives.

Debugging:

- `python src/manage.py search blue-lagoon "pool hours"` shows exactly which passages the assistant would see.
- `DEBUG=true` shows the sources under each answer in the chat.
- If an answer is missing, the fact is usually missing from `knowledge/`, or buried with no heading. Add it, then re-index.

## 6. Optional: measure retrieval quality (5 min)

Create `eval/golden.yaml` with real questions and a short phrase that must appear in the right passage:

```yaml
- {lang: en, q: "What time is check-in?", expect: ["check-in is from 3:00 pm"]}
- {lang: ar, q: "امتى ميعاد تسجيل الوصول؟", expect: ["3:00 عصراً"]}
```

A question counts as a hit when any `expect` string appears in one of the top 5 passages. The match ignores case, Arabic letter variants and diacritics.

Then run `python src/manage.py eval blue-lagoon`. It prints recall@5. Aim for at least 0.85. See `tenants/hotel-demo/eval/golden.yaml` for a full example.

## 7. Go live (2 min)

1. Deploy, or redeploy, the server (see [DEPLOY.md](DEPLOY.md)). On a hosted disk, upload the folder or create the tenant there through the admin panel.
2. In `/admin`, choose the new client, open **QR & widget**, and download the QR code (PNG for print, SVG for designers).
3. Give the client:
   - the guest link: `https://YOUR-DOMAIN/t/blue-lagoon`
   - the QR code, for table tents, room cards and reception
   - the website snippet: `<script src="https://YOUR-DOMAIN/widget.js" data-tenant="blue-lagoon" async></script>`

## Day-2 operations (client or you)

- **Requests:** the admin **Requests** tab. Move each request from New → In progress → Done.
- **Find missing knowledge:** the **Overview** tab lists *Unanswered questions*. Add those answers to a document, upload it, and re-index.
- **Change prices or offers:** edit the **Catalog** tab and save. The guest page and the assistant update within seconds, with no restart.
