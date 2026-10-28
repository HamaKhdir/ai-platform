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

## ٧. ڕۆڵەکانی داتابەیس و RLS

- **`app`:** ڕۆڵی ئەدمین. superuser و خاوەنی خشتەکانە، بۆیە RLS تێدەپەڕێنێت. تەنها بۆ migration ەکان و کاری ئەدمین بەکاردێت.
- **`app_runtime`:** ڕۆڵی باکئێندی ئاسایی. non-superuser، بێ `BYPASSRLS`. تەنها `SELECT` ی `tenants` و `SELECT, INSERT, UPDATE, DELETE` ی `users` ی هەیە.
- **سیاسەتی `tenant_isolation` لەسەر `users`:** `USING` و `WITH CHECK` هەردووکیان `tenant_id = CAST(NULLIF(current_setting('app.current_tenant', true), '') AS uuid)`. ئەگەر `app.current_tenant` دانەنرابێت، هیچ ڕیزێک نابینرێت (fail-closed).
- **`app.current_tenant`:** دەبێت لە هەر transaction ێکدا بنووسرێت بە `SELECT set_config('app.current_tenant', :tenant, true)`. `true` واتە تەنها بۆ ئەو transaction ە. **ئەمە هێشتا لە کۆدی ئەپدا نییە.**
- `tenants` بێ RLS ە، چونکە tenant دەبێت بدۆزرێتەوە (بە `slug`) پێش ئەوەی `app.current_tenant` دابنرێت.

## ٨. ئەوەی لە تێستەکاندا دەبێت بزانیت

- تێستەکانی RLS بە `SET LOCAL ROLE app_runtime` کار دەکەن، نەک پەیوەندیی ڕاستەقینە. بەم شێوەیە لە CI یش، کە `app_runtime` تێیدا `NOLOGIN` ە، کار دەکەن.
- **ناوی ڕۆڵی superuser هاردکۆد مەکە.** لەسەر ماکەکە `app` ە و لە CI `ci` ە. تێستەکان ناوەکە بە `SELECT session_user` دەخوێننەوە.
- **`NULLIF` بەڕاستی پێویستە.** دوای transaction ێکی `set_config(..., true)` لەسەر هەمان connection، `current_setting` ڕستەی بەتاڵ (`''`) دەگەڕێنێتەوە، نەک `NULL`. بێ `NULLIF`، `CAST('' AS uuid)` هەڵە دەدات. `test_empty_setting_on_same_connection_sees_nothing` ئەمە دەپارێزێت.
- **تێستی `WITH CHECK` ناتوانێت جیاوازی بدۆزێتەوە.** لە Postgres دا ئەگەر سیاسەتێک تەنها `USING` ی هەبێت، `USING` بۆ `INSERT` یش وەک `WITH CHECK` بەکاردێت. بۆیە لابردنی `WITH CHECK` هیچ تێستێک ناشکێنێت. `WITH CHECK` لە سیاسەتەکەدا ڕوونکەرەوەیە.
- `ON DELETE CASCADE` لەگەڵ `FORCE ROW LEVEL SECURITY` کار دەکات (تاقیکراوەتەوە).

## ٩. بۆ production (RLS)

- **سڕینەوەی tenant تەنها بە ئەدمین.** `app_runtime` هیچ مافی `INSERT`/`UPDATE`/`DELETE` ی `tenants` ی نییە.
- migration ی RLS ڕۆڵی `app_runtime` دروست دەکات بە `NOLOGIN` ئەگەر نەبێت. `LOGIN` و پاسوۆرد لە دەرەوەی migration بەڕێوە دەبرێن (پاسوۆرد نابێت لە Git دا بێت).
- **ڕۆڵ دروستکردن لەناو migration پێویستی بە `CREATEROLE` هەیە.** لەسەر ماکەکە و CI ئەمە کار دەکات چونکە ڕۆڵی migration superuser ە. لە production دا ئەگەر ڕۆڵی migration superuser نەبێت، دەبێت `app_runtime` پێشتر دروست بکرێت.
- ڕۆڵی `app_runtime` ناتوانێت `CREATE` بکات لەناو `public` (پشکنراوە).

## ١٠. JWT و پاسوۆرد

- **`HS256` و یەک `JWT_SECRET`:** بەسە بۆ یەک باکئێند. ئەگەر چەند سێرڤیس token بپشکنن، دەبێت بگۆڕدرێت بۆ `RS256`.
- **`alg=none`:** `decode_access_token` بە ڕوونی `algorithms=["HS256"]` دەنێرێت. بەڵام ئەو شکاندنەی `"none"` ی دەدایە لیستەکە هیچ تێستێکی نەشکاند. گریمانەمان ئەوەیە PyJWT بەخۆی `none` ڕەت دەکاتەوە کاتێک key هەبێت، بەڵام **ئەمە نەپشکنراوە**.
- **`jti` بێ denylist:** ناسنامەی token هەیە، بەڵام هیچ token ێک ناتوانرێت هەڵبوەشێنرێتەوە. تەنها بەسەرچوونی 15 خولەک.
- **`refresh token` نییە.**
- **`tid` لە token دایە:** ئەگەر بەکارهێنەر بگوازرێتەوە یان tenant بسڕدرێتەوە، token ی کۆن تا 15 خولەک `tid` ی کۆن دەهێڵێتەوە.
- **پارامێتەرەکانی `argon2id` گریمانەی argon2-cffi ن.** پێش production دەبێت بەپێی ڕێنمایی OWASP و سەرچاوەی سێرڤەر پشکنرێن.
- گۆڕینی `JWT_SECRET` هەموو token ەکان بەتاڵ دەکاتەوە.
- `JWT_SECRET` لە `.env` دایە و لە Git دا نییە. لە CI نرخی ساختە بەکاردێت.

