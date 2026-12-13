import React from 'react';
import './SearchResults.css';
import EvidenceCard from './EvidenceCard';
import TechnicalDetails from './TechnicalDetails';

const CORPUS_LABELS = { quran: 'Quran', hadith: 'Sahih al-Bukhari', both: 'Combined corpus' };
const MODE_LABELS = { semantic: 'Semantic', lexical: 'Learned sparse', hybrid: 'Hybrid RRF' };
const LANGUAGE_LABELS = { en: 'English', ar: 'Arabic', ur: 'Urdu' };
const CLAIM_LABELS = {
  en: { source_statement: 'Source statement', synthesis: 'Interpretive synthesis' },
  ar: { source_statement: '\u0645\u0627 \u064a\u0630\u0643\u0631\u0647 \u0627\u0644\u0645\u0635\u062f\u0631', synthesis: '\u062e\u0644\u0627\u0635\u0629 \u062a\u0641\u0633\u064a\u0631\u064a\u0629' },
  ur: { source_statement: '\u0645\u0627\u062e\u0630 \u06a9\u0627 \u0628\u06cc\u0627\u0646', synthesis: '\u062a\u0641\u0633\u06cc\u0631\u06cc \u062e\u0644\u0627\u0635\u06c1' },
};
const RTL_LANGUAGES = new Set(['ar', 'ur']);
const SCORE_NOTES = {
  hybrid: 'RRF scores order passages by reciprocal rank fusion. They are not probabilities or confidence values.',
  semantic: 'Cosine scores order passages by vector similarity. They are not calibrated confidence probabilities.',
  lexical: 'Learned-sparse scores order passages by token-weight match. They are not calibrated confidence probabilities.',
};

const FALLBACK_REASONS = {
  corpus_not_authorized: {
    title: 'Hosted generation is disabled for this corpus',
    body: 'Retrieved evidence remains available below. Corpus authorization is an operator setting, not a browser option.',
  },
  provider_not_configured: {
    title: 'Hosted generation is not configured',
    body: 'No provider key is active in this environment. Retrieval-only search remains fully available.',
  },
  provider_rate_limited: {
    title: 'The provider is rate-limiting requests',
    body: 'The retrieved sources are unchanged. Retry later or continue with retrieval-only mode.',
  },
  provider_budget_exhausted: {
    title: 'The local generation budget is exhausted',
    body: 'The retrieved sources are unchanged. Retrieval-only mode remains fully functional.',
  },
  provider_busy: {
    title: 'The generator is busy',
    body: 'Two calls per worker may run at once. The retrieved sources are unchanged; retry shortly.',
  },
  provider_timeout: {
    title: 'Generation timed out',
    body: 'The provider did not finish within the local deadline. The retrieved sources are unchanged.',
  },
  provider_unavailable: {
    title: 'The provider is unavailable',
    body: 'The generated answer could not be completed. The retrieved sources are unchanged.',
  },
  provider_output_limit: {
    title: 'The answer reached its generation limit',
    body: 'The provider did not return a complete answer. You can still inspect the retrieved evidence.',
  },
  invalid_provider_output: {
    title: 'The provider returned an unusable response',
    body: 'The output did not match the bounded answer schema. The retrieved sources are unchanged.',
  },
  invalid_answer_language: {
    title: 'The answer did not use the requested writing system',
    body: 'The generated explanation was withheld. The retrieved evidence remains available.',
  },
  invalid_attribution: {
    title: 'The answer used an unverified source attribution',
    body: 'The generated explanation was withheld. The cited source texts remain available below.',
  },
  invalid_citations: {
    title: 'The generated citations did not pass validation',
    body: 'At least one claim did not match a supplied evidence ID and exact excerpt. No generated text is shown.',
  },
  insufficient_evidence: {
    title: 'The evidence was insufficient for an answer',
    body: 'The model abstained instead of inventing an explanation. Inspect the retrieved sources below.',
  },
  no_usable_evidence: {
    title: 'No usable evidence passages were available',
    body: 'The retrieved rows could not supply a sufficient excerpt. The source list is shown below.',
  },
  no_evidence: {
    title: 'No evidence was retrieved',
    body: 'Try a broader query, another retrieval mode, or a different corpus selection.',
  },
};

