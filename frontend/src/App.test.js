import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';

afterEach(() => jest.restoreAllMocks());

const searchResponse = {
  query: 'Fictional query',
  processed_query: 'Fictional query',
  mode: 'hybrid',
  corpus: 'both',
  top_results: [{
    id: 'fixture-quran', corpus: 'quran', reference: 'Quran 2:43', score: 0.8123,
    arabic_text: 'Synthetic Arabic evidence', urdu_text: 'Synthetic Urdu evidence',
    english_text: 'Synthetic English evidence', surah_name_en: 'Synthetic surah',
  }],
  latency_ms: { embedding: 12.4, retrieval: 3.1, hydration: 4.2, total: 19.7 },
};

const answerResponse = {
  status: 'answered',
  reason: null,
  answer_language: 'ur',
  model: 'openai/gpt-oss-20b',
  claims: [{
    source_id: 'fixture-1', reference: 'Fictional note',
    text: 'Synthetic response in Urdu', quote: 'Synthetic quote from evidence',
  }],
  retrieval: {
    query: 'Fictional query', processed_query: 'Fictional query', mode: 'lexical', corpus: 'hadith',
    top_results: [{
      id: 'fixture-1', corpus: 'hadith', reference: 'Fictional note', score: 0.5,
      arabic_text: 'Synthetic Arabic field', urdu_text: 'Synthetic Urdu field',
      english_text: 'Synthetic English field', source_reference: 'Synthetic source 1', chapter_id: 9,
    }],
    latency_ms: { embedding: 8, retrieval: 2, hydration: 3, total: 13 },
  },
  latency_ms: { embedding: 8, retrieval: 2, hydration: 3, generation: 23, total: 38 },
  usage: { prompt_tokens: 40, completion_tokens: 20, total_tokens: 60 },
};

const datasetResponse = {
  collection: 'islamic_passages_v1',
  indexed_passages: 13199,
  counts: { quran: 6236, hadith: 6963 },
  consistent: true,
  authorized_corpora: [],
  provider_configured: false,
};

function ok(body) {
  return Promise.resolve({ ok: true, json: async () => body });
}

function failed(status, detail) {
  return Promise.resolve({ ok: false, status, json: async () => ({ detail }) });
}

function mockApi(handlers = {}) {
  return jest.fn(url => {
    const path = new URL(url).pathname;
    if (path === '/dataset' && !handlers['/dataset']) return ok(datasetResponse);
    const handler = handlers[path];
    if (!handler) return Promise.reject(new Error(`Unexpected request: ${url}`));
    return handler();
  });
}

test('reports the active local dataset and exposes multilingual example queries', async () => {
  global.fetch = mockApi();
  render(<App />);
  await waitFor(() => {
    expect(screen.getByRole('note')).toHaveTextContent('13,199 indexed passages');
  });
  const banner = screen.getByRole('note');
  expect(banner).toHaveTextContent('6,236 Quran verses');
  expect(banner).toHaveTextContent('6,963 Sahih al-Bukhari narrations');
  expect(banner).toHaveTextContent('Hosted generation is off');
  expect(banner).not.toHaveTextContent('Synthetic demo data');
  expect(screen.getByRole('button', { name: 'الصبر عند الشدة' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'مشکل وقت میں صبر' })).toBeInTheDocument();
  expect(screen.getByRole('searchbox', { name: 'Search' })).toHaveAttribute('dir', 'auto');
  fireEvent.click(screen.getByRole('button', { name: 'الصبر عند الشدة' }));
  expect(screen.getByRole('searchbox', { name: 'Search' })).toHaveValue('الصبر عند الشدة');
});

test('marks the active dataset unavailable when its status cannot be loaded', async () => {
  global.fetch = mockApi({ '/dataset': () => failed(503, 'Dataset status unavailable') });
  render(<App />);
  await waitFor(() => {
    expect(screen.getByRole('note')).toHaveTextContent('Active dataset status unavailable');
  });
});

test('loads Quran sections through the library API', async () => {
  global.fetch = mockApi({
    '/library/quran': () => ok([{ id: 9, name_en: 'Synthetic section', name_ar: 'قسم تجريبي' }]),
  });
  render(<App />);
  fireEvent.click(screen.getByRole('button', { name: 'Quran' }));
  expect(await screen.findByText('Synthetic section')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    'http://127.0.0.1:8000/library/quran', expect.objectContaining({ signal: expect.anything() }),
  );
});