## ١١. باکئێندی Compose و پشکنینی دەستی

- بۆ باکئێند هەمیشە `up -d --build --no-deps --force-recreate backend` بەکاربهێنە. `--no-recreate` container ی کۆن بەکاردێنێتەوە و ئیمیجی نوێ نابینێت.
- `docker compose exec -e H=...` پێویستە بۆ گۆڕاوەی ناو container؛ `env=` ی Python تەنها ماکەکە دەگۆڕێت.
- `ai_platform` (گەشەپێدان) بەکارهێنەری `dev@x.com` و `dev2@x.com` ی تێدایە (tenant ی `dev` و `dev2`) بۆ پشکنینی دەستی. پاسوۆردەکە ساختەیە و تەنها بۆ گەشەپێدانە.
- پشکنینی دەستی سەلماندی: login و `/me` لەگەڵ `app_runtime` ی ڕاستەقینە کار دەکەن، و ٢٠٠ داواکاری هاوکات (٨ thread) بۆ دوو tenant هیچ تێکەڵبوونیان نەبوو.
- **`/auth/login` rate limiting ی نییە** و بەرامبەر brute-force بێ پارێزەرە. پێش production پێویستە.
- `admin_engine` هێشتا بەکارنایەت و لە shutdown ی `main.py` دا `dispose` ناکرێت.
- dummy hash ی timing لە login دا بە تێست نەپارێزراوە.

## ١٢. Redis و rate limiting

- Redis لە `docker-compose.redis.yml` ە، لەسەر `127.0.0.1:6380`، بە پاسوۆرد (`REDIS_PASSWORD` لە `.env`)، بێ persistence.
- db 0 بۆ گەشەپێدان، db 15 بۆ تێستەکان. fixture ی `redis_client` تەنها db 15 `FLUSHDB` دەکات و ئەگەر db ی تر بوو `pytest.exit` دەکات.
- لە CI، Redis بە `docker run` دەستپێ دەکات (نەک service container) چونکە service container ناتوانێت `--requirepass` بدات.
- `/auth/login`: ٥ هەوڵی شکستخواردوو بۆ هەر `(slug, email)` و ٢٠ بۆ هەر IP لە ١٥ خولەکدا، ئینجا `429` + `Retry-After`. سەرکەوتن ژمارەی جووتەکە دەسڕێتەوە.
- **fail-closed:** ئەگەر Redis بەردەست نەبوو، `503`، و `verify_password` هەرگیز نابانگکرێت.
- کلیلەکان `rl:login:{slug}:{sha256(email)}` و `rl:login:ip:{ip}`؛ ئیمەیڵ لە Redis دا نییە.
- `expire(..., nx=True)` پەنجەرەکە ڕانەکێشێت؛ بە تێست پارێزراوە.
- **سنوور:** IP پشت proxy دەبێتە IP ی proxy (`request.client.host`)؛ `X-Forwarded-For` ساختە دەکرێت، بۆیە بەکارنەهێنراوە.
- **race چارەسەر کرا:** `login` ئێستا `reserve` بەکاردێنێت (`INCR` ی ئەتۆمی پێش پشکنینی پاسوۆرد)؛ ٣٠ داواکاری هاوکات تەنها ٥ پاسوۆرد دەپشکنن (بە تێست پارێزراوە).
- دوای سەرکەوتن `release_success` ژمارەی جووتەکە دەسڕێتەوە و یەک شوێن لە ژمارەی IP دەگەڕێنێتەوە، بۆ ئەوەی IP ی هاوبەش (NAT) بە سەرکەوتنەکان پڕ نەبێت.
- کلاینتی Redis لە `lifespan` دروست دەکرێت (`app.state.redis`) و لە shutdown دا `aclose()` دەکرێت؛ لەسەر باکئێندی Compose پشکنرا.
- **وانە:** لە zsh، `$F` بۆ چەند `-f` دابەش نابێت؛ فەرمانەکانی `docker compose` بە تەواوی بنووسە.
- **وانە:** تێستی `nx` و `check` تەنها بە شکاندنی ئەنقەست دۆزرانەوە؛ تێستی تێپەڕیو بەتەنها بەس نییە.
- **سنوور:** `release_success` `get` ئینجا `decr` دەکات؛ race ی بچووک دەتوانێت ژمارەی IP کەمێک هەڵە بکات.

## ١٣. Refresh token

