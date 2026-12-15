export const ADMIN_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'activity', label: 'Activity' },
  { id: 'analysis', label: 'Users analysis' },
  { id: 'catalog', label: 'Catalog' },
  { id: 'pdfs', label: 'PDFs' },
  { id: 'backups', label: 'Backups' },
  { id: 'users', label: 'Users' },
  { id: 'deleted', label: 'Deleted' },
];

/** The tab named in the URL, or the overview when it is missing or unknown. */
export function tabFromParams(searchParams) {
  const wanted = searchParams.get('tab');
  return ADMIN_TABS.some(tab => tab.id === wanted) ? wanted : ADMIN_TABS[0].id;
}
