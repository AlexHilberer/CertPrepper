import { boxDistribution } from './summary.js';
import SectionTitle from './SectionTitle.jsx';
import HelpTip from '../../shared/ui/HelpTip.jsx';

export default function KnowledgeBoxes({ study, questionCount }) {
  return (
    <section className="exam-panel" aria-label="How well I know the questions">
      <SectionTitle icon="chart">
        How well I know the questions
        <HelpTip label="the memory boxes">
          Every question sits in one of five boxes, and a question you never answered is New. A right answer moves it up
          one box, a partly right one keeps its box and a wrong one sends it back to box 1. Boxes 1 and 2 are Poor, box
          3 is Medium, boxes 4 and 5 are Good. Index cards draw questions from the low boxes much more often, and a
          question you marked as difficult is drawn twice as often. The mark never changes the box.
        </HelpTip>
      </SectionTitle>
      <p className="hint">
        Poor, Medium and Good come from your answers in every mode, and index cards use the same memory.
      </p>
      <dl className="stats-boxes">
        {boxDistribution(study.boxes, questionCount).map(({ value, label, count }) => (
          <div key={value} className={`stats-box stats-box-${value}`}>
            <dt>{label}</dt>
            <dd>{count}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