- `/auth/login` ئێستا `refresh_token` یش دەدات؛ `/auth/refresh` token ی نوێ (rotation) دەدات.
- refresh token ٣٠ ڕۆژە، دەقێکی هەڕەمەکی (`token_urlsafe(32)`)ـە و تەنها `sha256` ی لە `refresh_tokens` هەڵدەگیرێت.
- هەر `rotate` بە `UPDATE ... WHERE used_at IS NULL` ی ئەتۆمی؛ ٢٠ داواکاری هاوکات تەنها یەک token ی نوێ دەدەن.
- دووبارەبەکارهێنانی token ی بەکارهاتوو هەموو خێزانەکە (`family_id`) هەڵدەوەشێنێتەوە و `401` دەدات.
- `lookup_refresh_token` فەنکشنی `SECURITY DEFINER` ە (خاوەن `app`)، تەنها `app_runtime` مافی `EXECUTE` ی هەیە؛ ئەمە تاکە شوێنە کە RLS ی `refresh_tokens` تێدەپەڕێنرێت.
- `/auth/refresh` سنووری IP ی ٦٠ لە ١٥ خولەک هەیە و fail-closed ە (`503` ئەگەر Redis نەبوو).
- `ai_platform` گەیشتە `d7a2c41e9b15`.
- **سنوور:** `logout` و denylist ی `jti` نییە؛ access token ی دزراو تا ١٥ خولەک کار دەکات.
- **سنوور:** token ی بەسەرچووی پاکنەکراوە لە `refresh_tokens` دەمێنێتەوە؛ job ی پاککردنەوە پێویستە.
- **وانە:** دەقی درێژ بۆ تێرمیناڵ دەبڕێت؛ فەرمان و فایلەکان بە بەشی کورت بنێرە.
- `POST /auth/logout` تەنها refresh token وەردەگرێت و هەموو خێزانەکە (`family_id`) هەڵدەوەشێنێتەوە؛ idempotent ە و token ی نەناسراو یش `204` دەدات (زانیاری نادات).
- logout هەمان limiter ی IP ی `/auth/refresh` بەکاردێنێت (٦٠ لە ١٥ خولەک، fail-closed).
- **سنوور:** logout تەنها refresh token هەڵدەوەشێنێتەوە؛ access token ی دزراو تا ١٥ خولەک کار دەکات تا denylist ی `jti` زیاد دەکرێت.
- `purge_expired_refresh_tokens(p_keep interval DEFAULT '7 days')` فەنکشنی `SECURITY DEFINER` ە و token ی بەسەرچووی کۆنتر لە ٧ ڕۆژ لە هەموو tenant ەکان دەسڕێتەوە، و ژمارەی سڕاوەکان دەگەڕێنێتەوە.
- مافی `EXECUTE` ی هەیە بۆ `app_runtime` (نەک `PUBLIC`)؛ زیانی ئەم مافە سنووردارە چونکە تەنها token ی بەسەرچوو دەسڕێتەوە.
- `ai_platform` گەیشتە `e3b8d52f7a40`.
- **سنوور:** هیچ job ێک فەنکشنەکە بە خول بانگ ناکات؛ پێویستە scheduler یان ڕۆڵی تایبەتی `app_janitor`.

## ١٤. RBAC

- دوو ڕۆڵ هەن: `admin` و `member`؛ ستوونی `users.role` گریمانەی `member` ە و `ck_users_role_valid` لە داتابەیس دەیپارێزێت.
- `require_admin` ڕۆڵ لە داتابەیس دەخوێنێتەوە (نەک JWT)، بۆیە گۆڕینی ڕۆڵ یەکسەر کاریگەر دەبێت.
- `member` ← `403`؛ بەکارهێنەری نەدۆزراو یان ناچالاک ← `401`؛ بێ token ← `401`.
- یەکەم admin بە SQL دیاری دەکرێت بە ڕۆڵی `app`: `UPDATE users SET role = 'admin' WHERE email = ...`.
- **سنوور:** API ێک بۆ گۆڕینی ڕۆڵ نییە و تەنها یەک route ی admin هەیە (`GET /admin/users`). ڕۆڵەکان تەنها لەناو یەک tenant دا کار دەکەن؛ RLS هێشتا جیاکەرەوەی tenant ە.

## ١٥. RAG

- پارچەکردن بە **تۆکن** (`cl100k_base`، ٥٠٠ تۆکن و ٧٥ تێکەڵبوون)، نەک پیت: دەقی کوردی نزیکەی ٤ جار خراپتر دەبێتە تۆکن (٦٤٠ پیت ≈ ٥٥١ تۆکن، بەرامبەر ٤٥٠ پیت ≈ ١٠١ تۆکن بۆ ئینگلیزی).
- ئینکۆدەری `tiktoken` لەکاتی `docker build` دا دەخرێتە ناو ئیمیج (`TIKTOKEN_CACHE_DIR=/opt/tiktoken`)؛ CI بە `--network none` دەیپشکنێت.
- `embed` بە دەستەی ١٠٠ پارچە، و هەموو دەستەکان پێش هەر نووسینێک تەواو دەبن، بۆ ئەوەی شکستی provider بەڵگەنامەی نیوەچڵ بەجێنەهێڵێت.
- `documents`/`chunks` بە RLS ی tenant (`NULLIF`، `FORCE`)، و `vector(1536)` بێ ئیندێکسی vector.
- گەڕان **ورد**ە بە cosine (`<=>`) لەناو ڕیزەکانی tenant؛ HNSW ی ڕاستەوخۆ نەکراوە چونکە فلتەری tenant دوای ئیندێکس دەکرێت و دەتوانێت ئەنجامی کەمتر لە `k` بێدەنگ بگەڕێنێتەوە. ئیندێکس تەنها دوای پێوانە (و `hnsw.iterative_scan` یان دابەشکردن بە tenant).
- `POST /documents` تەنها admin (سنووری ٢٠٠٠٠٠ پیت، `502` ئەگەر provider شکست بێنێت)؛ `GET /search` بۆ هەموو بەکارهێنەرانی tenant. هەردووک limiter ی fail-closed بۆ هەر tenant (`documents` ١٠/١٥ خولەک، `search` ٦٠/١٥ خولەک). `q` لۆگ ناکرێت.
- `app_env` (`dev`/`prod`) بێ گریمانەیە، و `embedder_provider=fake` لە prod قەدەغەیە (validator)؛ Compose گریمانەی `openai` ی هەیە.
- **سنوور:** بڕیاری DPA/UK GDPR نەدراوە؛ داتای ڕاستەقینەی کڕیار مەنێرە بۆ OpenAI. هیچ پێوانەیەکی ڕاستەقینە لەگەڵ OpenAI نەکراوە، و کوالێتی گەڕان تەنها بە کلیلی ڕاستەقینە دەپێورێت.
- **سنوور:** گەڕانی ورد بۆ tenant ی گەورە خاو دەبێت؛ پێوانە پێش ئیندێکس.

