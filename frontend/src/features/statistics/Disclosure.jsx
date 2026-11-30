import { useState } from 'react';
import SectionTitle from './SectionTitle.jsx';

/** A panel that shows only its heading until the person opens it; `onOpen` runs on the first opening, so what it needs can load then. */
export default function Disclosure({ icon, title, summary, onOpen, children }) {
  const [isOpen, setIsOpen] = useState(false);
  const toggle = () => {
    if (!isOpen) onOpen?.();
    setIsOpen(open => !open);
  };
  return (
    <section className="exam-panel disclosure" aria-label={title}>
      <button type="button" className="disclosure-head" aria-expanded={isOpen} onClick={toggle}>
        <SectionTitle icon={icon}>{title}</SectionTitle>
        {summary && <span className="disclosure-summary">{summary}</span>}
        <span className="disclosure-chevron" aria-hidden="true" />
      </button>
      {isOpen && <div className="disclosure-body">{children}</div>}
    </section>
  );
}
