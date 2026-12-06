import { useLayoutEffect, useRef, useState } from 'react';
import { api } from '../lib/api.js';
import { insertAt } from '../lib/listOps.js';
import { applyFormat } from '../lib/markdownFormat.js';
import { joinSegments, replaceImageUrl, splitSegments } from '../lib/markdownImages.js';
import CropEditor from './CropEditor.jsx';
import Icon from './Icon.jsx';
import RichText from './RichText.jsx';
import { Field } from './FormBits.jsx';

const FORMATS = [
  { kind: 'bold', icon: 'bold', title: 'Bold' },
  { kind: 'italic', icon: 'italic', title: 'Italic' },
  { kind: 'underline', icon: 'underline', title: 'Underline' },
  { kind: 'strike', icon: 'strike', title: 'Strikethrough' },
  { kind: 'code', icon: 'code', title: 'Code' },
  { kind: 'heading', icon: 'heading', title: 'Heading' },
  { kind: 'bullet', icon: 'list-bullet', title: 'Bulleted list' },
  { kind: 'numbered', icon: 'list-number', title: 'Numbered list' },
  { kind: 'link', icon: 'link', title: 'Link' },
];

function SegmentTextarea({ control, id, text, rows, placeholder, onChange, onPaste, onCaret, inputRef }) {
  const element = useRef(null);
  useLayoutEffect(() => {
    element.current.style.height = 'auto';
    element.current.style.height = `${element.current.scrollHeight + 2}px`;
  }, [text]);
  return (
    <textarea
      {...(control ?? {})}
      id={id}
      ref={node => {
        element.current = node;
        inputRef(node);
      }}
      className="editor-textarea"
      rows={rows}
      value={text}
      placeholder={placeholder}
      onChange={event => onChange(event.target.value)}
      onPaste={onPaste}
      onSelect={event => onCaret(event.target.selectionStart, event.target.selectionEnd)}
    />
  );
}

/**
 * A Markdown text field where the app's own pictures show in place of their `![](…)` link; click a
 * picture to crop it. `hasPreview` adds Write/Preview tabs (for places without a live preview); `hasImages`
 * false removes picture upload.
 */
