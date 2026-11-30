/** The runner link that continues at the first unanswered question, in the random order (`seed`) the progress was counted in. */
export function continueUrl(questionsUrl, { resume_page, resume_number }, seed = '') {
  const focus = resume_number == null ? '' : `&focus=${resume_number}`;
  const random = seed ? `&random=${seed}` : '';
  return `${questionsUrl}?page=${resume_page}${random}${focus}`;
}
