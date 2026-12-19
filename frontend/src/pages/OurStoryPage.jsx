import { Link } from 'react-router-dom';
import Reveal from '../components/ui/Reveal';
import Photo from '../components/ui/Photo';
import Arrow from '../components/ui/Arrow';

export default function OurStoryPage() {
  return (
    <>
      <section className="section">
        <div className="container">
          <div className="ed-page-header">
            <Reveal as="p" className="label">Our Story</Reveal>
            <Reveal as="h1" className="h2" delay={0.08}>
              Technology can preserve what generations taught us <em>by hand.</em>
            </Reveal>
            <Reveal as="p" className="lead" delay={0.14}>
              Grandmothers rarely measure in millilitres and grams. Andaaz Se listens closely,
              honours their intuition, and writes their dishes down gently so anyone in the family
              can cook them with confidence.
            </Reveal>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
              gap: 'clamp(2rem, 5vw, 4.5rem)',
              alignItems: 'center',
            }}
          >
            <div style={{ display: 'grid', gap: '1.5rem' }}>
              <Photo
                src="/media/images/story-main.jpg"
                alt="A grandmother preparing a traditional family meal"
                tone="terracotta"
              />
            </div>

            <div style={{ display: 'grid', gap: '1.5rem' }}>
              <Reveal as="h2" className="h3">
                Why <em>“Andaaz Se”</em>?
              </Reveal>
              <p>
                Ask an elder how much milk goes into winter gajar ka halwa or how long spices stay in
                warm ghee, and the answer is almost always <em>“thoda jeha”</em>, <em>“andaze naal”</em>,
                or <em>“jadon tak rang badal na jaave.”</em>
              </p>
              <p>
                Those expressions carry decades of sensory wisdom: sight, aroma, texture, and care.
                Converting them into invented numbers flattens a living tradition. Keeping them raw
                leaves beginners guessing.
              </p>
              <p>
                Andaaz Se bridges that distance by uniting spoken dictation in Punjabi, Hindi, and
                English with ingredient confirmation and clear numbered steps that preserve her own
                instructions alongside calm beginner guidance.
              </p>

              <div className="ed-actions" style={{ marginTop: '0.5rem' }}>
                <Link className="btn btn--primary" to="/create">
                  Create a Family Recipe <Arrow />
                </Link>
                <Link className="btn btn--outline" to="/library">
                  Explore Recipe Collection
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section section--forest">
        <div className="container">
          <div className="ed-page-header">
            <p className="label">What We Honour</p>
            <h2 className="h2">
              Honesty over <em>guesswork.</em>
            </h2>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
              gap: '2.5rem',
            }}
          >
            <div style={{ borderTop: '1px solid rgba(216, 183, 123, 0.45)', paddingTop: '1.25rem' }}>
              <h3 className="h3" style={{ color: 'var(--gold)', marginBottom: '0.6rem' }}>
                Her Own Words
              </h3>
              <p style={{ color: 'rgba(244, 235, 221, 0.82)' }}>
                Spoken Punjabi, Hindi, and English cues remain close to the recipe so the voice of the
                cook is never replaced.
              </p>
            </div>
            <div style={{ borderTop: '1px solid rgba(216, 183, 123, 0.45)', paddingTop: '1.25rem' }}>
              <h3 className="h3" style={{ color: 'var(--gold)', marginBottom: '0.6rem' }}>
                Honest Quantities
              </h3>
              <p style={{ color: 'rgba(244, 235, 221, 0.82)' }}>
                We never invent gram or millilitre measurements. When an amount comes from intuition,
                the recipe clearly invites family confirmation.
              </p>
            </div>
            <div style={{ borderTop: '1px solid rgba(216, 183, 123, 0.45)', paddingTop: '1.25rem' }}>
              <h3 className="h3" style={{ color: 'var(--gold)', marginBottom: '0.6rem' }}>
                Printable Keepsakes
              </h3>
              <p style={{ color: 'rgba(244, 235, 221, 0.82)' }}>
                Every saved recipe can be read step by step in Beginner Mode and downloaded as a clean,
                printable PDF for the family kitchen.
              </p>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
