# 08 — SOP: A Repeatable Repo-Combining Process

> Goal: the process used for MyStockApp can be repeated in another session, for other repos, without relying on conversation memory.

## Step 1 — Define the target & save the brief

Write in one file (e.g. `docs/00-README.md`):

- New product name + one-sentence vision.
- List of source repos (full URLs) + the expected role of each repo.
- Constraints: "planning first, no coding yet" / "do not copy AGPL/GPL code" / etc.
- Working location: `~/workspace/<ProductName>/`.
- **Decisions on use & system model (record from the start if already known):** for whom (personal / for sale / many users), market universe (e.g. US stocks + ETFs), and interaction model (e.g. AI agent as the processing centre + web visualisation only + watchlist CRUD, no program execution from the web). In MyStockApp these decisions arrived later (2026-11-27) and changed docs 00–07 — it is cheaper to record them at the start.
- Language rule: documents in English (they are read by AI agents); interaction with the user in Bahasa Indonesia; UI in English.

## Step 2 — Clone (shallow, recorded)

```bash
mkdir -p ~/workspace/<ProductName>
cd ~/workspace/<ProductName>
git clone --depth 1 <url-repo-1> <folder-name-1>
# ... repeat for each repo
du -sh ~/workspace/<ProductName>/*   # record the size of each repo
```

- Use `--depth 1` to save time/disk, unless git history is actually needed.
- Record size + clone date + commit (if time permits: `git -C <folder> rev-parse --short HEAD`).

## Step 3 — Read, don't run (yet)

For each repo, read with plain file viewing:

1. `README.md` (identity, features, licence, stack, quick start).
2. `LICENSE` (licence — record its nature: permissive / copyleft).
3. Top-level structure + key modules (1–2 levels deep).
4. Architecture documents if any (`docs/ARCHITECTURE.md`, etc.).
5. Key config files (`package.json`, `pyproject.toml`, `requirements.txt`).

**Do not** install/run/build source code before reading the licence & understanding what would run. If a tool fails an execution-risk check, hold it and ask the user for explicit approval. (In MyStockApp, `rea` failed such a check and was later deleted at the user's decision, 2026-11-27 — see `docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md`, D6.)

## Step 4 — Profile per repo (one `.md` file per repo)

Save in `docs/reverse-engineering/NN-<repo-name>.md`, in English, with file/path evidence:

- Identity, licence, stack, size.
- Architecture & key modules.
- Full features + advantages.
- Data sources & API key needs.
- What can be imitated vs what does not fit the new product.
- Risks/limitations & licence notes.
- Feature → new-product module mapping table (priorities P0/P1/P2).

## Step 5 — Synthesise the new product's planning

Write these documents (adapt the product name):

1. `00-README.md` — index + repo inventory + tool notes.
2. `01-VISI-DAN-RUANG-LINGKUP.md` — vision, users, IN/OUT scope.
3. `02-ARSITEKTUR.md` — proposed architecture + stack.
4. `03-FITUR-DAN-PRIORITAS.md` — feature matrix P0/P1/P2.
5. `04-DATA-DAN-MODEL-AI.md` — data, models, validation.
6. `05-RENCANA-PELAKSANAAN.md` — phases & milestones.
7. `06-LISENSI-DAN-RISIKO.md` — licence & risks.
8. `07-KEBUTUHAN-DAN-KEPUTUSAN.md` — checklist + decisions.

All planning documents are written in English (they are read by AI agents working in any harness — see `AGENTS.md`); interaction with the user stays in Bahasa Indonesia.

## Step 6 — Save to memory

After planning is done, save to `~/MEMORY.md`:

- Product name, folder location, list of source repos + their licences.
- Decisions already made & those still open.
- Location of the planning documents.

So the next session can continue without redoing the research from scratch — just read `docs/00-README.md` + `~/MEMORY.md`.

## Step 7 — Only then code (if the user agrees)

- Decide the new product's licence first (see `06-LISENSI-DAN-RISIKO.md`) — except when the product is for personal use only and not sold/shared, as with MyStockApp, where this decision is simplified.
- Start from Phase 0 in `05-RENCANA-PELAKSANAAN.md`.
- Update the planning documents when decisions change — the documents are the source of truth, not chat memory.
- GPU training: if a GPU is needed, use Google Colab via colab-cli; do not assume a local GPU or the cloud VM.
