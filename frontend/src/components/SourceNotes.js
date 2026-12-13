import React from 'react';

export default function SourceNotes({ notes }) {
  if (!notes || !Object.values(notes).some(Boolean)) return null;
  return (
    <div className="source-notes">
      <strong>Publisher notes and references</strong>
      {Object.entries(notes).filter(([, text]) => text).map(([lang, text]) => (
        <p key={lang} lang={lang} dir={lang === 'en' ? 'ltr' : 'rtl'} style={{ whiteSpace: 'pre-wrap' }}>{text}</p>
      ))}
    </div>
  );
}
