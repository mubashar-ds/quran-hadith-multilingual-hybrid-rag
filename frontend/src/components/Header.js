import React from 'react';

const NAV_ITEMS = [
  { id: 'search', label: 'Search' },
  { id: 'quran', label: 'Quran' },
  { id: 'hadith', label: 'Sahih al-Bukhari' },
];

const CORPUS_LABELS = { quran: 'Quran', hadith: 'Sahih al-Bukhari' };

export default function Header({ page, onNavigate, dataset, fictional, publicCorpus }) {
  return (
    <header className="site-header">
      <div className="header-inner">
        <button
          type="button"
          className="brand"
          onClick={() => onNavigate('search')}
          aria-label={fictional ? 'Fictional retrieval demo home' : 'Quran and Hadith Atlas home'}
        >
          <span className="brand-mark" aria-hidden="true">ق</span>
          <span className="brand-copy">
            <span className="brand-name">{fictional ? 'Fictional Retrieval Demo' : 'Quran\u2013Hadith Multilingual Hybrid RAG'}</span>
            <span className="brand-sub">Multilingual retrieval lab</span>
          </span>
        </button>
        <nav className="site-nav" aria-label="Primary">
          {NAV_ITEMS.filter(item => !fictional || item.id === 'search').map(item => (
            <button
              key={item.id}
              type="button"
              className="nav-item"
              aria-current={page === item.id ? 'page' : undefined}
              onClick={() => onNavigate(item.id)}
            >
              {publicCorpus && item.id === 'hadith' ? 'Hadith' : item.label}
            </button>
          ))}
        </nav>
      </div>
      <DatasetBanner dataset={dataset} />
      {publicCorpus && (
        <details className="dataset-banner">
          <summary>Source editions, translation credits and notices</summary>
          <div>
            <p>The HadeethEnc selection is distinct from the private Sahih al-Bukhari research index.</p>
            {dataset.data.sources.map(source => (
              <div key={source.corpus + source.language}>
                <a href={source.url}>{source.label}</a> ({source.language}, {source.version})
                <p style={{ whiteSpace: 'pre-wrap' }}>{source.notice}</p>
              </div>
            ))}
            <a href="https://github.com/mubashar-ds/quran-hadith-multilingual-hybrid-rag">GitHub source</a>
          </div>
        </details>
      )}
    </header>
  );
}

function DatasetBanner({ dataset = { status: 'loading' } }) {
  if (dataset.status === 'error') {
    return (
      <div className="dataset-banner" role="note" aria-live="polite">
        <span className="banner-dot error" aria-hidden="true" />
        <span>
          <strong>Active dataset status unavailable.</strong> Start the local API to confirm indexed
          coverage and generation authorization.
        </span>
      </div>
    );
  }

  if (dataset.status !== 'ready') {
    return (
      <div className="dataset-banner" role="note" aria-live="polite">
        <span className="banner-dot loading" aria-hidden="true" />
        <span>
          <strong>Active local dataset.</strong> Checking indexed coverage…
        </span>
      </div>
    );
  }

  const { data } = dataset;
  const quran = Number(data.counts?.quran || 0).toLocaleString('en-US');
  const hadith = Number(data.counts?.hadith || 0).toLocaleString('en-US');
  const indexed = Number(data.indexed_passages || 0).toLocaleString('en-US');
  const generation = generationLabel(data);
  const fictional = data.kind === "fictional_demo";

  return (
    <div className="dataset-banner" role="note" aria-live="polite">
      <span className={`banner-dot ${data.consistent ? 'ready' : 'error'}`} aria-hidden="true" />
      <span>
        <strong>{fictional ? "Fictional demo. Non-scriptural transit notes." : data.kind === "public_corpus" ? "Public source editions." : "Active local dataset."}</strong>{' '}
        {fictional
          ? `${indexed} indexed fictional notes.`
          : `${indexed} indexed passages \u00b7 ${quran} Quran verses \u00b7 ${hadith} ${data.kind === "public_corpus" ? "HadeethEnc" : "Sahih al-Bukhari"} narrations.`}{' '}
        {fictional ? (data.provider_configured ? "Hosted generation is limited to fixed fictional prompts." : "Hosted generation is off.") : generation}
        {!data.consistent && ' The index and canonical record counts differ; verify ingestion before relying on results.'}
      </span>
    </div>
  );
}

function generationLabel(data) {
  const authorized = (data.authorized_corpora || []).map(name => CORPUS_LABELS[name] || name);
  if (data.provider_configured && authorized.length) {
    return `Hosted generation is enabled for ${authorized.join(' and ')}.`;
  }
  if (data.provider_configured) {
    return 'Hosted generation is configured but no corpus is authorized.';
  }
  return 'Hosted generation is off; retrieval remains local.';
}
