/** The texts behind the "?" tips of the import pages. */
export const IMPORT_HELP = {
  kinds:
    'A PDF is read for its questions and pictures. A ZIP holds the questions as JSON. Nothing is added until you review it.',
  onlyNew: 'Skips questions the exam already has, so uploading the same file twice adds no duplicates. Off when you replace.',
  replace: "Deletes the exam's questions first, then adds the uploaded ones. Anything not in the new file is gone.",
  autoApprove: 'Valid, complete questions are added without review; the rest stay for review. Admins only.',
  review:
    'Invalid or incomplete questions wait here. Add puts one into the exam as unverified, Discard leaves it out, ' +
    'Restore undoes your choice. The closest existing questions are listed to spot duplicates.',
};