## ١٦. مۆدێلی embedding

- بڕیار: `text-embedding-3-small` (١٥٣٦ ڕەهەند). بازاڕی ئامانج بەریتانیایە و بەڵگەنامەکان زۆربەیان ئینگلیزین.
- تاقیکردنەوەی ڕاستەقینە (٦ دەقی کورت): ئینگلیزی هاوتا ٠.٥٩٨ بەرامبەر نەهاوتا -٠.٠٦٨؛ کوردی هاوتا ٠.٥٧١ بەرامبەر نەهاوتا ٠.٢٠٤؛ ئینگلیزی↔کوردی (هەمان مانا) ٠.٠٢٤.
- **سنوور:** گەڕانی نێوان زمانەکان کار ناکات، و کوردی نیوەی ئاستی ئینگلیزییە. ئەمە قبوڵکراوە چونکە کڕیارەکان ئینگلیزن.
- **سنوور:** نموونەکە زۆر بچووکە. پێش بڕیاری کۆتایی، ١٠ تا ٢٠ پرسیاری ڕاستەقینە لەسەر بەڵگەنامەی ڕاستەقینە بپێوە؛ ئەگەر کەم بوو، `text-embedding-3-large` (٣٠٧٢ ڕەهەند، پێویستی بە `halfvec` بۆ HNSW و دووبارە embedding ی هەموو داتا) بەراورد بکە.
- هەر ڕیزێک `embedding_model` هەڵدەگرێت، بۆیە گۆڕینی مۆدێل دەتوانرێت بە ڕێکخستن بکرێت.

## ١٧. denylist ی jti

- logout بە header ی `Authorization` دەنێرێت، و `jti` ی access token لە Redis (`deny:jti:{jti}`) دەنووسرێت بە TTL ی یەکسان بە ماوەی ماوەی token؛ خۆکار دەسڕێتەوە.
- هەموو route ە پارێزراوەکان لەڕێی `get_claims` دەیپشکنن؛ `get_current_user_id`، `get_current_tenant_id` و `get_tenant_session` لەسەر ئەون.
- Redis مردوو ← `503` (fail-closed)، هەم لە پشکنین و هەم لە logout.
- token ی خراپ یان بەسەرچوو لە logout بێدەنگ پشتگوێ دەخرێت (`204`).
- **سنوور:** بێ `Authorization` لە logout، access token تا ١٥ خولەک کار دەکات.
- Redis AOF ی هەیە (بەشی ٢١)؛ تەنها ≤١ چرکە لەدەست دەچێت ئەگەر Redis بە کوشتن بوەستێت.
- **سنوور:** هەر داواکارییەکی پارێزراو یەک پرسیاری Redis دەکات؛ پێوانەی دواکەوتن نەکراوە.

## ١٨. پاککردنەوەی refresh token ی بەسەرچوو

- task ی `asyncio` لە `lifespan` هەموو `purge_interval_seconds` (گریمانە ٣٦٠٠) فەنکشنی `purge_expired_refresh_tokens()` بانگ دەکات؛ `purge_enabled=false` ڕایدەگرێت.
- قفڵی Redis (`purge:lock`، `SET NX EX`، TTL کەمتر لە خولەکە) وا دەکات تەنها یەک ڕەپلیکا لە هەر خولێکدا ڕابکات.
- **fail-open بە مەبەست:** هەر هەڵەیەک (Redis، Postgres) لۆگ دەکرێت و خولی دواتر هەوڵ دەداتەوە؛ ئەپ ناوەستێنێت، پێچەوانەی limiter ەکان. `DELETE` idempotent ە.
- پشکنراوە لەسەر Compose: ڕیزی ٣٠ ڕۆژ کۆن سڕایەوە و لۆگی `purged 1` دەرکەوت.
- Redis AOF ی هەیە (بەشی ٢١)؛ تەنها ≤١ چرکە لەدەست دەچێت ئەگەر Redis بە کوشتن بوەستێت.
- **سنوور:** `lifespan` تێستی ڕاستەوخۆی نییە.

## ١٩. دروستکردنی tenant (CLI)

- `python -m app.cli create-tenant --name ... --slug ... --admin-email ...` تەنها بۆ خاوەنی پلاتفۆرمە؛ self-signup نییە بە مەبەست (ڕووبەری ئەمنی کەمتر: نە spam، نە abuse).
- وشەی نهێنی بە `getpass` دوو جار دەپرسرێت (هەرگیز argument یان env)؛ کەمترین درێژی ١٢ پیت؛ بە argon2id hash دەکرێت و چاپ ناکرێت.
- tenant و یەکەم admin لەناو یەک transaction بە `admin_engine` دەنووسرێن؛ `slug` ی دووبارە یان داتای خراپ هیچ نانووسێت.
- پشکنراوە لەسەر `ai_platform`: tenant و admin دروست بوون و پاشان سڕانەوە.
- **سنوور:** API ی گۆڕینی ڕۆڵ و زیادکردنی بەکارهێنەری دووەم نییە؛ ئێستا بە SQL.
- **سنوور:** `slug` دوای دروستکردن ناگۆڕدرێت (لە login دا بەکاردێت).

