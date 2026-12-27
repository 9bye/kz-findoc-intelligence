# Local 5-Model LLM Benchmark for RU/KZ Invoice Extraction (GTX 1650 Ti, 4 GiB VRAM)

Complete reproducible benchmark comparing 5 open-weight local models (3B–4B class) on structured financial document extraction for Kazakhstan (1C / ЭСФ / bilingual Form Р-1) using strict Pydantic v2 JSON Schema constrained decoding on a budget 4 GiB laptop GPU.

---

## 1. Experiment Setup & Reproducibility

| Parameter | Value |
| :--- | :--- |
| **Date** | `2026-12-27` |
| **OS** | `Microsoft Windows 11 Pro 10.0.22621` |
| **CPU** | `AMD Ryzen 7 4800H with Radeon Graphics` (8 cores / 16 threads) |
| **RAM** | `15.36 GB` |
| **GPU** | `NVIDIA GeForce GTX 1650 Ti` (`4096 MiB` VRAM, ~`3.2–3.5 GiB` available at desktop idle) |
| **NVIDIA Driver / CUDA** | `576.88` / `CUDA 12.9` |
| **Inference Runtime** | `Ollama v0.40.26` (`llamacpp` runner) |
| **Ollama Env Vars** | `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_NUM_PARALLEL=1`, `LLAMA_ARG_FIT_TARGET=256` |
| **Decoding Params** | `temperature=0.0`, `num_predict=2048`, `stream=False`, strict JSON Schema (`format: schema`) |
| **Prompt & Schema** | Production `SYSTEM_PROMPT` & `build_extraction_schema(allow_pii_placeholders=False)` from `src/invoice_intelligence/extractor.py` (Pydantic v2 `Invoice`, all fields required, `additionalProperties: false`) |
| **Isolation Protocol** | 1 warm-up call per model (`num_predict=8`), warm latency measured across 5 docs, full VRAM unload (`keep_alive: 0` + `ollama stop`) between models |
| **Repro Script** | `scripts/benchmark_models.py` |
| **Raw JSON Archive** | `reports/model_benchmark_results.json` (gitignored) |
| **Summary CSV** | `docs/model_benchmark_summary.csv` |

---

## 2. Models Inventory

| Model (Display Name) | Ollama Tag / ID | Architecture | Params | Quant | Native Ctx | Disk Size | License | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `qwen2.5:3b` | `qwen2.5:3b` (`357c53fb659c`) | `qwen2` | `3.1B` | `Q4_K_M` | `32,768` | `1.9 GB` | **Qwen Research (Non-Commercial)** | Previous repo baseline |
| `qwen3:4b-instruct-2507 (Q4_K_M)` | `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`) | `qwen3` | `4.0B` | `Q4_K_M` | `262,144` | `2.5 GB` | **Apache 2.0** | Official Ollama registry tag |
| `qwen3:4b-instruct-2507 (Q5_K_M)` | `qwen3-4b-instruct-2507-q5_k_m` (`73d827ac8cbd`) | `qwen3` | `4.0B` | `Q5_K_M` | `262,144` | `2.9 GB` | **Apache 2.0** | Unsloth GGUF `sha256:5bde5e9d883622acb02bf77fe7dcbc56a8b9a9ad4be78a72ca23a532658b4ecb` (`2,889,514,080` B)* |
| `gemma3:4b` | `gemma3:4b` (`68ceab7e468a`) | `gemma3` + `clip` (`419.82M` vision) | `3.9B` | `Q4_K_M` | `131,072` | `3.4 GB` | **Gemma Terms of Use** | Multimodal weights included on disk |
| `phi4-mini` | `phi4-mini:latest` (`78fad5d182a7`) | `phi3` | `3.8B` | `Q4_K_M` | `131,072` | `2.5 GB` | **MIT** | Microsoft instruct model |

*\*Note on HuggingFace pulls in Ollama v0.40.26: direct `hf.co/unsloth/Qwen3-4B-Instruct-2507-GGUF:{Q4_K_M,Q5_K_M}` pulls downloaded the full GGUF weights to 100%, then failed on the 1.5 KB secondary template blob (`sha256:96078d3bc49c`) with `Error: http: no Location header in response`. For `Q4_K_M`, the official Ollama registry tag was pulled instead; for `Q5_K_M`, the verified Unsloth GGUF blob was imported directly via `ollama create` using the exact official Qwen3-4B-Instruct-2507 template, parameters, and Apache 2.0 license.*

