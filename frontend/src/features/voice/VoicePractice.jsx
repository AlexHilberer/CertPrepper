import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../../shared/lib/api.js';
import { pause } from '../../shared/lib/polling.js';
import PageTitle from '../../shared/ui/PageTitle.jsx';
import Status from '../../shared/ui/Status.jsx';
import useFetch from '../../shared/hooks/useFetch.js';
import { spokenCommand, voiceSupport } from './voice.js';

const HISTORY_TURNS = 12;
const LANGUAGE = 'en-US';
const PHASES = { idle: 'Ready', speaking: 'Speaking…', listening: 'Listening…', thinking: 'Thinking…' };

/**
 * Admin-only prototype: the phone stays awake, reads each question aloud, listens for the answer
 * and shows what was said.
 */
export default function VoicePractice() {
  const support = useMemo(() => voiceSupport(window), []);
  const exams = useFetch(api.allExams, []);
  const [slug, setSlug] = useState('');
  const [phase, setPhase] = useState('idle');
  const [log, setLog] = useState([]);
  const [error, setError] = useState('');
  const history = useRef([]);
  const chatEnd = useRef(null);
  const session = useRef({ isActive: false, token: '', listener: null, wakeLock: null, slug: '' });

  async function keepAwake() {
    try {
      session.current.wakeLock = await navigator.wakeLock?.request('screen');
    } catch {
      setError('The screen may turn off: the browser refused to keep it on.');
    }
  }

  function listen() {
    const current = session.current;
    if (!current.isActive) return;
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const listener = new Recognition();
    listener.lang = LANGUAGE;
    let isHandled = false;
    listener.onresult = event => {
      isHandled = true;
      hear(event.results[0][0].transcript);
    };
    listener.onerror = event => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        setError('Allow the microphone for this page to use voice.');
        stop();
      }
    };
    listener.onend = () => {
      if (current.isActive && !isHandled && current.listener === listener) setTimeout(listen, 300);
    };
    current.listener = listener;
    setPhase('listening');
    listener.start();
  }

  function speak(text) {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = LANGUAGE;
    utterance.voice =
      window.speechSynthesis.getVoices().find(voice => voice.lang.replace('_', '-').startsWith('en')) ?? null;
    utterance.onend = listen;
    utterance.onerror = listen;
    setPhase('speaking');
    window.speechSynthesis.speak(utterance);
  }

  function silence() {
    window.speechSynthesis.cancel();
    const { listener } = session.current;
    session.current.listener = null;
    try {
      listener?.abort();
    } catch {
      /* already stopped */
    }
  }

  function remember(role, content) {
    history.current = [...history.current, { role, content }].slice(-HISTORY_TURNS);
  }

  async function turn(body, isRetry = false) {
    silence();
    setPhase('thinking');
    setError('');
    try {
      const reply = await api.voiceTurn({
        exam: session.current.slug,
        token: session.current.token,
        history: history.current,
        ...body,
      });
      session.current.token = reply.token ?? '';
      remember('assistant', reply.say);
      setLog(entries => [...entries, { from: 'agent', text: reply.say }]);
      if (reply.finished) stop();
      else speak(reply.say);
    } catch (failure) {
      if (!session.current.isActive) return;
      if (!isRetry && body.utterance) {
        await pause(1000);
        return turn(body, true);
      }
      setError(failure.message);
      speak('Sorry, I lost the connection. Please say that again.');
    }
  }

  function hear(text) {
    setLog(entries => [...entries, { from: 'you', text }]);
    const earlier = history.current;
    remember('user', text);
    turn({ utterance: text, command: spokenCommand(text), history: earlier });
  }

  async function start() {
    session.current = { ...session.current, isActive: true, token: '', slug };
    setLog([]);
    history.current = [];
    await keepAwake();
    turn({});
  }

  function stop() {
    session.current.isActive = false;
    silence();
    session.current.wakeLock?.release().catch(() => {});
    session.current.wakeLock = null;
    setPhase('idle');
  }

  useEffect(() => {
    function resume() {
      if (document.visibilityState !== 'visible' || !session.current.isActive) return;
      keepAwake();
      if (!session.current.listener) listen();
    }
    document.addEventListener('visibilitychange', resume);
    return () => {
      document.removeEventListener('visibilitychange', resume);
      stop();
    };
  }, []);

  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [log.length, phase]);

  const isRunning = phase !== 'idle';
  const missing = ['listens', 'speaks'].filter(key => !support[key]);

  return (
    <>
      <PageTitle>Voice practice</PageTitle>
      <p className="editor-intro">
        Prototype for admins. Keep this page open and the phone unlocked: it reads questions aloud and listens for your
        answer. You can also just talk: ask why an answer was wrong, ask for a hint, or discuss a topic. Say repeat,
        skip, I give up or stop at any time.
      </p>
      <Status fetch={exams} />
      {missing.length > 0 && (
        <p className="message message-error" role="alert">
          This browser cannot {missing.includes('listens') ? 'listen' : 'speak'}. Use Chrome on Android.
        </p>
      )}
      {exams.data && missing.length === 0 && (
        <div className="voice-panel">
          <div className="voice-controls">
            <select value={slug} onChange={event => setSlug(event.target.value)} disabled={isRunning} aria-label="Exam">
              <option value="">Choose an exam</option>
              {exams.data.map(item => (
                <option key={item.slug} value={item.slug}>
                  {item.code} · {item.title}
                </option>
              ))}
            </select>
            {isRunning ? (
              <button type="button" className="button button-danger voice-main" onClick={stop}>
                Stop
              </button>
            ) : (
              <button type="button" className="button button-primary voice-main" onClick={start} disabled={!slug}>
                Start
              </button>
            )}
          </div>
          <p className="voice-phase" role="status">
            {PHASES[phase]}
            {!support.keepsScreenOn && ' · this browser cannot keep the screen on'}
          </p>
          {isRunning && (
            <div className="voice-controls">
              <button type="button" className="button" onClick={() => turn({ command: 'repeat' })}>
                Repeat
              </button>
              <button type="button" className="button" onClick={() => turn({ command: 'skip' })}>
                Skip
              </button>
            </div>
          )}
          {error && (
            <p className="message message-error" role="alert">
              {error}
            </p>
          )}
          <ol className="voice-chat" aria-label="Conversation" aria-live="polite">
            {log.map((entry, index) => (
              <li key={index} className={`voice-bubble voice-${entry.from}`}>
                {entry.text}
              </li>
            ))}
            {phase === 'thinking' && (
              <li className="voice-bubble voice-agent voice-pending" aria-hidden="true">
                …
              </li>
            )}
            <li ref={chatEnd} aria-hidden="true" />
          </ol>
        </div>
      )}
    </>
  );
}
