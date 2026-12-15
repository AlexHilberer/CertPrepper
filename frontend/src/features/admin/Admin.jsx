import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ADMIN_TABS, tabFromParams } from './adminTabs.js';
import Tabs, { tabPanelProps } from '../../shared/ui/Tabs.jsx';
import useCounter from './useCounter.js';
import ActivityLog from './ActivityLog.jsx';
import Backups from './Backups.jsx';
import CatalogManager from './CatalogManager.jsx';
import DeletedItems from './DeletedItems.jsx';
import ExportsManager from './ExportsManager.jsx';
import Overview from './Overview.jsx';
import UsersAnalysis from './UsersAnalysis.jsx';
import UsersTable from './UsersTable.jsx';
import AreasPanel from '../../domain/exam/AreasPanel.jsx';
import PageTitle from '../../shared/ui/PageTitle.jsx';

export default function Admin() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [version, changed] = useCounter();
  const [areasExam, setAreasExam] = useState('');
  const tab = tabFromParams(searchParams);

  return (
    <>
      <PageTitle>Admin</PageTitle>
      <p className="editor-intro">How the question banks are growing, and who can do what.</p>
      <Tabs
        idPrefix="admin"
        label="Admin sections"
        tabs={ADMIN_TABS}
        activeId={tab}
        onChange={id => setSearchParams(id === ADMIN_TABS[0].id ? {} : { tab: id })}
      />
      <div {...tabPanelProps('admin', tab)}>
        {tab === 'overview' && <Overview version={version} />}
        {tab === 'activity' && <ActivityLog />}
        {tab === 'analysis' && <UsersAnalysis />}
        {tab === 'catalog' && (
          <>
            <CatalogManager onChanged={changed} />
            <section className="exam-panel admin-card">
              <h2 className="panel-title">Exam areas</h2>
              <p className="hint">
                Rename, add, reorder or remove the areas of an exam. Questions without an area are listed under Exam
                maintenance, where they can be fixed one by one.
              </p>
              <AreasPanel exam={areasExam} onExamChange={setAreasExam} onChanged={changed} />
            </section>
          </>
        )}
        {tab === 'pdfs' && <ExportsManager />}
        {tab === 'backups' && <Backups />}
        {tab === 'users' && <UsersTable examsVersion={version} />}
        {tab === 'deleted' && <DeletedItems onChanged={changed} />}
      </div>
    </>
  );
}
