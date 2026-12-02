const codes = new Map();

/** Remembers the code (AI-500, not its slug) of each exam in a list or detail the app has loaded. */
export function rememberExamCodes(exams) {
  for (const exam of [exams].flat()) if (exam?.slug && exam.code) codes.set(exam.slug, exam.code);
  return exams;
}

export const knownExamCode = slug => codes.get(slug);
