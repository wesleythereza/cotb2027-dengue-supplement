# Supplementary material — Systematic mapping of AI and digital data in dengue, COVID-19 and influenza surveillance (501 studies, 2019–2026) — version 8 (article v8)

Anonymous supplementary material for the blind-reviewed submission to Computer on the Beach 2027 (main track, full paper). No author names, affiliations, institutions or funding information appear in this package. The full reference of the prior mapping study (2026) is withheld here to preserve double-blind review and will be included in the camera-ready version.

## Contents

| File | What it is |
|---|---|
| `README.md` (this file) | Contents, search strings, PRISMA flow and methods notes |
| `extracao_triagem_v8.csv` | Final corpus (v8): 501 studies (E01–E505, except E89–E92, provisional Group B, not counted). Region filled for all 78 studies that had no value in v4; core objectives filled by rule (see `estatisticas_v8.json` for the divergence note on 5 dengue studies + E48). Columns: base, id, title, authors, year, DOI, disease, objective, sources, techniques, metrics, validation, region, full-text, abstract-verified, origin |
| `triagem-ieee-1626.csv` | Complete screening of the 1,626 native IEEE Xplore records (2019–2026), title/abstract, with decision and criterion per record |
| `triagem-lilacs-64.csv` | Complete screening of the 64 LILACS records (34 PT + 30 EN, 52 unique after deduplication) |
| `triagem-pubmed-redo.csv` | Screening of the 162 records of the redone PubMed search (T1, Dec 2026) |
| `triagem-scielo.csv` | Screening of the SciELO records (30 EN / 22 PT native counts, 11 screened nominally) |
| `triagem-acm.csv` | Screening of the ACM records (supplementary search via OpenAlex proxy, 166 records) |
| `pubmed-variantes-testadas.csv` | The 30 PubMed string variants tested for reproducibility of the original search, with totals and corpus coverage |
| `amostra-cega-vi.csv`, `decisoes-avaliador2-vi.csv`, `concordancia-vi.csv` | Blind sample (n = 150), decisions of the synthetic second evaluator, and human-vs-synthetic agreement (Cohen's κ = 0.889, 95% CI 0.79–0.98) |
| `regenerar_estatisticas_v8.py` | Single script that regenerates **all** numbers in the article (v8) from `extracao_triagem_v8.csv` and the screening files — no hard-coded result numbers |
| `estatisticas_v8.json` | Output of the regeneration script: all key numbers of the article (v8), including Fisher/Holm p-values |
| `rechecagem_regra_ieee_v8.csv` | Independent recheck of a random sample of 180 of the 823 automatic-rule exclusions in the IEEE title screening (seed 20261206), screened blind by title by an agent (not human); 9 possible false negatives, 6 confirmed by abstract |

## Search strings

**PubMed/MEDLINE — original string (prior mapping, 21/08/2026), no field tags, no MeSH:**

> ("artificial intelligence" OR "machine learning" OR "deep learning" OR "neural network" OR "data mining" OR "predictive model") AND (dengue OR "COVID-19" OR influenza OR "influenza-like illness" OR epidemic OR outbreak) AND ("digital data" OR "Google Trends" OR "social media" OR "search engine" OR mobility OR climate OR surveillance OR forecasting OR nowcasting OR "early warning")

Exact string in All Fields returns 39,735 records (pdat 2019–2026), not the original 211 — the original search is not exactly reproducible from the recorded string. The closest variant of 30 tested (X1: all terms in [Title], without "epidemic/outbreak", entry up to 21/08/2026) returns 212. The auditable reference search adopted for the redo is the minimal documented adaptation T1 — all terms in [Title/Abstract] — returning 2,985 records and covering 61 of the 64 core studies with a PMID. See `pubmed-variantes-testadas.csv`.

**IEEE Xplore — native search (05/12/2026), 2019–2026:**

> ("artificial intelligence" OR "machine learning" OR "deep learning") AND (dengue OR "COVID-19" OR influenza) AND (surveillance OR forecasting OR "early warning" OR "Google Trends" OR mobility OR climate)

1,626 records (1,324 conferences, 236 journals, 43 book chapters, 21 magazines, 2 early access). The full list was transcribed manually, page by page (100/page, 17 pages), because export requires an IEEE account. All 1,626 titles were screened.

**SciELO — native counts from the browser (05–06/12/2026):** English interface 30 records, Portuguese interface 22 records; 11 screened nominally, 2 included (E66–E67).

**LILACS via BVS (06/12/2026):** Portuguese string — ("inteligência artificial" OR "machine learning" OR "aprendizado de máquina") AND (dengue OR COVID-19 OR influenza) AND (vigilância OR previsão OR "Google Trends" OR "redes sociais" OR mobilidade OR clima) — 34 records; English string, same logic — 30 records; 52 unique after deduplication; 3 included (E503–E505).

**ACM Digital Library — supplementary search via OpenAlex proxy** (title/abstract + date filters are a Premium feature in the Basic Edition): 166 records screened, 31 unique studies after deduplication (E117–E147).

## PRISMA flow (real counts)

| Base | Retrieved | Screened | Included (firm) |
|---|---|---|---|
| PubMed — main search (21/08/2026) | 211 | 205 | 65 (E01–E65) |
| PubMed — redo T1 (06/12/2026) | 2,985 | 162 | 19 (E70–E88) |
| SciELO | 30 EN / 22 PT | 11 | 2 (E66–E67) |
| IEEE Xplore (native) | 1,626 | 1,626 | 345 |
| IEEE via Crossref (complementary) | — | — | 36 |
| LILACS | 52 unique | 52 | 3 (E503–E505) |
| ACM (supplementary) | 166 | 166 | 31 (E117–E147) |
| **Total** | **5,092 unique identified** | **2,222** | **501** |

Plus 4 provisional studies (Group B, E89–E92, ceiling 505) and 15 ambiguous records awaiting full text — none counted in the 501.

## Corpus composition (n = 501)

COVID-19 320 (63.9%), dengue 119 (23.8%), influenza 46 (9.2%), multiple 16 (3.2%). The expansion from the 65-study core (dengue 55.4%, COVID-19 23.1%) to 501 inverts the disease mix, because the computing bases are dominated by COVID-19 work; this is reported as a finding, not a flaw.

## Methods notes

- **Inclusion/exclusion:** criteria CI1–CI4 / CE1–CE6 (see the article, Section 3). E67 (classical statistics, no ML) was included because CI2 already admitted "predictive models"; compartmental (SIR/SIRD) and logistic-growth models count as statistical models under the same criterion.
- **Second evaluator:** one human evaluator plus one synthetic evaluator — an AI agent calibrated on the gold-standard corpus decisions (65 included, 22 excluded from the prior mapping) and on criteria CI/CE. The agent screened a blind random sample of 150 new records by title only (seed 20261206), without access to the recorded decisions; 5 disagreements, all resolved by the human evaluator. This is **not** two independent human evaluators; the intra-rater stability of the human evaluator, measured separately on a blind second pass (n = 187), was κ = 0.943. The two measures must not be merged.
- **Extraction:** two evidence levels, summing to 501 — full text (89: core 65 + 24 intermediate block) and abstract only (412). Frequencies at n = 501 are lower bounds: abstracts under-report secondary sources, especially official series. Only 10 of the 358 studies of the last block state a validation strategy in the abstract.
- **IEEE title screening:** 1,192 of the 1,626 title decisions came from an automatic rule (823 exclusions, 228 provisional, 141 ambiguous); 277 decisions were manual and 46 were spot-checks. An independent recheck by an agent (not human) of a random sample of 180 of the 823 rule exclusions (seed 20261206) found 9 possible false negatives (5.0%; 95% CI 2.7%–9.2%), of which 6 were confirmed by abstract (3.3%; 95% CI 1.5%–7.1%), projecting about 27 missed studies (95% CI 13–58) — see `rechecagem_regra_ieee_v8.csv`.
- **Regeneration:** every number in the article (v8) was regenerated from `extracao_triagem_v8.csv` with `regenerar_estatisticas_v8.py`; the outputs are in `estatisticas_v8.json`.
- **Statistics:** Fisher's exact test (two-sided) with Holm–Bonferroni correction for the 7 tests (family m = 7, α = 0.05). All 7 contrasts remain significant after correction (largest adjusted p = 0.0016; the evaluation's 0.0034 is correct for the v7 tables, which do not reproduce from the final CSV — see `estatisticas_v8.json`).
- **Cut-off:** 06/12/2026.