## ٢٠. بەڕێوەبردنی بەکارهێنەر

- `POST /admin/users` و `PATCH /admin/users/{id}` تەنها بۆ admin (`require_admin`)؛ `tenant_id` هەمیشە لە token دێت، هەرگیز لە داواکاری؛ RLS `WITH CHECK` دووەم پاسەوانە.
- admin ی چالاکی کۆتایی ناتوانێت خۆی دابگرێت یان ببێت بە member (`409`)؛ هەموو admin ە چالاکەکان بە `ORDER BY id FOR UPDATE` قفڵ دەکرێن، بۆ ئەوەی deadlock و race نەبێت (بە تێستی دوو-connection پشتڕاستکراوە).
- ناچالاککردن refresh token ەکانی بەکارهێنەر هەڵدەوەشێنێتەوە و `deny:user:{id}` (TTL ٩٠٠ چرکە) لە Redis دەنووسێت؛ `get_claims` هەم `jti` و هەم بەکارهێنەر دەپشکنێت. دووبارە چالاککردن کلیلەکە دەسڕێتەوە.
- Redis مردوو لە `PATCH` ← `503` و DB rollback دەبێت (تێست: `is_active` هەر `true` ماوە).
- `POST` limiter ی هەیە (`admin_users`، ٢٠/١٥ خولەک بۆ هەر tenant، fail-closed) چونکە argon2id گرانە.
- `PATCH` یش limiter ی هەیە (`admin_patch`، ١٢٠/١٥ خولەک بۆ هەر tenant، fail-closed)، چونکە هەر گۆڕانکارییەک هەموو admin ەکان قفڵ دەکات.
- Redis AOF ی هەیە (بەشی ٢١)؛ تەنها ≤١ چرکە لەدەست دەچێت ئەگەر Redis بە کوشتن بوەستێت.
- **سنوور:** لەسەر Compose نەپشکنراوە.

## ٢١. Redis persistence

- `--appendonly yes --appendfsync everysec` و volume ی `redis-data` لەسەر `/data`؛ denylist و قفڵی purge لە restart ی Redis دەمێننەوە.
- پشکنراوە: کلیلێک نووسرا، Redis restart کرا، کلیلەکە مایەوە.
- **سنوور:** `everysec` تا ≤١ چرکە لەدەست دەدات ئەگەر Redis بە کوشتن بوەستێت؛ هەر کلیلێک TTL ی هەیە و بەسەردەچێت.
- **سنوور:** `docker compose down -v` volume دەسڕێتەوە.

## ٢٢. backup ی Postgres

- `scripts/backup.sh [db]` بە `pg_dump -Fc` فایلێک لە `backups/` دەنووسێت (٠٦٠٠، لە `.gitignore`، ٧ دانەی کۆتایی دەمێننەوە).
- `scripts/restore_check.sh [db]` دوایین dump دەگەڕێنێتەوە بۆ داتابەیسی کاتی `restore_check`، ژمارەی `tenants`/`users`/`chunks` بەراورد دەکات و دەیسڕێتەوە. پشکنراوە: `2,2,1` = `2,2,1`.
- **سنوور:** dump ی تاکە-داتابەیس ڕۆڵەکان ناگرێت؛ سێرڤەری گەڕاندنەوە دەبێت migration ەکان پێشتر ڕۆڵی `app_runtime` یان دروست کردبێت.
- **سنوور:** backup تەنها لۆکاڵە (هەمان ماشین). بێ کۆپیی ئۆف-سایت، شفرەکردن، و خولی خۆکار بەرهەمهێنان پارێزراو نییە.
- **سنوور:** `xargs -r` لە macOS نییە؛ ئەگەر سڕینەوەی کۆنەکان نەکرا، لەسەر لینوکس کار دەکات.

## ٢٣. IP ی کڕیار پشت proxy

- uvicorn `X-Forwarded-For` تەنها لە hostی ڕێکخراو (`FORWARDED_ALLOW_IPS`، IP، CIDR، یان لیستی بە کۆما) دەخوێنێتەوە؛ گریمانە `127.0.0.1`. لە دواوە دەخوێنێتەوە و یەکەم host ی نامتمانەپێکراو وەردەگرێت.
- `*` لە `app_env=prod` قەدەغەیە و CIDR ی نادروست ڕەتدەکرێتەوە (uvicorn خۆی بێدەنگ دەیکاتە literal).
- **ئەرکی proxy:** `X-Forwarded-For` ی هاتوو بنووسێتەوە، نەک زیادی بکات.
- **سنوور:** `FORWARDED_ALLOW_IPS` لە ژینگەی پرۆسە دەخوێندرێتەوە (Compose)، نەک `.env`؛ دەبێت هەردووکیان یەکسان بن.
- **سنوور:** تێستەکان uvicorn تاقی دەکەنەوە؛ ئەگەر کەسێک `CMD` بگۆڕێت بۆ `--no-proxy-headers`، هیچ تێستێک نایگرێت.
- **سنوور:** login هێشتا token لە body دەگەڕێنێتەوە و cookie یش دادەنێت (دوای cookie auth)؛ Frontend دەبێت هەرگیز body نەخوێنێتەوە.

## ٢٤. cookie auth