export default function MarkdownField({
  id,
  label,
  hint,
  value,
  onChange,
  error,
  isRequired = false,
  rows = 5,
  placeholder = '',
  hasPreview = true,
  hasImages = true,
}) {
  const fileInput = useRef(null);
  const caret = useRef({ segment: null, offset: 0, end: 0 });
  const textareas = useRef([]);
  const [mode, setMode] = useState('write');
  const [uploadError, setUploadError] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isDropTarget, setIsDropTarget] = useState(false);
  const [cropping, setCropping] = useState(null);
  const segments = splitSegments(value);
  const latest = useRef({ value, onChange });
  latest.current = { value, onChange };

  function caretPosition() {
    const current = latest.current.value ?? '';
    const { segment, offset } = caret.current;
    if (segment === null) return current.length;
    const before = splitSegments(current).slice(0, segment);
    return Math.min(joinSegments(before).length + offset, current.length);
  }

  async function upload(file) {
    const position = caretPosition();
    setIsUploading(true);
    setUploadError(null);
    try {
      const { url } = await api.uploadImage(file);
      const current = latest.current.value ?? '';
      latest.current.onChange(insertAt(current, Math.min(position, current.length), `\n![image](${url})\n`));
    } catch (uploadFailure) {
      setUploadError(uploadFailure.message);
    } finally {
      setIsUploading(false);
    }
  }

  function handleFile(event) {
    const file = event.target.files[0];
    event.target.value = '';
    if (file) upload(file);
  }

  function imageFrom(dataTransfer) {
    return [...(dataTransfer?.files ?? [])].find(file => file.type.startsWith('image/'));
  }

  function handlePaste(event) {
    if (!hasImages) return;
    const image = imageFrom(event.clipboardData);
    if (!image) return;
    event.preventDefault();
    upload(image);
  }

  function handleDrop(event) {
    setIsDropTarget(false);
    if (!hasImages) return;
    const image = imageFrom(event.dataTransfer);
    if (!image) return;
    event.preventDefault();
    upload(image);
  }

  function format(kind) {
    const index = caret.current.segment ?? segments.length - 1;
    const text = segments[index]?.text ?? '';
    const start = caret.current.segment === null ? text.length : Math.min(caret.current.offset, text.length);
    const end = caret.current.segment === null ? text.length : Math.min(caret.current.end, text.length);
    const result = applyFormat(text, start, end, kind);
    changeSegment(index, { text: result.text });
    caret.current = { segment: index, offset: result.start, end: result.end };
    requestAnimationFrame(() => {
      const element = textareas.current[index];
      if (!element) return;
      element.focus();
      element.setSelectionRange(result.start, result.end);
    });
  }

  function changeSegment(index, next) {
    onChange(joinSegments(segments.map((segment, at) => (at === index ? { ...segment, ...next } : segment))));
  }

  function removeSegment(index) {
    setCropping(null);
    onChange(joinSegments(segments.filter((_, at) => at !== index)));
  }

  return (
    <Field id={id} label={label} hint={hint} error={error ?? uploadError} isRequired={isRequired}>
      {control => (
        <div
          className={`markdown-field ${isDropTarget ? 'is-drop-target' : ''}`}
          onDragOver={event => {
            if ([...event.dataTransfer.types].includes('Files')) {
              event.preventDefault();
              setIsDropTarget(true);
            }
          }}
          onDragLeave={() => setIsDropTarget(false)}
          onDrop={handleDrop}
        >
          <div className="markdown-toolbar">
            {hasPreview &&
              ['write', 'preview'].map(tab => (
                <button
                  key={tab}
                  type="button"
                  className={mode === tab ? 'is-active' : ''}
                  onClick={() => setMode(tab)}
                >
                  {tab === 'write' ? 'Write' : 'Preview'}
                </button>
              ))}
            {mode === 'write' || !hasPreview ? (
              <div className="markdown-formats" role="group" aria-label="Formatting">
                {FORMATS.map(item => (
                  <button
                    key={item.kind}
                    type="button"
                    className="markdown-format"
                    title={item.title}
                    aria-label={item.title}
                    onMouseDown={event => event.preventDefault()}
                    onClick={() => format(item.kind)}
                  >
                    <Icon name={item.icon} />
                  </button>
                ))}
              </div>
            ) : null}
            {hasImages && (
              <>
                <button
                  type="button"
                  className="markdown-image"
                  onClick={() => fileInput.current.click()}
                  disabled={isUploading}
                >
                  {isUploading ? 'Uploading…' : '+ Image'}
                </button>
                <input
                  ref={fileInput}
                  type="file"
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  hidden
                  onChange={handleFile}
                />
              </>
            )}
          </div>
          {mode === 'write' || !hasPreview ? (
            <div className="markdown-segments">
              {segments.map((segment, index) =>
                segment.type === 'text' ? (
                  <SegmentTextarea
                    key={index}
                    control={index === 0 ? control : null}
                    id={index === 0 ? control?.id : undefined}
                    text={segment.text}
                    rows={segments.length === 1 ? rows : 1}
                    placeholder={segments.length === 1 ? placeholder : ''}
                    onChange={text => changeSegment(index, { text })}
                    onPaste={handlePaste}
                    inputRef={node => (textareas.current[index] = node)}
                    onCaret={(offset, end) => (caret.current = { segment: index, offset, end })}
                  />
                ) : (
                  <div key={index} className="markdown-picture">
                    {cropping === index ? (
                      <CropEditor
                        url={segment.url}
                        onApply={newUrl =>
                          onChange(replaceImageUrl(latest.current.value ?? '', imageStart(segments, index), newUrl))
                        }
                        onClose={() => setCropping(null)}
                      />
                    ) : (
                      <>
                        <button
                          type="button"
                          className="markdown-picture-button"
                          title="Click to crop"
                          aria-label={`Crop picture${segment.alt ? `: ${segment.alt}` : ''}`}
                          onClick={() => setCropping(index)}
                        >
                          <img src={segment.url} alt={segment.alt} />
                        </button>
                        <button
                          type="button"
                          className="markdown-picture-remove"
                          aria-label="Remove picture"
                          title="Remove picture"
                          onClick={() => removeSegment(index)}
                        >
                          ×
                        </button>
                      </>
                    )}
                  </div>
                ),
              )}
            </div>
          ) : (
            <div className="markdown-preview">
              {value.trim() ? <RichText markdown={value} /> : <p className="hint">Nothing to preview.</p>}
            </div>
          )}
        </div>
      )}
    </Field>
  );
}

function imageStart(segments, index) {
  return joinSegments(segments.slice(0, index)).length;
}