test('opens a surah, renders RTL passages and paginates the library', async () => {
  let page = 0;
  global.fetch = mockApi({
    '/library/quran': () => ok([{ id: 9, name_en: 'Synthetic section', name_ar: 'قسم تجريبي' }]),
    '/library/quran/9': () => {
      page += 1;
      if (page === 1) {
        return ok({
          items: [{
            id: 1, number: 6, reference: 'Quran 94:6', arabic_text: 'نص عربي تجريبي',
            urdu_text: 'مصنوعی اردو متن', english_text: 'Synthetic English passage',
          }],
          next_offset: 50,
        });
      }
      return ok({
        items: [{
          id: 2, number: 7, reference: 'Quran 94:7', arabic_text: 'نص ثانٍ',
          urdu_text: 'دوسرا متن', english_text: 'Second synthetic passage',
        }],
        next_offset: null,
      });
    },
  });
  render(<App />);
  fireEvent.click(screen.getByRole('button', { name: 'Quran' }));
  fireEvent.click(await screen.findByRole('button', { name: /Synthetic section/ }));
  expect(await screen.findByText('Quran 94:6')).toBeInTheDocument();
  expect(screen.getByText('نص عربي تجريبي')).toHaveAttribute('dir', 'rtl');
  fireEvent.click(screen.getByRole('button', { name: 'Next' }));
  expect(await screen.findByText('Quran 94:7')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenLastCalledWith(
    'http://127.0.0.1:8000/library/quran/9?limit=50&offset=50',
    expect.objectContaining({ signal: expect.anything() }),
  );
});

test('displays a missing-data response for the hadith library', async () => {
  global.fetch = mockApi({
    '/library/hadith': () => failed(503, 'No authorized corpus records have been loaded.'),
  });
  render(<App />);
  fireEvent.click(screen.getByRole('button', { name: 'Sahih al-Bukhari' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No authorized corpus records');
});

test('requests a grounded answer, renders RTL citations and exposes technical details', async () => {
  global.fetch = mockApi({ '/answer': () => ok(answerResponse) });
  render(<App />);
  fireEvent.click(screen.getByRole('radio', { name: 'Grounded answer' }));
  fireEvent.click(screen.getByRole('radio', { name: 'Sahih al-Bukhari' }));
  fireEvent.click(screen.getByRole('radio', { name: 'Learned sparse' }));
  fireEvent.change(screen.getByLabelText('Answer language'), { target: { value: 'ur' } });
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate answer' }));

  const citation = await screen.findByRole('link', { name: /Fictional note/ });
  expect(citation.closest('[dir="rtl"]')).toHaveAttribute('lang', 'ur');
  const answerCall = global.fetch.mock.calls.find(([url]) => url.endsWith('/answer'));
  expect(JSON.parse(answerCall[1].body)).toEqual({
    text: 'Fictional query', top_k: 5, corpus: 'hadith', mode: 'lexical', answer_language: 'ur',
  });
  expect(answerCall[0]).toMatch(/\/answer$/);

  fireEvent.click(citation);
  expect(document.getElementById('evidence-fixture-1')).toHaveAttribute('open');

  const technical = screen.getByText('Technical details').closest('details');
  fireEvent.click(technical.querySelector('summary'));
  expect(technical).toHaveAttribute('open');
  expect(screen.getByText('Answer generation')).toBeInTheDocument();
  expect(screen.getByText('End-to-end total')).toBeInTheDocument();
  expect(screen.getByText('Total tokens')).toBeInTheDocument();
  expect(screen.getByText('gpt-oss-20b')).toBeInTheDocument();
});

test('shows both sources and their exact excerpts for a synthesis claim', async () => {
  const primary = answerResponse.claims[0];
  const secondary = {
    source_id: 'fixture-2', reference: 'Second fictional note', quote: 'A second exact excerpt',
  };
  global.fetch = mockApi({ '/answer': () => ok({
    ...answerResponse, answer_language: 'en',
    claims: [{ ...primary, kind: 'synthesis', citations: [primary, secondary] }],
    retrieval: {
      ...answerResponse.retrieval, top_results: [
        ...answerResponse.retrieval.top_results,
        { ...answerResponse.retrieval.top_results[0], id: secondary.source_id, reference: secondary.reference },
      ],
    },
  }) });
  render(<App />);
  fireEvent.click(screen.getByRole('radio', { name: 'Grounded answer' }));
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate answer' }));

  expect(await screen.findByText('Interpretive synthesis')).toBeInTheDocument();
  const citation = screen.getByRole('link', { name: 'Open cited source: Second fictional note' });
  fireEvent.click(citation);
  expect(document.getElementById('evidence-fixture-2')).toHaveAttribute('open');
  expect(screen.getByText('A second exact excerpt')).toBeInTheDocument();
});

test.each([
  ['ar', '\u0645\u0627 \u064a\u0630\u0643\u0631\u0647 \u0627\u0644\u0645\u0635\u062f\u0631', '\u062e\u0644\u0627\u0635\u0629 \u062a\u0641\u0633\u064a\u0631\u064a\u0629'],
  ['ur', '\u0645\u0627\u062e\u0630 \u06a9\u0627 \u0628\u06cc\u0627\u0646', '\u062a\u0641\u0633\u06cc\u0631\u06cc \u062e\u0644\u0627\u0635\u06c1'],
])('renders both %s claim labels in RTL', async (language, sourceLabel, synthesisLabel) => {
  const claim = answerResponse.claims[0];
  global.fetch = mockApi({ '/answer': () => ok({
    ...answerResponse, answer_language: language,
    claims: [{ ...claim, kind: 'source_statement' }, { ...claim, kind: 'synthesis' }],
  }) });
  render(<App />);
  fireEvent.click(screen.getByRole('radio', { name: 'Grounded answer' }));
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate answer' }));
  expect((await screen.findByText(sourceLabel)).closest('[dir="rtl"]')).toHaveAttribute('lang', language);
  expect(screen.getByText(synthesisLabel).closest('[dir="rtl"]')).toHaveAttribute('lang', language);
});

test('preserves evidence when the local generation budget is exhausted', async () => {
  global.fetch = mockApi({ '/answer': () => ok({
    status: 'retrieval_only', reason: 'provider_budget_exhausted', answer_language: 'en',
    claims: [], model: null, usage: null,
    retrieval: { ...searchResponse, corpus: 'quran', mode: 'hybrid' },
    latency_ms: { ...searchResponse.latency_ms, generation: 0, total: 20 },
  }) });
  render(<App />);
  fireEvent.click(screen.getByRole('radio', { name: 'Grounded answer' }));
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate answer' }));
  expect(await screen.findByText(/local generation budget is exhausted/i)).toBeInTheDocument();
  expect(screen.getByText('Quran 2:43')).toBeInTheDocument();
});

test('renders an abstention state without inventing an answer', async () => {
  global.fetch = mockApi({ '/answer': () => ok({
    status: 'abstained', reason: 'insufficient_evidence', answer_language: 'ar',
    claims: [], model: 'openai/gpt-oss-20b', usage: null,
    retrieval: { ...searchResponse, corpus: 'hadith', mode: 'semantic' },
    latency_ms: { ...searchResponse.latency_ms, generation: 5, total: 25 },
  }) });
  render(<App />);
  fireEvent.click(screen.getByRole('radio', { name: 'Grounded answer' }));
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Generate answer' }));
  expect(await screen.findByText(/evidence was insufficient for an answer/i)).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Grounded answer' })).toBeNull();
  expect(screen.getByText('Quran 2:43')).toBeInTheDocument();
});

test('uses the retrieval-only endpoint by default and reports stage latency', async () => {
  global.fetch = mockApi({ '/search': () => ok(searchResponse) });
  render(<App />);
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
  expect(await screen.findByText('Quran 2:43')).toBeInTheDocument();
  const searchCall = global.fetch.mock.calls.find(([url]) => url.endsWith('/search'));
  expect(JSON.parse(searchCall[1].body)).toEqual({
    text: 'Fictional query', top_k: 5, corpus: 'both', mode: 'hybrid',
  });
  fireEvent.click(screen.getByText('Technical details').closest('details').querySelector('summary'));
  expect(screen.getByText('Query embedding')).toBeInTheDocument();
  expect(screen.getByText('Retrieval total')).toBeInTheDocument();
  expect(screen.getByText('RRF rank-fusion score')).toBeInTheDocument();
  expect(screen.getByText('Retrieved only')).toBeInTheDocument();
});

test('labels hybrid RRF scores as ranking values, not probabilities', async () => {
  global.fetch = mockApi({ '/search': () => ok(searchResponse) });
  render(<App />);
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
  expect(await screen.findByText(/RRF scores order passages/i)).toBeInTheDocument();
  const score = document.querySelector('#evidence-fixture-quran .evidence-score');
  expect(score).toHaveTextContent('RRF');
  expect(score).toHaveTextContent('0.8123');
  expect(score).toHaveAttribute('title', expect.stringMatching(/not a probability/i));
  expect(document.body).not.toHaveTextContent('81.23%');
});

test('shows a loading state while the request is pending', async () => {
  global.fetch = mockApi({ '/search': () => new Promise(() => {}) });
  render(<App />);
  await waitFor(() => {
    expect(screen.getByRole('note')).toHaveTextContent('13,199 indexed passages');
  });
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
  expect(screen.getByRole('status')).toHaveTextContent('Retrieving evidence');
});

test('shows a friendly error state when the API cannot be reached', async () => {
  global.fetch = mockApi({ '/search': () => Promise.reject(new TypeError('Failed to fetch')) });
  render(<App />);
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Fictional query' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to reach the retrieval API');
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
});

test('labels fictional evidence and never shows scripture browsing for a fictional dataset', async () => {
  const body = { ...answerResponse.retrieval, dataset_kind: 'fictional_demo' };
  global.fetch = mockApi({
    '/dataset': () => ok({ ...datasetResponse, kind: 'fictional_demo', indexed_passages: 3,
      counts: { quran: 0, hadith: 3 } }),
    '/search': () => ok(body),
  });
  render(<App />);
  expect(await screen.findByText('Fictional demo. Non-scriptural transit notes.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Sahih al-Bukhari' })).not.toBeInTheDocument();
  expect(screen.queryByRole('radio', { name: 'Quran' })).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Blue shuttle' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
  expect(await screen.findByText('Fictional sources')).toBeInTheDocument();
  expect(screen.getByText('Fictional')).toBeInTheDocument();
  expect(screen.queryByText('Hadith', { exact: true })).not.toBeInTheDocument();
  expect(screen.queryByText('Chapter 9')).not.toBeInTheDocument();
});


test('public build hides generation and sends only fictional retrieval', async () => {
  const previous = process.env.REACT_APP_RETRIEVAL_ONLY;
  process.env.REACT_APP_RETRIEVAL_ONLY = '1';
  try {
    global.fetch = mockApi({
      '/dataset': () => ok({ ...datasetResponse, kind: 'fictional_demo' }),
      '/search': () => ok(searchResponse),
    });
    render(<App />);
    await screen.findByRole('heading', { name: /Search fictional transit notes/ });
    expect(screen.queryByRole('radio', { name: 'Grounded answer' })).toBeNull();
    expect(screen.queryByLabelText('Answer language')).toBeNull();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search' }), { target: { value: 'Blue shuttle' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search evidence' }));
    await waitFor(() => expect(global.fetch.mock.calls.some(([url]) => url.endsWith('/search'))).toBe(true));
    const [, searchRequest] = global.fetch.mock.calls.find(([url]) => url.endsWith('/search'));
    expect(JSON.parse(searchRequest.body).corpus).toBe('hadith');
    expect(global.fetch.mock.calls.some(([url]) => url.endsWith('/answer'))).toBe(false);
  } finally {
    if (previous === undefined) delete process.env.REACT_APP_RETRIEVAL_ONLY;
    else process.env.REACT_APP_RETRIEVAL_ONLY = previous;
  }
});

