import React from 'react';
import { useLibrary } from '../api';
import './Library.css';

export default function HadithList({ onBack, onSelectCollection }) {
  const { data, error } = useLibrary('/library/hadith');
  return (
    <section className="library-page" aria-labelledby="hadith-heading">
      <header className="library-head">
        <button type="button" className="back-button" onClick={onBack}>← Back to search</button>
        <div>
          <p className="eyebrow">Canonical library</p>
          <h1 id="hadith-heading">Sahih al-Bukhari</h1>
          <p className="library-lede">
            Browse the chapters available from the authorized local corpus. Within a chapter, each
            narration keeps its source reference and trilingual canonical fields.
          </p>
        </div>
      </header>
      {error && <p className="library-status error" role="alert">{error}</p>}
      {!error && !data && <p className="library-status" role="status">Loading chapters…</p>}
      {data && (
        <div className="section-grid">
          {data.map(entry => (
            <button
              key={entry.id}
              type="button"
              className="section-card chapter-card"
              onClick={() => onSelectCollection(entry)}
            >
              <span className="section-index">Chapter</span>
              <span className="section-chapter">{entry.id}</span>
              <span className="section-en">Sahih al-Bukhari {entry.id}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
