import { useEffect, useRef, useState } from 'react';
import QuestionCard from '../../domain/question/QuestionCard.jsx';
import { pickInOrder, pickNext } from '../../domain/study/leitner.js';
import { shuffleQuestion } from '../../domain/question/shuffleOptions.js';
import { createQuestionPool } from '../../domain/study/questionPool.js';
import Status from '../../shared/ui/Status.jsx';
import { useAuth } from '../../shared/session/auth.jsx';
import useQuestionFlags from '../../domain/question/useQuestionFlags.jsx';
import ProgressStrip from './ProgressStrip.jsx';
import ResultPanel from './ResultPanel.jsx';
import SelfRating from './SelfRating.jsx';
import {
  EMPTY_COUNTS,
  correctedResult,
  countResult,
  recountResult,
  resultOf,
  savedCounts,
  stripCounts,
} from './session.js';

/** One card at a time from the question `numbers`, drawn by box; the questions load a card ahead, and results are reported as the person checks. */
export default function CardSession({ numbers: poolNumbers, studied, examUrl, examSlug, initial, onProgress, onEnd }) {
  const { study, forQuestion, report, setHidden } = studied;
  const {
    random_cards: isRandom,
    mix_cards: mixSeed,
    own_unverified_cards: includeOwn,
    show_number_cards: showNumber,
  } = useAuth().user.preferences;
  const [pool] = useState(() =>
    createQuestionPool(examSlug, {
      verifiedOnly: includeOwn ? 'own' : true,
      prepare: item => (mixSeed ? shuffleQuestion(item, mixSeed) : item),
    }),
  );
  const [, setArrivals] = useState(0);
  const [loadError, setLoadError] = useState(null);
  const choose = (boxes, last) =>
    isRandom ? pickNext(numbers.current, boxes, Math.random, last, study.marked) : pickInOrder(numbers.current, last);
  const flags = useQuestionFlags(examSlug);
  const numbers = useRef(poolNumbers);
  const upcoming = useRef(null);
  const [draw, setDraw] = useState(() => ({
    id: 0,
    number:
      initial?.number && !initial.answered && numbers.current.includes(initial.number)
        ? initial.number
        : choose(study.boxes, initial?.number ?? null),
  }));
  const [counts, setCounts] = useState(initial?.counts ?? EMPTY_COUNTS);
  const [reported, setReported] = useState(null);
  const [isRevealed, setIsRevealed] = useState(false);
  const [removed, setRemoved] = useState(0);
  const saved = useRef(savedCounts(study.stats, numbers.current));
  const offset = useRef(initial?.counts ?? EMPTY_COUNTS);
  const [sessionSeen, setSessionSeen] = useState(() => new Set());
  const question = pool.get(draw.number);

  // The drawn card and the one after it come in one request; a card that no longer exists leaves the session.
  useEffect(() => {
    if (upcoming.current?.of !== draw.number) {
      upcoming.current = {
        of: draw.number,
        number: numbers.current.length > 1 ? choose(study.boxes, draw.number) : null,
      };
    }
    setLoadError(null);
    pool
      .load([draw.number, upcoming.current.number])
      .then(() => (pool.has(draw.number) ? setArrivals(count => count + 1) : leave(draw.number)))
      .catch(setLoadError);
  }, [draw.number]);

  useEffect(
    () => onProgress?.({ number: draw.number, answered: Boolean(reported), counts }),
    [draw.number, reported, counts],
  );

  function next(boxes = study.boxes) {
    setReported(null);
    setDraw(current => {
      const ahead = upcoming.current?.of === current.number ? upcoming.current.number : null;
      const number = ahead !== null && numbers.current.includes(ahead) ? ahead : choose(boxes, current.number);
      return { id: current.id + 1, number };
    });
  }

  /** Takes the card out of this session (the person hid it, or it was deleted for everyone) and goes on. */
  function leave(number) {
    numbers.current = numbers.current.filter(item => item !== number);
    setRemoved(count => count + 1);
    if (numbers.current.length === 0) return onEnd(counts);
    return next();
  }

  function handleResult(result) {
    if (!question) return;
    // A repeated check of the same card (Try again) replaces its earlier result.
    if (reported) return adjust(result);
    const entry = resultOf(study.boxes, question.number, result);
    setReported(entry);
    setSessionSeen(current => new Set(current).add(question.number));
    setCounts(current => countResult(current, entry.outcome));
    report('cards', question.number, result);
  }

  function adjust(result) {
    const entry = correctedResult(reported, resultOf({}, question.number, result).outcome);
    setCounts(current => recountResult(current, reported.outcome, entry.outcome));
    setReported(entry);
    report('cards', question.number, result, { replace: true, previousBox: reported.previousBox });
  }

  return (
    <>
      <ProgressStrip
        counts={study.tracking.cards ? stripCounts(saved.current, sessionSeen, counts, offset.current) : counts}
        total={poolNumbers.length - removed}
      />
      <Status error={loadError} />
      {!question && !loadError && <Status isLoading />}
      {question && (
        <QuestionCard
          key={draw.id}
          question={question}
          isRevealedByDefault={false}
          showNumber={showNumber}
          study={forQuestion(question.number)}
          editUrl={`${examUrl}/questions/${question.id}/edit`}
          returnTo={`${examUrl}/cards?resume=1`}
          {...flags.cardProps(question)}
          onHide={async () => {
            await setHidden(question.number, true);
            leave(question.number);
          }}
          onDeleted={() => leave(question.number)}
          onChecked={(_question, result) => handleResult(result)}
          onRevealChange={setIsRevealed}
        />
      )}
      {question?.type === 'answer_reveal' && isRevealed && !reported && <SelfRating onRate={handleResult} />}
      {reported && <ResultPanel reported={reported} isRemembered={study.tracking.cards} onAdjust={adjust} />}
      {flags.dialog}
      <div className="cards-actions cards-session-actions">
        <button type="button" className="button button-text" onClick={() => onEnd(counts)}>
          End session
        </button>
        {reported ? (
          <button type="button" className="button button-primary" onClick={() => next()}>
            Next card
          </button>
        ) : (
          <button type="button" className="button" onClick={() => next()}>
            Skip
          </button>
        )}
      </div>
    </>
  );
}