export default function SearchResults({ result, onClear }) {
  const { kind, data } = result;
  const isAnswer = kind === 'answer';
  const retrieval = isAnswer ? data.retrieval : data;
  const fictional = retrieval?.dataset_kind === 'fictional_demo';
  const selectedHadith = retrieval?.dataset_kind === 'public_corpus' && retrieval?.corpus === 'hadith';
  const sources = retrieval?.top_results || [];
  const status = isAnswer ? data.status : null;
  const answerLanguage = isAnswer ? (data.answer_language || 'en') : null;

  function revealSource(sourceId) {
    const element = document.getElementById(`evidence-${sourceId}`);
    if (!element) return;
    element.open = true;
    element.scrollIntoView?.({ block: 'nearest' });
    element.querySelector('summary')?.focus();
  }

  return (
    <section className="results-card" aria-labelledby="results-heading">
      <header className="results-head">
        <div className="results-title">
          <p className="eyebrow">Result</p>
          <h2 id="results-heading">
            {status === 'answered' ? 'Grounded answer' : 'Retrieval result'}
          </h2>
          <p className="result-query" dir="auto">{retrieval?.query}</p>
        </div>
        <div className="results-actions">
          <div className="result-meta">
            <span className="meta-chip">{fictional ? 'Fictional demo' : selectedHadith ? 'Selected Hadith' : CORPUS_LABELS[retrieval?.corpus] || retrieval?.corpus}</span>
            <span className="meta-chip">{MODE_LABELS[retrieval?.mode] || retrieval?.mode}</span>
            <span className="meta-chip">{sources.length} {sources.length === 1 ? 'source' : 'sources'}</span>
            {isAnswer && <StatusChip status={status} />}
          </div>
          <button type="button" className="text-button" onClick={onClear}>Clear results</button>
        </div>
      </header>

      {status === 'answered' && (
        <AnswerPanel
          answer={data}
          answerLanguage={answerLanguage}
          onCite={revealSource}
        />
      )}

      {status === 'abstained' && (
        <Notice
          tone="warn"
          label="Abstained"
          reason={FALLBACK_REASONS[data.reason] || FALLBACK_REASONS.insufficient_evidence}
        />
      )}

      {status === 'retrieval_only' && (
        <Notice
          tone="info"
          label="Retrieval-only fallback"
          reason={FALLBACK_REASONS[data.reason] || {
            title: 'The answer could not be generated',
            body: 'The retrieved evidence is shown unchanged below.',
          }}
        />
      )}

      <section className="evidence-section" aria-labelledby="evidence-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">{fictional ? 'Fictional sources' : 'Canonical sources'}</p>
            <h3 id="evidence-heading">Retrieved evidence</h3>
          </div>
          <span className="section-count">{sources.length} passages</span>
        </div>
        <p className="score-note">
          {retrieval?.exact_match ? 'Matched by publisher reference.' : SCORE_NOTES[retrieval?.mode] || 'Scores are retrieval ranking values, not confidence probabilities.'}
        </p>
        {!sources.length && (
          <p className="empty-evidence">
            No passages were returned. Try a broader query or a different corpus selection.
          </p>
        )}
        {sources.map((source, index) => (
          <EvidenceCard
            key={source.id || `${source.corpus}-${index}`}
            source={source}
            fictional={fictional}
            index={index}
            mode={retrieval?.mode}
            exactMatch={retrieval?.exact_match}
          />
        ))}
      </section>

      <TechnicalDetails answer={isAnswer ? data : null} retrieval={retrieval} language={answerLanguage} />
    </section>
  );
}

function StatusChip({ status }) {
  const label = { answered: 'Answered', abstained: 'Abstained', retrieval_only: 'Retrieval only' }[status] || status;
  return <span className={`status-chip ${status}`}>{label}</span>;
}

function AnswerPanel({ answer, answerLanguage, onCite }) {
  const direction = RTL_LANGUAGES.has(answerLanguage) ? 'rtl' : 'ltr';
  return (
    <section className="answer-card" aria-labelledby="answer-heading">
      <div className="answer-head">
        <div>
          <p className="eyebrow">Generated from retrieved evidence</p>
          <h3 id="answer-heading">Answer in {LANGUAGE_LABELS[answerLanguage] || answerLanguage}</h3>
        </div>
        {answer.model && (
          <span className="model-chip" title={answer.model}>
            {answer.model.split('/').pop()}
          </span>
        )}
      </div>
      <p className="answer-disclaimer">
        AI-generated explanation, not a religious ruling. Citations are validated for source membership and
        an exact excerpt; factual support is assessed separately.
      </p>
      <div className="answer-body" lang={answerLanguage} dir={direction}>
        {answer.claims.map((claim, index) => (
          <article className="claim" key={`${claim.source_id}-${index}`}>
            {CLAIM_LABELS[answerLanguage]?.[claim.kind] && (
              <span className="quote-label">{CLAIM_LABELS[answerLanguage][claim.kind]}</span>
            )}
            <p className="claim-text">{claim.text}</p>
            {(claim.citations || [claim]).map((citation, citationIndex) => (
              <React.Fragment key={citation.source_id}>
                <a
                  className="citation-link"
                  href={`#evidence-${citation.source_id}`}
                  aria-label={`Open cited source: ${citation.reference}`}
                  onClick={event => {
                    event.preventDefault();
                    onCite(citation.source_id);
                  }}
                >
                  <span className="citation-number" aria-hidden="true">
                    {citationIndex === 0 ? index + 1 : `${index + 1}.${citationIndex + 1}`}
                  </span>
                  <span>{citation.reference}</span>
                </a>
                {citation.quote && (
                  <div className="claim-quote">
                    <span className="quote-label">Exact excerpt</span>
                    <blockquote dir="auto">{citation.quote}</blockquote>
                  </div>
                )}
              </React.Fragment>
            ))}
          </article>
        ))}
      </div>
    </section>
  );
}

function Notice({ tone, label, reason }) {
  return (
    <div className={`notice ${tone}`} role="status">
      <span className="notice-label">{label}</span>
      <div>
        <h3>{reason.title}</h3>
        <p>{reason.body}</p>
      </div>
    </div>
  );
}
