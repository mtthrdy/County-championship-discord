# Historical county records

## Scope

This dataset is for **county first-class records**, not County Championship-only records. A county's first-class history can include first-class matches outside the Championship. Keep this scope visible anywhere these records are displayed.

Do not compare a Championship-only season total with a county first-class career record as though the scopes match. The current Go Well Cricsheet feed is competition-specific; a live "closing in on the record" calculation needs a matching first-class career total for the active player.

## Source discovery

`source_registry.json` records the Wikipedia county first-class record pages listed in Wikipedia's central [Lists of cricket records](https://en.wikipedia.org/wiki/Lists_of_cricket_records) index. The registry deliberately leaves unsupported counties unresolved rather than guessing page URLs or inventing data.

A listed page is not a guarantee that every desired statistic is present, current, or independently verified. Some pages are incomplete or stale. Each imported record must be checked individually.

## Record data contract

Store one row per player, county, record category, and scope. Recommended fields:

- `county`: canonical county name
- `competition_scope`: always `first-class` for this dataset
- `category`: e.g. `career_runs`, `career_hundreds`, `career_wickets`, `career_catches`, `career_appearances`
- `rank`: integer rank on the source page, if supplied
- `player_name`: full name as printed by the source
- `value`: numeric record value
- `unit`: runs, hundreds, wickets, catches, or matches
- `qualification_note`: source's qualification threshold, if supplied
- `source_url`: exact page used
- `source_page_title`: page title
- `source_last_updated`: page's stated update date, if present
- `retrieved_at`: ISO date the ingestion job fetched the page
- `verification_status`: `unverified`, `checked`, or `disputed`
- `verification_note`: concise explanation, including any conflicting source

Never turn a missing value into zero. Preserve source qualification notes and distinguish career, season, innings, and match records.

## Ingestion and display rules

1. Discover pages from the central index, then compare with the explicit registry.
2. Parse only known individual record sections. Do not ingest team-v-opposition playing records as player records.
3. Keep raw source text or a source snapshot alongside normalized output for auditability.
4. Validate numeric values and player names; send changed or ambiguous rows for review rather than silently overwriting them.
5. Do not promote a page's values to verified status solely because they appear on Wikipedia.
6. Display source attribution and the last checked date beside historical record tables.
7. Do not calculate active-player proximity to a career record until a same-scope first-class career-stat feed is available.

## Reuse and attribution

Wikipedia text is generally available under CC BY-SA. Reused material must retain attribution and comply with the applicable share-alike terms. This does not grant a separate licence to redistribute third-party databases cited by Wikipedia. Keep source attribution with every record and review the licence of any non-Wikipedia fallback source before reuse.
