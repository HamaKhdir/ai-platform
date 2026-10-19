# پاککردنەوە و تێبینییە گرنگەکان

ئەم فایلە بۆ ئەوەیە لە هەر کاتێکدا، تەنانەت بێ ئەوەی کەسێک یارمەتیت بدات، بزانیت چی دەتوانرێت بسڕدرێتەوە و چی نابێت.

## ١. شتە کاتییەکانی سەر ماکەکەت

ئەمانە لە کاتی تاقیکردنەوەکاندا دروست بوون و هیچ زیانی نییە بسڕدرێنەوە:

    rm -f /tmp/conftest.py.bak /tmp/tenant.py.bak

`.pytest_cache/` و `__pycache__/` لە `.gitignore` دان و بێ زیانن.

## ٢. فەرمانە مەترسیدارەکان (بەبێ بیرکردنەوە ڕایان مەکە)

| فەرمان | چی دەسڕێتەوە |
|---|---|
| `docker compose down -v` | هەردوو داتابەیس (`ai_platform` و `ai_platform_test`) و هەموو داتاکەیان |
| `DROP DATABASE ai_platform;` | داتابەیسی گەشەپێدان |
| `TRUNCATE tenants;` لەسەر `ai_platform` | هەموو ڕیزەکانی `tenants` ی گەشەپێدان |

## ٣. داتابەیسەکان

- **`ai_platform`:** داتابەیسی گەشەپێدان. تێستەکان هەرگیز دەستی ناکەون.
- **`ai_platform_test`:** تەنها بۆ تێستەکان. `conftest.py` بە زۆر ئەم ناوەی دەدات، و دوو پاسەوان ڕێگری دەکەن لە ڕاکردنی تێست یان `TRUNCATE` لەسەر داتابەیسێک کە ناوەکەی بە `_test` کۆتایی نەهاتبێت.

ئەگەر `ai_platform_test` سڕایەوە (بۆ نموونە دوای `down -v`)، دووبارە دروستی بکەرەوە:

    docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE ai_platform_test;"'
    cd backend
    POSTGRES_DB=ai_platform_test alembic upgrade head

## ٤. بۆ production

- `tests/` و `requirements-dev.txt` نابێت لە image ی production دا بن (کاتێک `Dockerfile` ی باکئێند دروست دەکرێت).
- `ai_platform_test` لە production دا بوونی نییە و نابێت دروست بکرێت.
- پاسوۆردەکانی `ci.yml` (`ci-not-a-real-password`) ساختەن و تەنها بۆ Postgres ی کاتیی CI ن. هیچ secret ێکی ڕاستەقینە لە Git دا نییە.
- migration ەکان بە `alembic upgrade head` لە pipeline ی deploy دا ڕادەکرێن، نەک بە دەست.
- extension ی `vector` لە هیچ migration ێکدا نییە. کاتێک یەکەم خشتەی vector دروست دەکرێت، دەبێت `CREATE EXTENSION IF NOT EXISTS vector` لە migration دا بنووسرێت.

## ٥. بڕیارە ئەندازیارییەکان

- **ID ەکان UUID v7** بە `uuid-utils` (Postgres 16 خۆی v7 ی نییە).
- **کاتەکان `timestamptz`** و `now()` لەلایەن Postgres ەوە دادەنرێت، نەک Python.
- **ناونانی ستاندارد** بۆ index و constraint (`pk_`, `uq_`, `fk_`, `ix_`, `ck_`) لە `app/models/base.py` دا.
- **سڕینەوەی ڕاستەقینە (hard delete)**، نەک soft delete، بۆ UK GDPR.
- هەموو خشتەکانی داهاتوو `tenant_id` یان دەبێت و Row-Level Security بەکاردێنن.

## ٦. سنوورە ناسراوەکان

- `UPDATE` ی ڕاستەوخۆی SQL (بێ ORM) `updated_at` نانوێ دەکاتەوە، چونکە `onupdate` تەنها لە SQLAlchemy دایە.
- نازانرێت `alembic check` گۆڕینی `server_default` دەدۆزێتەوە (`compare_server_default` چالاک نەکراوە).
