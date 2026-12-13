import SourceNotes from './SourceNotes';
import React from 'react';

const SCORE_META = {
  hybrid: {
    label: 'RRF',
    title: 'Reciprocal rank fusion score. A rank-based ordering value, not a probability or confidence estimate.',
  },
  semantic: {
    label: 'Cosine',
    title: 'Cosine similarity between the query and passage. A ranking value, not a calibrated probability.',
  },
  lexical: {
    label: 'Sparse',
    title: 'Learned-sparse token-weight score. A ranking value, not a calibrated probability.',
  },
};

export default function EvidenceCard({ source, index, mode, fictional, exactMatch }) {
  const isQuran = source.corpus === 'quran';
  const score = Number(source.score);
  const scoreMeta = SCORE_META[mode] || {
    label: 'Score',
    title: 'Retrieval ranking score, not a confidence probability.',
  };
  const metadata = fictional ? [source.source_reference] : isQuran
    ? [source.surah_name_en, source.transliteration, source.surah_type]
    : [source.chapter_id ? `Chapter ${source.chapter_id}` : null,
      source.source_reference ? `Source ${source.source_reference}` : null];
  const metaLine = metadata.filter(Boolean).join(' · ');

  return (
    <details className="evidence-card" id={`evidence-${source.id}`} tabIndex={-1}>
      <summary>
        <span className="evidence-number" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
        <span className="evidence-title">
          <span className="evidence-reference">{source.reference || 'Untitled passage'}</span>
          {metaLine && <span className="evidence-sub">{metaLine}</span>}
        </span>
        <span className={`corpus-tag ${fictional ? 'fictional' : source.corpus}`}>
          {fictional ? 'Fictional' : isQuran ? 'Quran' : 'Hadith'}
        </span>
        {exactMatch ? <span className="evidence-score">Reference match</span> : (
        <span className="evidence-score" title={scoreMeta.title}>
          <span className="score-type">{scoreMeta.label}</span>
          <span>{Number.isFinite(score) ? score.toFixed(4) : '—'}</span>
        </span>)}
      </summary>
      <div className="evidence-body">
        <LanguageBlock label="Arabic" lang="ar" dir="rtl" className="text-ar" text={source.arabic_text} />
        <LanguageBlock label="Urdu" lang="ur" dir="rtl" className="text-ur" text={source.urdu_text} />
        <LanguageBlock label="English" lang="en" dir="ltr" className="text-en" text={source.english_text} />
        <SourceNotes notes={source.source_notes} />
      </div>
    </details>
  );
}

function LanguageBlock({ label, lang, dir, className, text }) {
  return (
    <div className="language-block">
      <span className="language-label">{label}</span>
      <p className={className} lang={lang} dir={dir}>
        {text || 'Not available in this record.'}
      </p>
    </div>
  );
}