- login/refresh سێ cookie دادەنێن: `access_token` و `refresh_token` (`HttpOnly`، `SameSite=Strict`)، و `csrf_token` (بێ `HttpOnly`). `Secure` تەنها لە prod. `refresh_token` لەسەر `cookie_auth_path` (گریمانە `/auth`، لە prod `/api/auth`).
- `get_claims`: Bearer یەکەم، دەنا cookie. ئەگەر cookie بوو، `POST/PUT/PATCH/DELETE` پێویستی بە `X-CSRF-Token` ی یەکسان بە cookie ی `csrf_token` هەیە (`compare_digest`)؛ Bearer پێویستی نییە.
- refresh و logout لە cookie دەخوێننەوە ئەگەر body بەتاڵ بێت؛ CSRF تەنها بۆ cookie. logout هەمیشە cookie ەکان دەسڕێتەوە و `jti` ی access cookie deny دەکات.
- refresh ی شکستخوارد بە cookie `JSONResponse(401)` ی ڕاستەوخۆ دەگەڕێنێتەوە، چونکە `raise HTTPException` `Set-Cookie` ی سڕینەوە فڕێ دەدات (بە تێست دۆزرایەوە).
- **سنوور:** login هێشتا token لە body یش دەگەڕێنێتەوە؛ Frontend دەبێت هەرگیز نەیخوێنێتەوە، دەنا `HttpOnly` بێ بەها دەبێت.
- **سنوور:** `cookie_auth_path` ی هەڵە (proxy) بێدەنگ refresh دەشکێنێت؛ دەبێت لە production بپشکنرێت.
- **سنوور:** `compare_digest` بە خوێندنەوەی کۆد پارێزراوە، نەک تێست.

## ٢٥. load test ی گەڕان

- داتا: tenant ی `big` بە ١٠٠٠٠٠ پارچە و ٢٠ tenant ی بچووک بە ٢٠٠، vectorی هەڕەمەکی ١٥٣٦ ڕەهەند؛ داتابەیسی جیا (سڕایەوە).
- **exact** (بێ ئیندێکسی vector): `big` ≈ ٦٩٧ ms (Parallel Seq Scan)، `small5` ≈ ٢.٣ ms (Index Scan لەسەر `ix_chunks_tenant_id`)؛ recall ١٠٠٪. گەشە هێڵییە: ≈ ٣.٥ چرکە بۆ ٥٠٠ هەزار.
- **HNSW** (`vector_cosine_ops`): دروستکردن ٧ خولەک بۆ ١٠٤ هەزار vector، ٨١٣ MB (٥١٢ MB `maintenance_work_mem`، parallel ڕاگیراو چونکە `/dev/shm` ی Docker (٦٤ MB) بەس نەبوو؛ بۆ production `shm_size` پێویستە).
- پێوانەی recall: `big` لە ١٠ دا ٣ (ef 40)، ١٠ (ef 100)، ٥ (ef 400)، ٧ (ef 1000)، `small5` ١٠ لە ١٠ (planner خۆی ئیندێکسی `tenant_id` هەڵبژارد).
- **بڕیار:** HNSW زیاد نەکرا؛ exact بۆ قۆناغی ئێستا بەسە.
- **سنوور:** ئەنجامی recall ناتەبایە (ef بەرز نەبووە باشتر) و دەرەنجامی نییە: یەک پرسیار تەنها، داتای هەڕەمەکی (curse of dimensionality) و embeddingی ڕاستەقینە جیاوازە. ناتوانرێت لەسەر HNSW هیچ بڕیارێک لەم داتایە بدرێت.
- **سنوور:** ڕەفتاری planner بۆ tenant ی بچووک بە ئامارەوە بەستراوە و پێشبینیکراو نییە.
- **دووبارە پێوانە بکە** کاتێک tenant ێک ≳ ٣٠٠ هەزار پارچەی هەبوو: ١٠٠+ پرسیار، داتای ڕاستەقینە، `hnsw.iterative_scan`.
- ژمارەکان لەسەر ماکی گەشەپێدانن، نەک Azure.

## ٢٦. Caddy، TLS و prod

- `docker-compose.proxy.yml` + `deploy/Caddyfile`: Caddy لەسەر `https://localhost:8443` (`tls internal`)، `/api/*` بۆ backend بە لابردنی پێشگر، و `X-Forwarded-For` دەنووسێتەوە.
- network ی `app_net` (`172.28.0.0/16`)؛ backend `FORWARDED_ALLOW_IPS=172.28.0.0/16` و `COOKIE_AUTH_PATH=/api/auth`؛ Postgres `shm_size: 1gb`.
- پشکنراوە لەگەڵ `APP_ENV=prod`: ئەپ دەستی پێکرد؛ `fake` لە prod ڕەتکرایەوە؛ login بە Caddy سێ cookie بە `Secure`؛ `X-Forwarded-For: 6.6.6.6` ی ساختە پشتگوێ خرا؛ refresh cookie بە `Path=/api/auth`.
- `Caddyfile` بێ ناوی هۆست (`:8443`) بڕوانامەی TLS دروست نەکرد؛ دەبێت `localhost:8443` بێت.
- **سنوور:** `172.28.0.1` gateway ی Docker Desktop ە، نەک IP ی ڕاستەقینەی کڕیار؛ لە Azure نەپشکنراوە.
- **سنوور:** `tls internal` تەنها بۆ تاقیکردنەوەی لۆکاڵە؛ production بڕوانامەی ڕاستەقینەی پێویستە (ناوی دۆمەین).
- **سنوور:** backend هێشتا `127.0.0.1:8001` ی بڵاوکراوەتەوە لە `docker-compose.backend.yml`؛ لە production دەبێت لابچێت.
- **سنوور:** `.env` ی لۆکاڵ `EMBEDDER_PROVIDER=fake` ی تێدایە؛ بۆ prod دەبێت `openai` بێت.

