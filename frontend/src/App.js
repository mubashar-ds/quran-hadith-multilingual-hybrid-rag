import React, { useState } from 'react';
import './App.css';
import Header from './components/Header';
import Footer from './components/Footer';
import SearchPanel from './components/SearchPanel';
import SearchResults from './components/SearchResults';
import SurahList from './components/SurahList';
import SurahDetail from './components/SurahDetail';
import HadithList from './components/HadithList';
import HadithDetail from './components/HadithDetail';
import { apiRequest, useDatasetStatus } from './api';

export default function App() {
  const [page, setPage] = useState('search');
  const [section, setSection] = useState(null);
  const dataset = useDatasetStatus();
  const publicCorpus = dataset.data?.kind === 'public_corpus';
  const fictional = dataset.data?.kind === 'fictional_demo' || process.env.REACT_APP_FICTIONAL_DEMO === '1';

  const [query, setQuery] = useState('');
  const [corpus, setCorpus] = useState('both');
  const [mode, setMode] = useState('hybrid');
  const [selectedResponse, setResponseType] = useState('search');
  const retrievalOnly = process.env.REACT_APP_RETRIEVAL_ONLY === '1';
  const responseType = retrievalOnly ? 'search' : selectedResponse;
  const [language, setLanguage] = useState('en');

  const [result, setResult] = useState(null);
  const [searchError, setSearchError] = useState(null);
  const [isSearching, setIsSearching] = useState(false);

  function navigate(nextPage) {
    setPage(nextPage);
    setSection(null);
  }

  async function handleSearch() {
    const text = query.trim();
    if (!text || isSearching) return;
    const request = {
      text,
      top_k: 5,
      corpus: fictional ? 'hadith' : corpus,
      mode,
      ...(responseType === 'answer' ? { answer_language: language } : {}),
    };
    setResult(null);
    setSearchError(null);
    setIsSearching(true);
    try {
      const data = await apiRequest(responseType === 'answer' ? '/answer' : '/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
      });
      setResult({ kind: responseType, data });
    } catch (error) {
      setSearchError(error.message || 'The request could not be completed.');
    } finally {
      setIsSearching(false);
    }
  }

  return (
    <div className="app-shell">
      <Header page={page} onNavigate={navigate} dataset={dataset} fictional={fictional} publicCorpus={publicCorpus} />
      <main className="app-main">
        {(page === 'search' || fictional) && (
          <>
            <SearchPanel
              fictional={fictional}
              retrievalOnly={retrievalOnly}
              publicCorpus={publicCorpus}
              query={query}
              onQueryChange={setQuery}
              corpus={corpus}
              onCorpusChange={setCorpus}
              mode={mode}
              onModeChange={setMode}
              responseType={responseType}
              onResponseTypeChange={setResponseType}
              language={language}
              onLanguageChange={setLanguage}
              onSubmit={handleSearch}
              busy={isSearching}
            />
            <div className="results-region" aria-live="polite">
              {isSearching && <LoadingState responseType={responseType} />}
              {!isSearching && searchError && (
                <ErrorState message={searchError} onRetry={handleSearch} />
              )}
              {!isSearching && !searchError && result && (
                <SearchResults result={result} onClear={() => setResult(null)} />
              )}
            </div>
          </>
        )}
        {!fictional && page === 'quran' && !section && (
          <SurahList
            onBack={() => navigate('search')}
            onSelectSurah={entry => {
              setSection(entry);
            }}
          />
        )}
        {!fictional && page === 'quran' && section && (
          <SurahDetail section={section} onBack={() => setSection(null)} />
        )}
        {!fictional && page === 'hadith' && !section && (
          <HadithList
            publicCorpus={publicCorpus}
            onBack={() => navigate('search')}
            onSelectCollection={entry => {
              setSection(entry);
            }}
          />
        )}
        {!fictional && page === 'hadith' && section && (
          <HadithDetail publicCorpus={publicCorpus} section={section} onBack={() => setSection(null)} />
        )}
      </main>
      <Footer />
    </div>
  );
}

function LoadingState({ responseType }) {
  return (
    <div className="state-card loading-state" role="status">
      <span className="state-kicker">Working</span>
      <div>
        <h2>{responseType === 'answer' ? 'Retrieving evidence and generating an answer' : 'Retrieving evidence'}</h2>
        <p>
          {responseType === 'answer'
            ? 'The query is encoded locally, evidence is ranked, and the grounded answer is validated before display.'
            : 'The query is encoded locally and ranked against the selected corpus.'}
        </p>
      </div>
    </div>
  );
}

function ErrorState({ message, onRetry }) {
  return (
    <div className="state-card error-state" role="alert">
      <span className="state-kicker">Request failed</span>
      <div>
        <h2>The request could not be completed</h2>
        <p>{message}</p>
        <button type="button" className="secondary-button" onClick={onRetry}>
          Retry
        </button>
      </div>
    </div>
  );
}
