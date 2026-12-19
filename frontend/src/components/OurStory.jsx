import { Link } from 'react-router-dom';
import Reveal from './ui/Reveal';
import Photo from './ui/Photo';
import Arrow from './ui/Arrow';
import './OurStory.css';

export default function OurStory() {
  return (
    <section id="our-story" className="story section">
      <div className="container story__grid">
        <div className="story__media">
          <Photo
            className="story__main"
            src="/media/images/story-main.jpg"
            alt="A grandmother cooking in a traditional Indian kitchen"
            tone="terracotta"
            parallax={36}
          />
          <Photo
            className="story__detail"
            src="/media/images/story-detail.jpg"
            alt="Whole spices in a steel bowl"
            tone="forest"
            parallax={64}
          />
        </div>

        <div className="story__text">
          <Reveal as="p" className="label">Our Story</Reveal>
          <Reveal as="h2" className="h2 story__title" delay={0.1}>
            Some memories are measured in <em>a pinch of spice.</em>
          </Reveal>
          <Reveal className="story__body" delay={0.2}>
            <p>
              In so many kitchens, recipes were never written down. They live in a grandmother’s
              hands: the handful of flour, the pinch of ajwain, the moment she just knows the
              tadka is ready. Ask her for measurements and she’ll smile and say{' '}
              <em>andaaz se</em> — by intuition.
            </p>
            <p>
              Those estimates are the recipe, and they leave with the people who carry them.
              Andaaz Se turns her spoken instructions, uploaded recordings, and traditional wisdom
              into clear, numbered steps your family can keep.
            </p>
            <div className="story__actions">
              <Link className="btn btn--outline" to="/create">
                Create a Recipe <Arrow />
              </Link>
              <Link className="btn btn--outline" to="/story">
                Read Our Story
              </Link>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
