# AI Concierge

A white-label AI customer-service assistant for hotels, clinics, restaurants and other service businesses. It answers in **Arabic and English** from the business's own documents. It shows the catalog (rooms, packages, services) as cards and hands requests to the right team by email, webhook or WhatsApp link.

One codebase serves many clients. Each client is a folder under `tenants/`, and adding one needs no code changes.

> 🇸🇦 [الملخص بالعربية في آخر الصفحة](#ملخص-بالعربية)

<p>
  <img src="docs/screenshots/guest-mobile.png" alt="Guest landing page on a phone" width="220">
  <img src="docs/screenshots/chat-arabic.png" alt="Arabic chat with a catalog card" width="220">
  <img src="docs/screenshots/handoff.png" alt="Booking request handed to the reservations team" width="220">
</p>
<p>
  <img src="docs/screenshots/admin-overview.png" alt="Admin overview with stats" width="560">
</p>

The screenshots use the offline `extractive` demo mode; with Gemini, the answers are written in a natural concierge voice.

## Features

- **Grounded answers.** Hybrid search (BM25 + embeddings, fused with RRF) over PDF, DOCX, Markdown, TXT, CSV and web pages, plus the catalog itself.
  - If the answer is not in the documents, the assistant says it doesn't know and offers to connect the guest with staff.
- **Arabic and English.** The assistant replies in the guest's language, including Egyptian and Gulf dialect questions. RTL layout, Arabic-aware tokenisation.
- **Streaming chat** with memory, suggested replies and gentle, relevant upsell from the catalog.
- **Handoff to staff.** The assistant collects the details each team needs (name, phone, dates, guests…), checks them and confirms with the guest.
  - It then saves the request with a reference number like `SB-261207-G4UY`.
  - The team is notified by email, by a signed webhook, and through a WhatsApp deep link.
- **Guest UI.** Mobile-first landing page and chat, plus an embeddable widget: one `<script>` line on any website.
- **Admin panel.**
  - Edit the business info, teams and catalog, including images.
  - Upload knowledge files and re-index without restarting.
  - View conversations and service requests, and change request status.
  - Stats, and a QR code (PNG/SVG).
- **Safety.**
  - Defences against prompt injection.
  - Card numbers are detected (Luhn check) and masked, and payment details are refused.
  - Rate limiting per IP and per session.
  - The admin password is stored as an scrypt hash; admin sessions use signed cookies.
- **Analytics.** Every turn is logged with retrieved chunk ids, latency, first-token time and tokens.
- **Providers.** Gemini Flash by default, or Groq. An offline `extractive` mode runs demos without an API key.

## Quick start (local)

Requires Python 3.12+.

```bash
cp src/.env.example src/.env              # put your GEMINI_API_KEY in src/.env (https://aistudio.google.com/apikey)
python -m venv .venv
.venv/bin/pip install -r src/requirements-dev.txt        # Windows: .venv\Scripts\pip ...
python src/manage.py validate        # check every tenant.yaml / catalog.yaml
python src/manage.py index all       # build the search index (also happens automatically at startup)
python src/manage.py run --reload
```

Then open:

- http://localhost:8000/t/hotel-demo: guest page for the fictional demo hotel
- http://localhost:8000/t/clinic-demo: a second tenant (Arabic by default)
- http://localhost:8000/static/widget-demo.html: the widget on a plain HTML page
- http://localhost:8000/admin: admin panel. Set the password first: `python src/manage.py hash-password`, then paste the output into `src/.env`.

**No API key yet?** Set `LLM_PROVIDER=extractive` and `EMBEDDING_PROVIDER=fake` in `src/.env` for an offline demo. Answers are the best-matching passage, not generated text.

**Docker:** run `docker compose up --build`, then open http://localhost:8000.

## Commands

| Command | What it does |
|---|---|
| `python src/manage.py new-tenant <id> --name "…"` | Scaffold `tenants/<id>/` for a new client |
| `python src/manage.py validate [tenant]` | Validate tenant files and print a summary |
| `python src/manage.py index <tenant\|all> [--full]` | Index knowledge files and the catalog (incremental; `--full` rebuilds) |
| `python src/manage.py eval <tenant>` | Retrieval recall@5 / MRR on `tenants/<id>/eval/golden.yaml` |
| `python src/manage.py search <tenant> "question"` | Show what retrieval returns for a question |
| `python src/manage.py hash-password` | Print the `ADMIN_PASSWORD_HASH` line for `src/.env` |
| `python src/manage.py webhook-secret <tenant>` | Print the secret a client uses to verify webhook signatures |
| `cd src && pytest` | Test suite (offline; live Gemini tests run with `RUN_LIVE=1`) |
| `python scripts/smoke_chat.py` | Ask live questions and print first-token and total latency |

## Embed on a website

```html
<script src="https://YOUR-DOMAIN/widget.js" data-tenant="hotel-demo" async></script>
```

Optional attributes:

- `data-lang="ar"`
- `data-position="left"`
- `data-color="#16324F"`
- `data-label="Ask us"`

`window.ConciergeWidget.open()` opens the chat from your own button.

## Project layout

```
src/                     import root (`from core.config import …`); run with `python src/manage.py …`
  main.py                FastAPI app factory + lifespan
  manage.py              CLI: run, validate, index, eval, search, new-tenant, hash-password
  helpers/config.py      settings entry point (re-exports core/config.py)
  core/                  settings, logging, rate limiting, password/session security
  routes/                base.py (/api/v1 welcome) · schemas/ (request bodies: chat, admin)
  api/v1/                thin routers: chat (SSE), tenants, admin, health · deps.py
  controllers/           BaseController · Tenant · Data (knowledge/indexing) · NLP (chat) · Handoff · Admin
  services/              chat engine, retrieval (BM25 + vector, RRF), index manager, handoff flow,
                         notifications, analytics, prompts, stream filter, session memory
  models/                BaseDataModel · ChatTurnModel · ServiceRequestModel · TenantModel · TenantFilesModel
    db_schemas/          SQLAlchemy tables, tenant.yaml/catalog.yaml schema, chunk types
    enums/               ResponseEnums (ResponseSignal) · DataBaseEnum · RequestStatusEnum · LanguageEnum
  stores/
    llm/                 LLMInterface · LLMEnums · LLMProviderFactory · providers/ (Gemini, Groq, Extractive, Fake)
    embeddings/          EmbeddingInterface · EmbeddingEnums · EmbeddingProviderFactory · providers/ (Gemini, Local e5, Hashing)
    vectordb/            VectorDBInterface · VectorDBEnums · VectorDBProviderFactory · providers/ (ChromaDB, Numpy)
  ingestion/             extraction (PDF/DOCX/MD/CSV/URLs) · normalize · chunking · catalog_docs · indexer
  evaluation/            golden-set dataset + recall@k / MRR runner
  web/                   routes.py (guest page, assets, widget.js, /admin) · templates/ · static/{css,js}
  tests/                 pytest suite (`cd src && pytest`)
  .env.example · requirements*.txt · pytest.ini
tenants/<id>/            tenant.yaml · catalog.yaml · prompts/system.md · knowledge/ · assets/ · eval/golden.yaml
docs/                    DECISIONS · NEW_CLIENT · DEPLOY · COSTS · AVATAR_INTEGRATION
scripts/                 demo asset builders, live latency smoke test
```

## Configuration

Deployment settings come from environment variables or `src/.env`; see [`src/.env.example`](src/.env.example). Everything specific to a client lives in `tenants/<id>/`.

- **Gemini:** set `GEMINI_API_KEY`. `GEMINI_THINKING_LEVEL=low` keeps the first token fast.
- **Groq instead:** `LLM_PROVIDER=groq` and `GROQ_API_KEY=…` (embeddings still use Gemini, or `EMBEDDING_PROVIDER=local`).
- **Debug:** `DEBUG=true` shows the sources of each answer in the chat UI.

## Documentation

- [docs/NEW_CLIENT.md](docs/NEW_CLIENT.md): onboard a new client in under 30 minutes
- [docs/DEPLOY.md](docs/DEPLOY.md): deploy to Render or Railway (or any Docker host)
- [docs/COSTS.md](docs/COSTS.md): estimated LLM and hosting cost per 1,000 conversations
- [docs/AVATAR_INTEGRATION.md](docs/AVATAR_INTEGRATION.md): plan for a voice / talking-avatar front end
- [docs/DECISIONS.md](docs/DECISIONS.md): every default chosen and why

## Demo data

`hotel-demo` ("Sahar Bay Resort & Spa") and `clinic-demo` ("Nour Family Clinic") are **fictional**. All names, prices, phone numbers and emails are invented, and the images are generated SVG illustrations.

---

<div dir="rtl">

## ملخص بالعربية

**AI Concierge** مساعد ذكي لخدمة العملاء يمكن إعادة تسميته بعلامة أي عميل، ويناسب الفنادق والعيادات والمطاعم وغيرها. يجيب الضيوف **بالعربية والإنجليزية**، بما في ذلك اللهجة المصرية والخليجية، اعتماداً على ملفات المنشأة نفسها فقط. إذا لم يجد المعلومة يقول ذلك بوضوح ويعرض التواصل مع الفريق.

### أهم المزايا

- **إجابات من مستندات المنشأة:** بحث هجين يجمع البحث بالكلمات والبحث الدلالي في ملفات PDF وWord وMarkdown وCSV، إضافة إلى الكتالوج.
- **محادثة فورية:** الإجابة تظهر أثناء كتابتها، مع ذاكرة للمحادثة واقتراحات للخطوة التالية وعرض بطاقات الغرف والباقات والخدمات.
- **تحويل الطلب إلى القسم المختص:**
  - يجمع المساعد البيانات المطلوبة (الاسم، الهاتف، التواريخ، عدد الضيوف…) ويتأكد منها مع الضيف.
  - يحفظ الطلب برقم مرجعي.
  - يبلّغ القسم بالبريد الإلكتروني أو Webhook أو رابط واتساب.
- **واجهة للجوال أولاً** تدعم الاتجاه من اليمين لليسار، و**ودجت** يُضاف لأي موقع بسطر واحد.
- **لوحة تحكم `/admin`:**
  - تعديل بيانات المنشأة والأقسام والكتالوج والصور.
  - رفع الملفات وإعادة الفهرسة دون إعادة تشغيل.
  - متابعة المحادثات والطلبات وتغيير حالتها.
  - إحصائيات، وتحميل رمز QR.
- **الأمان:** حماية من حقن التعليمات، وإخفاء أرقام البطاقات ورفض بيانات الدفع، وتحديد عدد الطلبات، وكلمة مرور مشفّرة للوحة التحكم.

### التشغيل السريع

١. انسخ `src/.env.example` إلى `src/.env` وضع فيه `GEMINI_API_KEY`.

٢. ثبّت المتطلبات ثم شغّل الخادم:

<div dir="ltr">

```bash
pip install -r src/requirements.txt
python src/manage.py run
```

</div>

٣. افتح `http://localhost:8000/t/hotel-demo`.

### إضافة عميل جديد

أنشئ مجلداً للعميل بالأمر `python src/manage.py new-tenant <id>`، ثم عدّل:

- `tenant.yaml`: الاسم والألوان والأقسام وقنوات التواصل.
- `catalog.yaml`: الكتالوج.
- `knowledge/`: ضع فيه ملفات المنشأة.

بعد ذلك شغّل `python src/manage.py index <id>`. لا يحتاج ذلك أي تعديل في الكود. التفاصيل خطوة بخطوة في [docs/NEW_CLIENT.md](docs/NEW_CLIENT.md)، وطريقة النشر على Render أو Railway في [docs/DEPLOY.md](docs/DEPLOY.md).

### التكلفة التقريبية

لكل ١٠٠٠ محادثة: بضعة دولارات إلى نحو ٣٠ دولاراً لنموذج اللغة حسب النموذج المستخدم، والاستضافة تبدأ من نحو ٥–٨ دولارات شهرياً. التفاصيل في [docs/COSTS.md](docs/COSTS.md).

</div>
