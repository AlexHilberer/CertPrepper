# peersync

Keeps the question bank and the people's data of two CertPrepper systems in step. It is the engine behind the daily job in [`../../../sync/`](../../../sync/README.md); the job starts it, this folder holds the rules.

## Purpose

Two CertPrepper systems (for example the local one and the Azure edition) each get new questions, edits, flags and learning progress. This folder compares them and lets each side take what it lacks, so the question bank and the people's data stay one.

The two systems never meet in one process (the store has one backend per process). Each system exports a **snapshot**, a pure planner compares the two, each system applies its own part, and the local one remembers what both agreed on. Everything runs through `python manage.py peer_sync <step>`.

| Step | What it does |
| --- | --- |
| `export <folder> [--exclude a,b]` | Writes this system's data as JSON lines (passwords left out) plus the agreed state. `--exclude` lists user ids, names or emails that never sync. |
| `plan <local> <peer> <out>` | Compares the two snapshots (no database) and writes `plan.json`: the operations per system, the new agreed state, a report. |
| `pack <plan> <side> <snapshot> <folder>` | Copies the pictures the other system lacks into `<folder>`, named by hash. |
| `apply <plan> <side> <snapshot> <folder>` | Runs this side's operations through the store; recounts the exams and queues embeddings for new or changed questions. |
| `commit <plan>` | Local side only: stores the agreed pairs (table `syncstate`). |

## Files

| File | Purpose |
| --- | --- |
| `canon.py` | The content two systems compare: upload links become `sync-image:<hash>.<ext>`, the question identity (type, cleaned text, answer key) and the content hash. |
| `snapshot.py` | Writes and reads the snapshot folder; packs pictures by hash. |
| `pairing.py` | Pairs questions of one exam and decides per pair: same, differs, copy to one side or conflict. |
| `documents.py` | Joins and renumbers per-person documents (progress, study, notes, attempts, flags). |
| `people.py` | Groups users into people by email and folds their documents. |
| `plan.py` | The planner: providers, exams, areas, panels, questions, people. No I/O. |
| `apply.py` | Executes one side's operations; turns picture hashes back into links. |

## Rules

- **A question is its content, not its number.** Two questions are the same when type, cleaned text with pictures by hash and answer key agree. The number is only a label per system; a new question keeps its number if it is free on the other side, else takes the next one, and the pair is remembered so progress follows it.
- **First sync:** the same number with different content is kept on both sides (counted as `differs_no_base`); nothing is overwritten, later edits of such a pair do not travel, and people's data is not carried across it.
- **Later syncs** compare each side with the hashes of the last agreement: an edit, retirement or soft delete on one side travels; an edit on both sides keeps the newest `updated_at` and gives the other version a review entry on the side that lost (flag kind `sync_conflict`, accepted or denied by a maintainer).
- **Duplicates:** a question that is new on one side is only copied when the other side has no question with the same identity (text, pictures by hash, answer key). When the model is configured, the receiving side also skips a copy whose embedding score against one of its questions is at least `SIMILARITY_STRONG` (0.93; the looser `SIMILARITY_THRESHOLD` of 0.85 would drop different questions with the same opening). A skipped copy is counted as `skipped_as_near_duplicate`; people's data for it is not carried.
- **People** are matched by lower-cased email, or by id when both systems hold the same id. Emails are trusted as the sign-in provider gives them; if one side lets people register an unverified email, they could receive another person's data, so keep sign-up closed or exclude such accounts. Users with one email on one side fold into the one with the smallest id; their documents join. A person only one side knows is created on the other with the same id, role `user` and no password. Roles, maintained exams and preferences of existing users never change.
- **Documents** join per question: the document touched later wins for questions both hold, tags, marks and hidden questions are united, a flag answered on one side is answered on the other.
- **Settings** of exams (title, code, description, official URL, level, retired, soft-deleted) and providers (name, website, levels, soft-deleted) travel: the agreed hash of each is remembered, a change on one side only is copied, a change on both keeps this (local) system's version because these records have no edit time, and settings that already differ at the first sync are reported (`settings_differ_no_base`) and left alone. Areas are only added by name when missing; renaming, reordering or removing them, and provider logos, do not travel.
- **Deletions** travel, without tombstones: the agreed state remembers which questions both systems held, so a question that is gone on one side is deleted on the other (with its progress, notes, flags and pictures) unless the other side changed it since, in which case the edit wins and the question is copied back. The same holds for a whole exam. A plan that deletes more than `--max-deletes` questions (default 50, `SYNC_MAX_DELETES`) is refused. Users and a person's own removed notes, tags or flags do not travel. Imports, exports, tokens, embeddings and quality checks are not synced.