## ٢٧. Frontend (Vite + React + TS)

- پەڕەکان: Login، Search، Upload (admin)، Users (admin)، Layout بە مێنو و Log out. Caddy فایلەکانی `frontend/dist` ڕادەگرێت و `/api` دەنێرێتە backend.
- ئەمنی: هیچ token ێک لە `localStorage`/`sessionStorage` نییە (ESLint قەدەغەی کردووە و CI دەیگرێت، بە PR ی ئەنقەست سەلمێنراوە)؛ `dangerouslySetInnerHTML` و `innerHTML` قەدەغەن؛ ئەنجامی گەڕان وەک دەق نیشان دەدرێت؛ `X-CSRF-Token` لە cookie؛ پەیامی هەڵە هەرگیز دەقی سێرڤەر نییە، تەنها کۆدی ناسراو.
- `api.ts`: دوای `401` یەک refresh (هاوبەش بۆ چەند داواکاری هاوکات) و یەک دووبارەکردنەوە؛ `/auth/*` refresh ناکات.
- پشکنراوە لە Chrome ی ڕاستەقینە: login، `access_token`/`csrf_token` بە `Secure`، Local/Session storage بەتاڵ، و `refresh_token` بە `Path=/api/auth` (بە فەرمانی Python).
- **سنوور:** login هێشتا token لە body یش دەگەڕێنێتەوە؛ frontend نایخوێنێتەوە.
- **سنوور:** `tls internal` بڕوانامەی خۆواژۆکراوە؛ لە براوزەر دەبێت قبوڵ بکرێت. production بڕوانامەی ڕاستەقینەی دەوێت.
- **سنوور:** هەڵەی تۆڕ لە login وەک 'Something went wrong' دەردەکەوێت.
- **سنوور:** UI ی ڕووت (بێ CSS)؛ دیزاین دواتر.
- **سنوور:** Upload/Search/Users بە داتای ڕاستەقینە لە براوزەر هێشتا نەپشکنراون (تەنها تێستی unit).

## ٢٨. دیزاین و ناوی بەرهەم

- ناو: **Knowledge Search** (`frontend/src/brand.ts`). Tailwind، ڕەنگی سپی و شین، responsive لە مۆبایل تا دێسکتۆپ.
- پشکنراوە لە Chrome ی ڕاستەقینە: login، refresh ی خۆکار، logout، Upload ← embedding ← Search (Score 0.684)، مێنوی admin.
- **بڕیار:** Upload ی تێکست جێگیرە؛ پاشان `.txt`/`.md`، `.docx`، PDF ی دەقی. Excel، ئیمەیڵ و OCR دواتر. سنوور ٢٠٠ هەزار پیت.
- **سنوور:** لە مۆبایل لیستی Users خشتەی سکرۆڵکراوە (نەک کارت).
- **سنوور:** `RequireAdmin` ئێستا `loading` ڕادەگرێت، بەڵام ڕاستەوخۆ کردنەوەی `/upload` بە براوزەری ڕاستەقینە دووبارە نەپشکنراوەتەوە.
- **سنوور:** UI ئینگلیزی تەنهایە؛ هیچ پشکنینێکی دەستڕاگەیشتن (accessibility) نەکراوە جگە لە `aria-label`/`aria-expanded` ی مێنو.

## ٢٩. `/ask` (RAG تەواو)

- `POST /ask`: embedding ← گەڕان ← فلتەری score ← پرۆمپت ← مۆدێل ← وەڵام + سەرچاوە (ناوی بەڵگەنامە، chunk، score)، بێ دەقی پارچە.
- پرۆمپتی ئەمن: دەقی بەڵگەنامە و پرسیار وەک داتا، `<`/`>` neutralize دەکرێن؛ پەیامی نەدۆزرایەوە: 'Sorry, I couldn't find this information.' بێ بانگکردنی LLM.
- limiter ی `ask` (١٠ لە ١٥ خولەک بۆ هەر tenant)؛ `k` ≤ `ask_max_k`؛ `LLMError`/`EmbeddingError` ← `502`.
- پشکنراوە لە براوزەری ڕاستەقینە بە OpenAI: وەڵامی ڕاستەقینە، یەک سەرچاوە (score 0.547 و 0.405).
- **سنوور:** `ask_min_score=0.25` لەسەر چەند نموونەیەکی ئینگلیزی هەڵبژێردراوە؛ دەبێت لەسەر ١٠-٢٠ پرسیاری ڕاستەقینە بپێورێت.
- **سنوور:** داتا بۆ OpenAI (ئەمریکا) دەچێت تا Azure UK South و DPA؛ نابێت داتای ڕاستەقینەی کڕیار بنێردرێت پێش ئەوە.
- **سنوور:** پرۆمپتی injection بە تێستی یەکەی پاراستراوە، نەک بە مۆدێلی ڕاستەقینە؛ تێستی ئەو مۆدێلە بە بەڵگەنامەی زیانبەخش دواتر.
- **سنوور:** تێچووی هەر پرسیارێک لەسەر OpenAI ە؛ بودجەی مانگانە بۆ هەر tenant نییە.
- **سنوور:** UI تەنها ئینگلیزییە؛ بێ stream و بێ مێژووی گفتوگۆ.

