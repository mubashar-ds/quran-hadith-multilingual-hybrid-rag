import React from 'react';

export default function SearchBar({ value, onChange, busy, answerMode }) {
  return (
    <div className="query-row">
      <label className="sr-only" htmlFor="query-input">Search</label>
      <input
        id="query-input"
        className="query-input"
        type="search"
        dir="auto"
        autoComplete="off"
        maxLength={1024}
        placeholder="Ask in Arabic, Urdu or English…"
        value={value}
        onChange={event => onChange(event.target.value)}
      />
      <button
        type="submit"
        className="primary-button"
        disabled={busy || !value.trim()}
      >
        {busy ? 'Working…' : answerMode ? 'Generate answer' : 'Search evidence'}
      </button>
    </div>
  );
}
