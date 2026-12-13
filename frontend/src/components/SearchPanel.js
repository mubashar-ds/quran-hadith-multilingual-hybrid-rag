import React from 'react';
import SearchBar from './SearchBar';

const CORPUS_OPTIONS = [
  { value: 'quran', label: 'Quran' },
  { value: 'hadith', label: 'Sahih al-Bukhari' },
  { value: 'both', label: 'Combined' },
];

const MODE_OPTIONS = [
  { value: 'hybrid', label: 'Hybrid RRF' },
  { value: 'semantic', label: 'Semantic' },
  { value: 'lexical', label: 'Learned sparse' },
];

const RESPONSE_OPTIONS = [
  { value: 'search', label: 'Retrieval only' },
  { value: 'answer', label: 'Grounded answer' },
];

const MODE_NOTES = {
  hybrid: 'Native reciprocal rank fusion fuses dense and learned-sparse rankings inside Qdrant.',
  semantic: 'Dense BGE-M3 cosine similarity over the selected corpus.',
  lexical: 'Learned sparse BGE-M3 weights matched by Qdrant.',
};

const EXAMPLES = [
  { lang: 'en', dir: 'ltr', text: 'patience during hardship' },
  { lang: 'ar', dir: 'rtl', text: 'الصبر عند الشدة' },
  { lang: 'ur', dir: 'rtl', text: 'مشکل وقت میں صبر' },
];

export default function SearchPanel({
  fictional,
  retrievalOnly,
  publicCorpus,
  query,
  onQueryChange,
  corpus,
  onCorpusChange,
  mode,
  onModeChange,
  responseType,
  onResponseTypeChange,
  language,
  onLanguageChange,
  onSubmit,
  busy,
}) {
  return (
    <section className="workbench" aria-labelledby="hero-title">
      <div className="hero">
        <p className="eyebrow">Multilingual hybrid retrieval</p>
        <h1 id="hero-title">
          {fictional ? 'Search fictional transit notes' : publicCorpus ? 'Search the Quran and selected Hadith,' : 'Ask across the Quran and Sahih al-Bukhari,'}{' '}<em>then inspect the evidence.</em>
        </h1>
        <p className="lede">
          Search Arabic, Urdu and English queries against local BGE-M3 embeddings, learned sparse weights
          and native reciprocal rank fusion. Evidence is hydrated from PostgreSQL.
          {!retrievalOnly && ' Grounded answers must cite an exact supplied excerpt.'}
        </p>
        <ol className="pipeline" aria-label="Retrieval and answer pipeline">
          <li><span>01</span><strong>BGE-M3</strong> dense + sparse</li>
          <li><span>02</span><strong>Qdrant</strong> semantic, sparse or RRF</li>
          <li><span>03</span><strong>PostgreSQL</strong> canonical evidence</li>
          {!retrievalOnly && <li><span>04</span><strong>Grounded answer</strong> citation validation</li>}
        </ol>
      </div>

      <form
        className="search-card"
        onSubmit={event => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <SearchBar
          value={query}
          onChange={onQueryChange}
          busy={busy}
          answerMode={responseType === 'answer'}
        />

        <div className="examples">
          <span className="examples-label">Try a query</span>
          {(fictional ? [{ lang: 'en', dir: 'ltr', text: 'Which platform does the blue shuttle depart from?' }] : EXAMPLES).map(example => (
            <button
              key={example.lang}
              type="button"
              className="example-chip"
              lang={example.lang}
              dir={example.dir}
              onClick={() => onQueryChange(example.text)}
            >
              {example.text}
            </button>
          ))}
        </div>

        <div className="controls-grid">
          {!fictional && <SegmentedControl
            legend="Corpus"
            name="corpus"
            value={corpus}
            options={publicCorpus ? CORPUS_OPTIONS.map(item => item.value === 'hadith' ? { ...item, label: 'Hadith' } : item) : CORPUS_OPTIONS}
            onChange={onCorpusChange}
          />}
          <SegmentedControl
            legend="Retrieval"
            name="retrieval"
            value={mode}
            options={MODE_OPTIONS}
            onChange={onModeChange}
          />
          {!retrievalOnly && <>
            <SegmentedControl
              legend="Response"
              name="response"
              value={responseType}
              options={RESPONSE_OPTIONS}
              onChange={onResponseTypeChange}
            />
            <label className="select-field">
              <span>Answer language</span>
              <select
                value={language}
                onChange={event => onLanguageChange(event.target.value)}
                disabled={responseType !== 'answer'}
              >
                <option value="en">English</option>
                <option value="ar">Arabic</option>
                <option value="ur">Urdu</option>
              </select>
            </label>
          </>}
        </div>

        <p className="control-note">
          <strong>{MODE_NOTES[mode]}</strong>{' '}
          {responseType === 'answer'
            ? 'Answers are generated only when both the corpus is authorized and a provider is configured. Each claim is checked against a supplied evidence ID and exact excerpt.'
            : 'Returns ranked passages and canonical source references without hosted generation.'}
        </p>
      </form>
    </section>
  );
}

function SegmentedControl({ legend, name, value, options, onChange }) {
  return (
    <fieldset className="segmented-field">
      <legend>{legend}</legend>
      <div className="segmented">
        {options.map(option => (
          <label key={option.value} className="segment">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