## ٣٠. Upload ی فایل (`.txt`، `.md`، `.docx`)

- `POST /documents/file` (admin): تەنها `.txt`/`.md`/`.docx`، سنووری ٢ MB (خوێندنەوە بە `read(MAX+1)`)، UTF-8 ی ڕەق، سنووری ٢٠٠ هەزار پیت.
- `.docx`: `services/extract.py`؛ پشکنینی ZIP (ژمارەی بەشەکان، کۆی قەبارەی کراوەکراو لە header، و خوێندنەوەی ڕاستەقینە بە سنوور) و `defusedxml` دژی entity expansion؛ تەنها دەق دەرهێنرێت.
- UI: تابی Text/File، `accept` و ڕێنمایی، پەیامی سەلامەت بۆ `413`/`415`/`422`.
- پشکنراوە لە براوزەری ڕاستەقینە بە `.txt` و CV ی `.docx` (Ask وەڵامی دروستی دا).
- **بڕیار:** PDF و OCR بە feature flag (`ENABLE_PDF`/`ENABLE_OCR`) لە هەمان کۆد، نەک دوو کۆپی؛ بەرهەمی ١ بێ ئەوان.
- **بڕیار:** ویجێتی گشتی (بۆ بەکارهێنەری نەناسراو) دواخرا بۆ بەرهەمی ٣، تا بودجەی مانگانە، visibility ی بەڵگەنامە، origin allowlist و ڕاوێژی GDPR هەبن.
- **پلانی بەرهەمی ١ (ماوە):** لیستی بەڵگەنامە + `visibility` ← سڕینەوە (UK GDPR) ← بودجەی مانگانە بۆ tenant ← لابردنی توکن لە body ی login ← مێژووی چات و white-label.
- **سنوور:** `ask_min_score=0.25` لەسەر داتای ڕاستەقینە نەپێوراوە (CV ی docx score 0.279 هێنا، زۆر نزیک).
- **سنوور:** وەشانی Node 20 ی `actions/setup-node@v4` لە CI ئاگادارکردنەوە دەدات.

## ٣١. بودجە، بەکارهێنان، سڕینەوە و ئەمنی login

- بودجەی ڕەقی مانگانە: `usage` (RLS، بێ DELETE بۆ app_runtime)، `reserve_question` ئەتۆمی (`ON CONFLICT ... WHERE questions < limit`)، `429 budget_exceeded`؛ `NOT_FOUND` و شکستی provider ناژمێردرێن؛ مانگ بە UTC.
- `GET /usage` (admin) و دێڕی "Questions this month" لە Ask؛ token ی LLM لە پشت پەردە تۆمار دەکرێت (`last_usage`).
- `GET /documents` و `DELETE /documents/{id}` (admin، chunks بە CASCADE) و پەڕەی Documents بە دوو قۆناغی سڕینەوە.
- `.docx`: `defusedxml`، سنووری ZIP، و خوێندنەوەی بە سنوور.
- `login_returns_tokens`: لە prod دەبێت `false` (validator)؛ پشتڕاستکراوە بە براوزەر: login بێ توکن، refresh بە cookie.
- **سنوور:** قفڵی ڕیزی `usage` تا کۆتایی request دەمێنێتەوە، بۆیە پرسیارە هاوکاتەکانی هەمان tenant یەک بەدوای یەک دەڕۆن.
- **سنوور:** `last_usage` لەسەر نموونەی هاوبەشی LLM ە و لە هاوکاتیدا ڕەنگە تێکەڵ بێت (تەنها بۆ تۆمار).
- **سنوور:** audit log بۆ سڕینەوە نییە؛ بەڵگەنامە کۆنەکان `source_type`/`char_count` یان نییە.
- **ماوە:** audit log، PDF/OCR بە feature flag، مێژووی چات، ویجێتی گشتی (دواخراو).

## ٣٢. تۆماری چالاکی (audit log)

- `audit_log` (RLS، `GRANT SELECT, INSERT` تەنها، واتە ئەپ ناتوانێت تۆمار بگۆڕێت یان بسڕێتەوە)؛ `DELETE /documents/{id}` تۆمار لە هەمان transaction دەنووسێت (کێ، کەی، ناوی بەڵگەنامە)، و `404` تۆمار نانووسێت.
- `GET /audit` (admin، ٢٠٠ی کۆتایی، نوێترین سەرەتا) بە `LEFT JOIN users` بۆ ئیمەیل؛ بەکارهێنەری نەماو ← `null` ← "Deleted user".
- پەڕەی Activity (admin)؛ پشتڕاستکراوە بە براوزەر: سڕینەوەی `office` ← ڕیزی Activity.
- **سنوور:** تەنها سڕینەوەی بەڵگەنامە تۆمار دەکرێت؛ login، upload، گۆڕینی بەکارهێنەر و پرسیار نا.
- **سنوور:** سڕینەوە پێش ئەم قۆناغە تۆمار نەکراون.
- **سنوور:** هیچ پاراستنێک نییە بۆ ئەوەی خاوەنی DB یان superuser تۆمار بگۆڕێت؛ ئەمە تەنها لە ئاستی ڕۆڵی ئەپە.
- **سنوور:** تۆمار هەرگیز ناسڕدرێتەوە تا tenant بسڕدرێتەوە (CASCADE)؛ سیاسەتی ماوە (retention) دیاری نەکراوە.
