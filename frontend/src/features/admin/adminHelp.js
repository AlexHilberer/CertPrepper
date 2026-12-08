/** The texts behind the "?" tips of the admin pages. */
export const ADMIN_HELP = {
  roles:
    'A user can read, practise and add questions that a maintainer then verifies. A maintainer also verifies, ' +
    'edits and retires the questions of the exams assigned to them. An admin can do all that for every exam, and ' +
    'also manage users, the catalog, PDFs and deleted items.',
  pendingChanges:
    'Edits to the catalog are collected here and applied together when you save, so a half-finished edit never ' +
    'shows to learners. Discard drops all of them.',
  pdfs:
    'A variant is one PDF of an exam, for example with or without explanations. "Build outdated" and the Sunday ' +
    'job rebuild only the PDFs whose exam changed since; rebuilding everything takes hours.',
  backups:
    'A backup is one archive file with every exam, question and picture as they are now. It is made on the ' +
    'schedule shown and whenever you press "Back up now". A redeploy restores the newest one unless told ' +
    'otherwise. Deleting a backup removes only that archive.',
  deleted:
    'Deleted items are in the trash: hidden from everyone but restorable. "Delete for good" empties them from ' +
    'the trash, with everything that points at them, and cannot be undone.',
  activity:
    'The kind boxes decide which events are listed. Tick fewer kinds to find one event type faster, ' +
    'or select all to see everything.',
};