test('public scripture mode identifies the selected Hadith edition and shows publisher notices', async () => {
  global.fetch = mockApi({
    '/dataset': () => ok({ ...datasetResponse, kind: 'public_corpus', indexed_passages: 6238,
      counts: { quran: 6236, hadith: 2 }, sources: [{ corpus: 'hadith', language: 'en',
        label: 'HadeethEnc', version: 'test edition', url: 'https://hadeethenc.com/', notice: 'Test notice' }] }),
    '/library/hadith': () => ok([{ id: 4, name_en: 'Example topic' }]),
    '/library/hadith/4': () => ok({ items: [{
      id: 1, reference: 'HadeethEnc 1', arabic_text: 'Test Arabic', urdu_text: 'Test Urdu',
      english_text: 'Test English', source_notes: { ur: 'Publisher footnote' },
    }], next_offset: null }),
  });
  render(<App />);
  expect(await screen.findByText(/2 HadeethEnc narrations/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'HadeethEnc' })).toHaveAttribute('href', 'https://hadeethenc.com/');
  fireEvent.click(screen.getByRole('button', { name: 'Hadith', exact: true }));
  expect(await screen.findByRole('heading', { name: 'Selected HadeethEnc narrations' })).toBeInTheDocument();
  fireEvent.click(await screen.findByRole('button', { name: /Example topic/ }));
  const note = await screen.findByText('Publisher footnote');
  expect(note).toHaveAttribute('lang', 'ur');
  expect(note).toHaveAttribute('dir', 'rtl');
});