## Reproducibility and limits (as stated in the article)

1. The original PubMed search is not exactly reproducible (closest variant X1 = 212 vs. 211 originals), mitigated by the auditable T1 redo and the named corpus E01–E65 with the 22 full-text excluded studies listed.
2. Extraction of the 436 new studies is mostly abstract-based (412 abstract-only; 24 full-text in the intermediate block); frequencies are lower bounds.
3. One human evaluator + one synthetic evaluator (κ = 0.889), not two independent humans.
4. ACM via OpenAlex proxy; 15 records still ambiguous and 4 Group B provisional — none counted in the 501.

## PubMed — histórico completo da busca anterior (fora do texto principal)

A busca principal original foi feita em 21/08/2026 na PubMed/MEDLINE e devolveu 211 registros, com 65 incluídos (E01–E65) e 22 excluídos em texto completo (listados nos apêndices do trabalho prévio e no corpus deste pacote). O quadro de strings do trabalho prévio traz a string sem field tags e sem termos MeSH. A string exata em All Fields devolve 39.735 registros (pdat 2019–2026), não 211 — a busca original não é reproduzível exatamente a partir do documento. Entre 30 variantes testadas, a mais próxima (X1: todos os termos em [Title], sem "epidemic/outbreak", entrada até 21/08/2026) devolve 212 registros, um a mais que os 211 originais. O redo adotou como referência auditável a adaptação mínima documentada, com [Title/Abstract] em todos os termos (T1), que devolve 2.985 registros e cobre 61 dos 64 estudos do corpus com PMID. "Novo" foi operacionalizado por data: 132 registros com entrada (edat) entre 22/08 e 06/12/2026 (Grupo A) e 30 publicados em set–dez/2026 mas indexados antes (Grupo B, status indeterminável sem a lista original dos 211). Triaram-se 162 registros: 19 incluídos do Grupo A (E70–E88), 4 provisórios do Grupo B (E89–E92, fora do total de 501), 5 limítrofes e 134 excluídos. Arquivo `pubmed-variantes-testadas.csv` com as 30 variantes.
