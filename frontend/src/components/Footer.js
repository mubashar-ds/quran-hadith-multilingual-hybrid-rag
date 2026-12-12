import React from 'react';

export default function Footer() {
  return (
    <footer className="site-footer">
      <div className="footer-inner">
        <p className="footer-stack">
          <strong>Local-first AI engineering.</strong> BGE-M3 dense + learned sparse · Qdrant · native RRF ·
          PostgreSQL evidence hydration · FastAPI · React
        </p>
        <p className="footer-note">
          Demonstration interface only. Generated explanations are not religious rulings and must be checked
          against their cited sources.
        </p>
      </div>
    </footer>
  );
}
