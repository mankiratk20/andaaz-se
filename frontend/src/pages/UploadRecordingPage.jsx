import { Link } from 'react-router-dom';
import UploadSection from '../components/upload/UploadSection';
import Reveal from '../components/ui/Reveal';
import Arrow from '../components/ui/Arrow';

export default function UploadRecordingPage() {
  return (
    <>
      <div style={{ paddingTop: 'var(--nav-h)' }}>
        <UploadSection />
      </div>

      <section className="section">
        <div className="container" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '1.5rem' }}>
          <Reveal style={{ maxWidth: '38rem', display: 'grid', gap: '0.75rem' }}>
            <p className="label">Already Dictating Live?</p>
            <h2 className="h3">Prefer typing or speaking step by step with Wispr Flow?</h2>
            <p className="ed-help">
              Head to Create Recipe to enter or dictate ingredients, cooking notes, and your family
              instructions directly.
            </p>
          </Reveal>
          <div className="ed-actions">
            <Link className="btn btn--primary" to="/create">
              Go to Create Recipe <Arrow />
            </Link>
            <Link className="btn btn--outline" to="/library">
              Browse Recipe Collection
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
