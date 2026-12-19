import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { STEPS } from '../content';
import Reveal from '../components/ui/Reveal';
import { Book, Camera, UploadIcon } from '../components/ui/Icons';
import Arrow from '../components/ui/Arrow';
import '../components/HowItWorks.css';

const ICONS = { camera: Camera, upload: UploadIcon, book: Book };

export default function HowItWorksPage() {
  const [status, setStatus] = useState(null);

  useEffect(() => {
    api.getSystemStatus().then(setStatus).catch(() => {});
  }, []);

  return (
    <>
      <section className="how section" style={{ paddingTop: 'calc(var(--nav-h) + clamp(3.5rem, 8vw, 6rem))' }}>
        <div className="container">
          <Reveal as="p" className="label">How It Works</Reveal>
          <Reveal as="h1" className="h2 how__title" delay={0.1}>
            From her kitchen to your family’s <em>keeping.</em>
          </Reveal>

          <ol className="how__steps">
            {STEPS.map((step, index) => {
              const Icon = ICONS[step.icon];
              return (
                <Reveal as="li" className="how__step" key={step.title} delay={index * 0.14}>
                  <span className="how__number" aria-hidden="true">0{index + 1}</span>
                  <Icon className="how__icon" />
                  <h2 className="how__step-title">{step.title}</h2>
                  <p>{step.text}</p>
                </Reveal>
              );
            })}
          </ol>

          <div className="ed-actions" style={{ marginTop: '3.5rem' }}>
            <Link className="btn btn--primary" to="/create">
              Start a Recipe <Arrow />
            </Link>
            <Link className="btn btn--ghost" to="/upload">
              Upload a Recording
            </Link>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="ed-page-header">
            <p className="label">Three Ways to Preserve</p>
            <h2 className="h2">
              Choose what fits the <em>moment.</em>
            </h2>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
              gap: '2rem',
            }}
          >
            <article className="ed-panel">
              <p className="label">01 · Live Dictation</p>
              <h3 className="h3">Speak directly into Create Recipe</h3>
              <p className="ed-help">
                Click any text field in Create Recipe and speak using Wispr Flow on Windows in
                Punjabi, Hindi, or English. Your spoken words flow directly onto the page.
              </p>
              <Link className="btn btn--outline" to="/create" style={{ justifySelf: 'start' }}>
                Open Create Recipe
              </Link>
            </article>

            <article className="ed-panel">
              <p className="label">02 · Video or Audio Upload</p>
              <h3 className="h3">Bring an existing recording</h3>
              <p className="ed-help">
                Upload a video from the kitchen or an audio note saved on your phone. Recordings are
                stored securely so you can generate numbered recipe steps right away.
              </p>
              <Link className="btn btn--outline" to="/upload" style={{ justifySelf: 'start' }}>
                Upload Recording
              </Link>
            </article>

            <article className="ed-panel">
              <p className="label">03 · Ingredient Check</p>
              <h3 className="h3">Confirm spices and produce first</h3>
              <p className="ed-help">
                Snap a kitchen tray or adjust ingredient names, regional Punjabi/Hindi terms, and
                confirmed amounts before building the recipe.
              </p>
              <Link className="btn btn--outline" to="/ingredients" style={{ justifySelf: 'start' }}>
                Identify Ingredients
              </Link>
            </article>
          </div>

          {status && (
            <div className="ed-panel" style={{ marginTop: '3rem' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '1rem', alignItems: 'center' }}>
                <div>
                  <p className="label" style={{ marginBottom: '0.4rem' }}>Environment Readiness</p>
                  <p className="ed-help">
                    Live service status for this Andaaz Se workspace.
                  </p>
                </div>
                <div className="ed-actions">
                  <span className="ed-tag">{status.s3_enabled ? 'S3 Media Active' : 'Local Media Storage'}</span>
                  <span className="ed-tag">{status.wispr_enabled ? 'Wispr Audio Adapter Ready' : 'Wispr Live Dictation'}</span>
                  <span className="ed-tag">{status.bedrock_enabled ? 'Bedrock Active' : 'Local Recipe Processing'}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
