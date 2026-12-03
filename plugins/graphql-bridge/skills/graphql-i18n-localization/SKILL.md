---
name: graphql-i18n-localization
description: "Build GraphQL Localization (i18n) microservices and field resolvers with BCP-47 locale fallback chains, SHA-256 translatableContentDigest staleness tracking, Vary cache safety, and batched DataLoader lookups."
---

# GraphQL Localization (`i18n`) Microservice Architecture

Serve human-language translations across `Product`, `Category`, `Notification`, and CMS types without duplicating `title_fr`, `title_es`, `title_de` columns across every microservice database.

---

## 1. SHA-256 `translatableContentDigest` Staleness Architecture

Model localized content using cryptographic source digests (the proven Shopify `TranslatableResource` pattern):
1. **Primary Service Owns Default Locale Only**: `catalog-service` stores `Product { id, title, description }` in the default locale (`en-US`).
2. **Localization Service Stores Digest-Bound Translations**:
   - Schema: `(resource_gid, field_key, locale, market_id, translated_value, source_sha256_digest, updated_at)`.
   - `source_sha256_digest = sha256(utf8(primary_source_text))`.
3. **Automatic `outdated` Detection**:
   - When `Product.title` changes in `catalog-service` (emitted over Dapr Pub/Sub / Kafka CDC), `sha256(new_title) != stored.source_sha256_digest` immediately marks existing translations `outdated: true` and triggers async human/LLM re-translation workflows!

## 2. Deterministic BCP-47 Fallback Chain + Batched `DataLoader`

Resolve translations in one batched round-trip (`(resource_gid, locale)` -> Dapr State / Redis / Postgres) with deterministic fallback:
`fr-CA (market CA)` -> `fr-CA` -> `fr` -> `defaultLocale (en-US)`.

## 3. CDN & Persisted-Query Cache Safety (`GQL-I18N-001`)

- **Prefer Explicit GraphQL Variables (`$locale: Locale!`)** over implicit `Accept-Language` headers when using Automatic Persisted Queries (APQ) or CDN response caching so the locale is part of the GraphQL cache key automatically.
- If reading `Accept-Language` from HTTP headers, **always** emit `Vary: Accept-Language` on HTTP responses so shared caches never serve `fr-CA` payloads to `en-US` callers.
