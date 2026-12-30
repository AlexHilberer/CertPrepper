# peersync

Keeps the question bank, exams, providers and areas of two CertPrepper systems in step. It is the engine behind the daily job in [`../../../sync/`](../../../sync/README.md); the job starts it, this folder holds the rules.

## Purpose

Two CertPrepper systems (for example the local one and the Azure edition) each get new questions, edits and exam changes. This folder compares them and lets each side take what it lacks, so the question bank stays one. People are not part of it.

The two systems never meet in one process (the store has one backend per process). Each system exports a **snapshot**, a pure planner compares the two, each system applies its own part, and the local one remembers what both agreed on. Everything runs through `python manage.py peer_sync <step>`.

| Step | What it does |
| --- | --- |
| `export <folder>` | Writes this system's data as JSON lines plus the agreed state. |
| `plan <local> <peer> <out> [--winner remote\|local] [--max-deletes n]` | Compares the two snapshots (no database) and writes `plan.json`: the operations per system, the new agreed state, a report. |
| `pack <plan> <side> <snapshot> <folder>` | Copies the pictures and PDFs the other system lacks into `<folder>` (pictures named by hash, PDFs under `pdfs/<exam>/<key>.pdf`). |
| `apply <plan> <side> <snapshot> <folder>` | Runs this side's operations through the store; recounts the exams and queues embeddings for new or changed questions. |
| `commit <plan>` | Local side only: stores the agreed pairs (table `syncstate`). |

## Files

| File | Purpose |
| --- | --- |
| `canon.py` | The content two systems compare: upload links become `sync-image:<hash>.<ext>`, the question identity (type, cleaned text, answer key) and the content hash. |
| `snapshot.py` | Writes and reads the snapshot folder; packs pictures by hash and PDFs by exam and key. |
| `pairing.py` | Pairs questions of one exam and decides per pair: same, differs, copy to one side or conflict. |
| `plan.py` | The planner: providers, exams, areas, panels, questions. No I/O. |
| `apply.py` | Executes one side's operations; turns picture hashes back into links and stores copied PDFs. |

## Rules

- **A question is its content, not its number.** Two questions are the same when type, cleaned text with pictures by hash and answer key agree. The number is only a label per system; a new question keeps its number if it is free on the other side, else takes the next one, and the pair is remembered.
- **First sync:** the same number with different content is kept on both sides (counted as `differs_no_base`); nothing is overwritten, and later edits of such a pair do not travel.
- **Later syncs** compare each side with the hashes of the last agreement: an edit, retirement or soft delete on one side travels; an edit on both sides keeps the newest `updated_at` and gives the other version a review entry on the side that lost (flag kind `sync_conflict`, accepted or denied by a maintainer).
- **Duplicates:** a question that is new on one side is only copied when the other side has no question with the same identity (text, pictures by hash, answer key). When the model is configured, the receiving side also skips a copy whose embedding score against one of its questions is at least `SIMILARITY_STRONG` (0.93; the looser `SIMILARITY_THRESHOLD` of 0.85 would drop different questions with the same opening). A skipped copy is counted as `skipped_as_near_duplicate`.
- **Settings** of exams (title, code, description, official URL, level, areas, retired, soft-deleted) and providers (name, website, logo, levels, soft-deleted) travel: the agreed hash of each is remembered, a change on one side only is copied, and a change on both goes to the configured winner (`--winner remote|local`, default remote, `SYNC_WINNER` in the job) because these records have no edit time. Settings that differ at the first sync take the winner's values, except where the winner's value is empty (a missing logo, level, description) or an area only the other side has: those are kept and copied to the winner. From then on the agreed hash exists and changes travel as above (reported as `settings_first_sync`). Areas travel as their names in order, since ids differ per system: renaming, reordering and removing them is copied, an area another system dropped stays until no question uses it, and a renamed area moves its questions as ordinary question edits. A logo is compared and copied by its picture hash.
- **PDFs** (kind `exports`) are the finished exports in the `exports` container: ready, not built for one owner and at most 100 MB. A PDF only one side has is copied; when both have the same one, the later `generated_at` wins and replaces the other (equal times change nothing). Only exams both systems hold take part, and PDFs are never deleted.
- **Deletions** travel, without tombstones: the agreed state remembers which questions both systems held, so a question that is gone on one side is deleted on the other (with its pictures) unless the other side changed it since, in which case the edit wins and the question is copied back. The same holds for a whole exam. A plan that deletes more than `--max-deletes` questions (default 50, `SYNC_MAX_DELETES`) is refused. Users and everything a person owns are not synced. Imports, exports, tokens, embeddings and quality checks are not synced.
