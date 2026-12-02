/** What the questions calls ask for: every question, the verified ones, or the verified ones plus the person's own unverified ones. */
export const practiceScope = ({ isVerifiedOnly, isOwnUnverified }) =>
  !isVerifiedOnly ? false : isOwnUnverified ? 'own' : true;
