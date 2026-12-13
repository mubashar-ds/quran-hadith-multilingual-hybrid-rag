import React from 'react';

const MODE_LABELS = { semantic: 'Semantic', lexical: 'Learned sparse', hybrid: 'Hybrid RRF' };
const CORPUS_LABELS = { quran: 'Quran', hadith: 'Sahih al-Bukhari', both: 'Combined corpus' };
const LANGUAGE_LABELS = { en: 'English', ar: 'Arabic', ur: 'Urdu' };
const SCORE_LABELS = {
  semantic: 'Cosine similarity',
  lexical: 'Learned-sparse score',
  hybrid: 'RRF rank-fusion score',
};
const STATUS_LABELS = {
  answered: 'Answered',
  abstained: 'Abstained',
  retrieval_only: 'Retrieval only',
};

export default function TechnicalDetails({ answer, retrieval, language }) {
  const timings = retrieval?.latency_ms || {};
  const answerTimings = answer?.latency_ms || {};
  const usage = answer?.usage;
  const latencyRows = [
    ['Query embedding', timings.embedding],
    ['Vector retrieval', timings.retrieval],
    ['Evidence hydration', timings.hydration],
    ['Retrieval total', timings.total],
  ];
  if (answer) {
    if (Number(answerTimings.generation) > 0) {
      latencyRows.push(['Answer generation', answerTimings.generation]);
    }
    latencyRows.push(['End-to-end total', answerTimings.total]);
  }
  const visibleLatencyRows = latencyRows.filter(([, value]) => Number.isFinite(value));
  const tokenRows = usage
    ? [
      ['Prompt tokens', usage.prompt_tokens],
      ['Completion tokens', usage.completion_tokens],
      ['Total tokens', usage.total_tokens],
    ].filter(([, value]) => value != null)
    : [];

  return (
    <details className="technical-card">
      <summary>
        <span>Technical details</span>
        <span className="tech-summary-note">Latency, model and token usage</span>
      </summary>
      <div className="tech-body">
        <section className="tech-column" aria-label="Latency">
          <h4>Latency</h4>
          {visibleLatencyRows.length ? (
            <dl>
              {visibleLatencyRows.map(([label, value]) => (
                <Row key={label} label={label} value={`${value.toFixed(1)} ms`} />
              ))}
            </dl>
          ) : <p className="tech-muted">Not reported.</p>}
        </section>

        <section className="tech-column" aria-label="Generation">
          <h4>Generation</h4>
          <dl>
            <Row label="Status" value={answer ? STATUS_LABELS[answer.status] || answer.status : 'Retrieved only'} />
            <Row label="Model" value={answer?.model || 'Not used'} />
            {answer && <Row label="Answer language" value={LANGUAGE_LABELS[language] || language} />}
            {tokenRows.map(([label, value]) => (
              <Row key={label} label={label} value={Number(value).toLocaleString('en-US')} />
            ))}
          </dl>
          {!tokenRows.length && <p className="tech-muted">Token usage was not reported for this response.</p>}
        </section>

        <section className="tech-column" aria-label="Request">
          <h4>Request</h4>
          <dl>
            <Row label="Retrieval mode" value={MODE_LABELS[retrieval?.mode] || retrieval?.mode} />
            <Row label="Ranking score" value={SCORE_LABELS[retrieval?.mode] || 'Not reported'} />
            <Row label="Corpus" value={retrieval?.dataset_kind === 'fictional_demo' ? 'Fictional demo' : retrieval?.dataset_kind === 'public_corpus' && retrieval?.corpus === 'hadith' ? 'Selected Hadith' : CORPUS_LABELS[retrieval?.corpus] || retrieval?.corpus} />
            <Row label="Sources" value={retrieval?.top_results?.length ?? 0} />
          </dl>
          <div className="tech-query">
            <span>Processed query</span>
            <p dir="auto">{retrieval?.processed_query || retrieval?.query || '—'}</p>
          </div>
        </section>
      </div>
      <p className="tech-footnote">
        Latency is measured server-side. Retrieval stages come from the search response; generation and
        end-to-end totals come from the answer response. Token counts are provider-reported when available.
        Ranking scores are method-specific ordering values, not confidence probabilities.
      </p>
    </details>
  );
}

function Row({ label, value }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </>
  );
}