---

## 3. Test Dataset (5 RU/KZ Invoices, 35 Scored Key Fields)

All documents were parsed via production `parse_pdf()` (`pypdf`) with zero OCR noise:

| Doc ID | Repo Path | Type & Language | VAT Mode | Line Items | Text Chars | Qwen Prompt Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `KZ_INV_001` | `data/golden_set/KZ_INV_001.pdf` | Synthetic KZ ЭСФ (RU) | `standard_12` | 4 | `784` | `1374` |
| `KZ_INV_002` | `data/golden_set/KZ_INV_002.pdf` | Synthetic KZ ЭСФ (RU) | `exempt` | 3 | `714` | `1323` |
| `kz_01` | `data/real_samples/kz_01_invoiceskz_sample_1c_nds16.pdf` | Real KZ 1C invoice (RU) | `included_16` | 2 | `1161` | `1446` |
| `kz_05` | `data/real_samples/kz_05_findh_schet_faktura_2026-112_nds12.pdf` | Real KZ Счет-фактура Р-1 (RU) | `standard_12` | 2 | `1771` | `1806` |
| `kz_06` | `data/real_samples/kz_06_workwork_r1_2026-114_nds12_quoted_date.pdf` | Real bilingual KZ/RU Form Р-1, quoted date `«15» мая 2026` | `standard_12` | 2 | `2870` | `2484` |

**7 scored key fields per invoice (35 total):**
1. `invoice_number` — normalized exact match (trimmed, case-insensitive, stripping leading `№`/`#`)
2. `invoice_date` — ISO `YYYY-MM-DD` exact match
3. `supplier.bin_iin` — 12-digit exact match
4. `buyer.bin_iin` — 12-digit exact match
5. `total_amount` — `Decimal` equality within `±0.01`
6. `line_items` count — exact row count match
7. `line_items` values — multiset match of `(quantity, unit_price, line_total)` within `±0.01`

**Context budget fact:** `kz_06` consumes `2,484` prompt + `~441` output = `~2,925` total tokens (fits `num_ctx=4096` and `3072`, exceeds `num_ctx=2048`).

---

## 4. 4 GiB VRAM Tuning Discovery (`LLAMA_ARG_FIT_TARGET`)

On Ollama `v0.40.26`, `llama-server`'s `common_params_fit_impl` defaults to reserving **`1024 MiB` of free VRAM**. On a 4 GiB GTX 1650 Ti (~`3292 MiB` free at desktop idle), this conservative margin left only `2268 MiB` for weights + KV cache, forcing CPU spillover even when plenty of physical VRAM remained unused.

