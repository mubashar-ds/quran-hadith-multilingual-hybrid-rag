import SourceNotes from './SourceNotes';
import React, { useState } from 'react';
import { useLibrary } from '../api';
import './Library.css';

const PAGE_SIZE = 50;

export default function HadithDetail({ section, onBack, publicCorpus }) {
  const [offset, setOffset] = useState(0);
  const { data, error } = useLibrary(`/library/hadith/${section.id}?limit=${PAGE_SIZE}&offset=${offset}`);
  const items = data?.items || [];
  return (
    <section className="library-page" aria-labelledby="chapter-heading">
      <header className="library-head detail-head">
        <button type="button" className="back-button" onClick={onBack}>← {publicCorpus ? 'All collections' : 'All chapters'}</button>
        <div>
          <p className="eyebrow">{publicCorpus ? 'HadeethEnc collection' : 'Sahih al-Bukhari chapter'} {section.id}</p>
          <h1 id="chapter-heading">{section.name_en || (publicCorpus ? 'Topic ' : 'Chapter ') + section.id}</h1>
          <p className="library-lede">
            Canonical narrations in this chapter, with edition-scoped source references.
          </p>
        </div>
      </header>
      {error && <p className="library-status error" role="alert">{error}</p>}
      {!error && !data && <p className="library-status" role="status">Loading narrations…</p>}
      {data && !items.length && <p className="library-status">No narrations on this page.</p>}
      <div className="passage-list">
        {items.map(item => (
          <article className="passage-card" key={item.id}>
            <header className="passage-head">
              <h2>{item.reference}</h2>
              {item.number && <span className="passage-number">Source {item.number}</span>}
            </header>
            <div className="passage-languages">
              <div>
                <span className="language-label">Arabic</span>
                <p className="text-ar" lang="ar" dir="rtl">{item.arabic_text}</p>
              </div>
              <div>
                <span className="language-label">Urdu</span>
                <p className="text-ur" lang="ur" dir="rtl">{item.urdu_text}</p>
              </div>
              <div>
                <span className="language-label">English</span>
                <p className="text-en" lang="en" dir="ltr">{item.english_text}</p>
              </div>
            </div>
            <SourceNotes notes={item.source_notes} />
          </article>
        ))}
      </div>
      {data && (items.length > 0 || offset > 0) && (
        <nav className="pagination" aria-label="Narration pages">
          <button
            type="button"
            className="secondary-button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </button>
          <span className="pagination-label">
            {items.length
              ? `Passages ${offset + 1}–${offset + items.length}`
              : 'No passages at this offset'}
          </span>
          <button
            type="button"
            className="secondary-button"
            disabled={data.next_offset == null}
            onClick={() => setOffset(data.next_offset)}
          >
            Next
          </button>
        </nav>
      )}
    </section>
  );
}
