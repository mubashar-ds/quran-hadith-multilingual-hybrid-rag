import React from 'react';
import { useLibrary } from '../api';
import './Library.css';

export default function SurahList({ onBack, onSelectSurah }) {
  const { data, error } = useLibrary('/library/quran');
  return (
    <section className="library-page" aria-labelledby="quran-heading">
      <header className="library-head">
        <button type="button" className="back-button" onClick={onBack}>← Back to search</button>
        <div>
          <p className="eyebrow">Canonical library</p>
          <h1 id="quran-heading">Quran</h1>
          <p className="library-lede">
            Browse the canonical passages provisioned in the local PostgreSQL store. Select a surah to
            read the Arabic, Urdu and English fields with their references.
          </p>
        </div>
      </header>
      {error && <p className="library-status error" role="alert">{error}</p>}
      {!error && !data && <p className="library-status" role="status">Loading sections…</p>}
      {data && (
        <div className="section-grid">
          {data.map(entry => (
            <button
              key={entry.id}
              type="button"
              className="section-card"
              onClick={() => onSelectSurah(entry)}
            >
              <span className="section-index">{String(entry.id).padStart(3, '0')}</span>
              {entry.name_ar && (
                <span className="section-ar" lang="ar" dir="rtl">{entry.name_ar}</span>
              )}
              <span className="section-en">{entry.name_en || `Surah ${entry.id}`}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