Setting **`LLAMA_ARG_FIT_TARGET=256`** alongside `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, and `OLLAMA_NUM_PARALLEL=1` unlocked true `100% GPU` inference at `num_ctx=4096`:

| Model | `LLAMA_ARG_FIT_TARGET` | `num_ctx` | `ollama ps` SIZE | `PROCESSOR` | `nvidia-smi` (Used / Free of 4096 MiB) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `qwen3:4b-instruct-2507 (Q4_K_M)` | unset (`1024 MiB` default) | `4096` | `3.3 GB` | `28%/72% CPU/GPU` | — |
| `qwen3:4b-instruct-2507 (Q4_K_M)` | unset (`1024 MiB` default) | `3072` | `3.2 GB` | `26%/74% CPU/GPU` | — |
| `qwen3:4b-instruct-2507 (Q4_K_M)` | unset (`1024 MiB` default) | `2048` | `3.1 GB` | `24%/76% CPU/GPU` (`31/37` layers) | `2691 MiB` / `1245 MiB` |
| `qwen3:4b-instruct-2507 (Q4_K_M)` | **`256`** | **`4096`** | **`2.9 GB`** | **`100% GPU`** | **`3193 MiB` / `743 MiB`** |
| `qwen3:4b-instruct-2507 (Q5_K_M)` | `256` | `4096` | `3.7 GB` | `14%/86% CPU/GPU` | — |
| `qwen3:4b-instruct-2507 (Q5_K_M)` | `256` | `3072` | `3.6 GB` | `12%/88% CPU/GPU` | — |
| `qwen3:4b-instruct-2507 (Q5_K_M)` | `256` | **`2048`** | `3.1 GB` | `100% GPU` *(truncates `kz_06`!)* | — |
| `phi4-mini` | `256` | `4096` | `2.8 GB` | `100% GPU` | `2881 MiB` / `1055 MiB` |
| `gemma3:4b` | `256` | `4096` | `2.8 GB` | `100% GPU` | `3699 MiB` / `237 MiB` |
| `qwen2.5:3b` | `256` | `4096` | `2.1 GB` | `100% GPU` | — |

---

## 5. Master 5-Model Comparison Table

| Metric | `qwen2.5:3b` | `qwen3:4b-instruct-2507 (Q4_K_M)` | `qwen3:4b-instruct-2507 (Q5_K_M)` | `gemma3:4b` | `phi4-mini` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total field accuracy** | 30/35 (85.7%) | **33/35 (94.3%)** | 26/35 (74.3%) | 26/35 (74.3%) | 24/35 (68.6%) |
| **Perfect docs (`7/7` fields)** | 1/5 (20.0%) | **3/5 (60.0%)** | **3/5 (60.0%)** | 2/5 (40.0%) | 2/5 (40.0%) |
| **Pydantic v2 validation** | 5/5 (100.0%) | **5/5 (100.0%)** | 4/5 (80.0%)\* | 4/5 (80.0%) | 5/5 (100.0%) |
| `invoice_number` | 4/5 (80.0%) | **5/5 (100.0%)** | 4/5 (80.0%)\* | 3/5 (60.0%) | 4/5 (80.0%) |
| `invoice_date` | 5/5 (100.0%) | **5/5 (100.0%)** | 4/5 (80.0%)\* | 4/5 (80.0%) | 5/5 (100.0%) |
| Supplier + Buyer BIN/IIN | 10/10 (100.0%) | **10/10 (100.0%)** | 7/10 (70.0%)\* | 8/10 (80.0%) | 7/10 (70.0%) |
| `total_amount` | 5/5 (100.0%) | **5/5 (100.0%)** | 4/5 (80.0%)\* | 4/5 (80.0%) | 2/5 (40.0%) |
| `LineItem` count | 5/5 (100.0%) | **5/5 (100.0%)** | 4/5 (80.0%)\* | 4/5 (80.0%) | 4/5 (80.0%) |
| `LineItem` values | 1/5 (20.0%) | **3/5 (60.0%)** | **3/5 (60.0%)** | **3/5 (60.0%)** | 2/5 (40.0%) |
| Warm-up load time | 7.08s | 6.32s | **4.15s** | 5.29s | 5.48s |
| Avg latency (warm, s) | 13.92s | 20.02s | 14.84s\* | 16.91s | **13.76s** |
| Throughput (`eval_count / eval_duration`) | **50.65 tok/s** | 36.27 tok/s | 37.00 tok/s | 40.04 tok/s | 39.78 tok/s |
| `ollama ps` VRAM / SIZE | **2.1 GB** | 2.9 GB | 3.1 GB | 2.8 GB | 2.8 GB |
| `ollama ps` PROCESSOR | `100% GPU` | `100% GPU` | `100% GPU` | `100% GPU` | `100% GPU` |
| Actual `num_ctx` | `4096` | **`4096`** | `2048` | `4096` | `4096` |
| `<think>` tags detected | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| License | Qwen Research (Non-Commercial) | **Apache 2.0** | **Apache 2.0** | Gemma Terms | **MIT** |

*\*`Q5_K_M` returned HTTP `400 Bad Request` on `kz_06` in `0.12s` because `2,484` prompt tokens exceeded its maximum `100% GPU` context (`num_ctx=2048`).*

---

## 6. Per-Document Breakdown (Score, Latency, Tokens, Throughput)

| Model | `KZ_INV_001` | `KZ_INV_002` | `kz_01` | `kz_05` | `kz_06` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `qwen2.5:3b` | `6/7` · `17.22s` · `1374→605t` (`53.1 tok/s`) | `7/7` · `12.39s` · `1323→532t` (`52.3 tok/s`) | `5/7` · `10.16s` · `1446→374t` (`49.6 tok/s`) | `6/7` · `12.90s` · `1806→427t` (`49.7 tok/s`) | `6/7` · `16.93s` · `2484→449t` (`47.6 tok/s`) |
| `qwen3:4b (Q4_K_M)` | **`7/7`** · `23.40s` · `1374→595t` (`39.2 tok/s`) | **`7/7`** · `17.25s` · `1323→522t` (`37.1 tok/s`) | **`7/7`** · `15.34s` · `1446→407t` (`35.9 tok/s`) | `6/7` · `19.27s` · `1806→444t` (`35.2 tok/s`) | `6/7` · `24.84s` · `2484→441t` (`33.4 tok/s`) |
| `qwen3:4b (Q5_K_M)` | **`7/7`** · `23.78s` · `1374→595t` (`37.7 tok/s`) | **`7/7`** · `16.91s` · `1323→522t` (`37.7 tok/s`) | **`7/7`** · `14.68s` · `1446→407t` (`37.0 tok/s`) | `5/7` · `18.71s` · `1806→447t` (`35.3 tok/s`) | `FAIL 0/7` · `0.12s` · HTTP 400 |
| `gemma3:4b` | `6/7` · `21.45s` · `1338→627t` (`41.8 tok/s`) | **`7/7`** · `14.24s` · `1298→475t` (`41.1 tok/s`) | **`7/7`** · `12.90s` · `1384→383t` (`38.6 tok/s`) | `6/7` · `16.57s` · `1723→467t` (`38.9 tok/s`) | `FAIL 0/7` · `19.41s` · `2270→483t` (`39.2 tok/s`) |
| `phi4-mini` | **`7/7`** · `17.25s` · `1157→470t` (`41.0 tok/s`) | **`7/7`** · `12.16s` · `1132→422t` (`41.3 tok/s`) | `4/7` · `10.31s` · `1231→315t` (`39.8 tok/s`) | `3/7` · `13.58s` · `1489→379t` (`39.0 tok/s`) | `3/7` · `15.48s` · `1925→340t` (`37.5 tok/s`) |

---

## 7. Error Diff Matrix

| Doc | `qwen2.5:3b` | `qwen3:4b-instruct-2507 (Q4_K_M)` | `qwen3:4b-instruct-2507 (Q5_K_M)` | `gemma3:4b` | `phi4-mini` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `KZ_INV_001` | `items`: extra zero on row 1 (`3400000` vs `340000`) | **7/7 OK** | **7/7 OK** | `invoice_number`: transliterated `ESF-2026-0001` (vs `ЭСФ-2026-0001`) | **7/7 OK** |
| `KZ_INV_002` | **7/7 OK** | **7/7 OK** | **7/7 OK** | **7/7 OK** | **7/7 OK** |
| `kz_01` | `invoice_number`: `1 от 15.01.2026`; `items`: dropped zero (`245` vs `2450`) | **7/7 OK** | **7/7 OK** | **7/7 OK** | `invoice_number`: `Счет на оплату №1 от 15.01.2026`; `total_amount`: **`979999.99`** (vs `149400`); `items`: row 2 hallucinated (`21250` / `299999.99`) |
| `kz_05` | `items`: column shift on both rows (`(1, 12, 18030)`, `(2, 40, 98000)`) | `items`: row 1 `(1, 18030, 18030)` (vs `(12, 18030, 216360)`); row 2 OK | `supplier_bin`: **`240240024022`** (buyer BIN); `items`: same row 1 error as Q4 | `items`: decimal shift (`18.03`, `2.45`) | `buyer_bin`: `None`; `total_amount`: `337583.2`; `count`: `3/2`; wrong item totals (`314360`, `216360`, `37023.2`) |
| `kz_06` | `items`: row 1 `(1, 250000, 400000)` (wrapped `1 250 / 000,00` lost leading `1`); row 2 OK | `items`: row 1 `(1, 250000, 250000)` (wrapped `1 250 / 000,00` lost leading `1`); row 2 OK | **FAIL** (`HTTP 400 Bad Request` — `2484` prompt tok > `num_ctx=2048`) | **FAIL** (Pydantic: invalid `Decimal` for `subtotal`, `vat_amount`, `total_amount`) | `supplier_bin`: `None`; `buyer_bin`: `None`; `total_amount`: `1642332.2` (vs `1642323.2`); `items`: row 1 `250000` |

---

## 8. Quantization Analysis (`Q4_K_M` vs `Q5_K_M`)

- **All 5 documents**: `Q4_K_M` **`33/35` (94.3%)** vs `Q5_K_M` **`26/35` (74.3%)** (`-7` fields).
- **Apples-to-apples on the 4 docs fitting `num_ctx=2048` (`KZ_INV_001`, `KZ_INV_002`, `kz_01`, `kz_05`)**:
  - `Q4_K_M`: **`27/28` (96.4%)**, avg latency **`18.82s`**, throughput `36.27 tok/s`.
  - `Q5_K_M`: **`26/28` (92.9%)**, avg latency **`18.52s`**, throughput `37.00 tok/s`.
- **Did `Q5_K_M` fix `kz_05`?** **No** — it made the exact same row-1 mistake (`(1, 18030, 18030)`) AND introduced a new regression by putting buyer's BIN (`240240024022`) into `supplier_bin`.
- **VRAM / Context penalty**: `Q5_K_M` spilled onto CPU at both `num_ctx=4096` (`14%/86% CPU/GPU`, `3.7 GB`) and `num_ctx=3072` (`12%/88% CPU/GPU`, `3.6 GB`). Achieving `100% GPU` forced `num_ctx=2048`, which broke `kz_06` outright with HTTP `400 Bad Request`.
- **Conclusion**: **`Q5_K_M` is NOT worth it on 4 GiB VRAM.** `Q4_K_M` is strictly better in accuracy, stability, and context headroom.

---

## 9. Key Takeaways & Final Verdict

- **Winner & new default local model (4 GiB VRAM)**: **`qwen3:4b-instruct-2507-q4_K_M`** (`Apache 2.0`).
  - Beat the `qwen2.5:3b` baseline by **`+8.6 pp` (`30/35 → 33/35`)**, cutting total field errors by **60%** (`5 → 2`) and tripling perfect `7/7` documents (`1/5 → 3/5`), with **0 regressions**.
  - Runs at **`100% GPU`, `num_ctx=4096`, `2.9 GB`** (`743 MiB` free VRAM headroom on GTX 1650 Ti once `LLAMA_ARG_FIT_TARGET=256` is set), with **`0/5` `<think>` tags**.
  - Replaces `qwen2.5:3b`'s **non-commercial Qwen Research License** with **`Apache 2.0`**, making it safe for commercial FinTech use.
  - Latency tradeoff: `20.02s` vs `13.92s` (`+6.10s`, `+43.8%` slower than `qwen2.5:3b`).
- **Why other 4B-class candidates lost**:
  - **`gemma3:4b`**: failed Pydantic validation on bilingual KZ/RU Form Р-1 (`kz_06`), transliterated Cyrillic `ЭСФ` → `ESF` (`KZ_INV_001`), shifted decimals on `kz_05` (`18.03`, `2.45`), and left only `237 MiB` free VRAM on GTX 1650 Ti.
  - **`phi4-mini`**: fastest (`13.76s`, `MIT`), but struggled on RU/KZ tables and numbers (`total_amount` only `2/5`, hallucinated `979999.99` on `kz_01`, missed BINs on `kz_05`/`kz_06`).
- **Remaining shared bottleneck (not an LLM issue)**: `kz_06`'s line-1 error (`250000` vs `1250000`) comes from `pypdf` wrapping `1 250 / 000,00` across lines — solving that requires layout-aware PDF parsing or arithmetic cross-checking rather than a larger model.
- **Honest scope caveat**: `n=5` text-layer invoices isolates table/number extraction cleanly, but does **not** replace evaluating contracts, acts, and OCR scans (`Sample 2` / `Dev Set C`). Production `extractor.py` currently hardcodes `num_ctx=8192` — lower it to `4096` when switching the default model to `qwen3:4b-instruct-2507-q4_K_M`.
