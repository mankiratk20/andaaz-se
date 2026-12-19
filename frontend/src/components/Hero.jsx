import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { HERO_POSTER } from '../content';
import useReducedMotion from '../hooks/useReducedMotion';
import HeroVideo from './HeroVideo';
import Arrow from './ui/Arrow';
import './Hero.css';

export default function Hero() {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const [scrollState, setScrollState] = useState({ y: 0, opacity: 1 });

  useEffect(() => {
    if (reduced) {
      setScrollState({ y: 0, opacity: 1 });
      return undefined;
    }

    let raf = 0;
    const update = () => {
      raf = 0;
      const el = ref.current;
      if (!el) return;
      const height = el.offsetHeight || window.innerHeight || 1;
      const progress = Math.max(0, Math.min(1, window.scrollY / height));
      const y = Math.round(progress * 90);
      const opacity = Math.max(0, 1 - progress / 0.75);
      setScrollState({ y, opacity });
    };

    const onScroll = () => {
      if (!raf) raf = window.requestAnimationFrame(update);
    };

    update();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.removeEventListener('scroll', onScroll);
      if (raf) window.cancelAnimationFrame(raf);
    };
  }, [reduced]);

  return (
    <section id="home" ref={ref} className="hero" aria-label="Welcome">
      <div className="hero__media" aria-hidden="true">
        <img className="hero__poster" src={HERO_POSTER} alt="" fetchPriority="high" />
        <HeroVideo containerRef={ref} />
        <div className="hero__overlay" />
      </div>

      <div
        className="hero__content container"
        style={
          reduced
            ? undefined
            : { transform: `translate3d(0, ${scrollState.y}px, 0)`, opacity: scrollState.opacity }
        }
      >
        <p className="label rise" style={{ '--i': 0 }}>
          Traditional Recipe Preservation
        </p>
        <h1 className="display hero__title rise" style={{ '--i': 1 }}>
          Every recipe has a story.
        </h1>
        <p className="lead hero__text rise" style={{ '--i': 2 }}>
          Some flavours are remembered. Turn your grandmother’s voice, gestures, and kitchens into clear, beginner-friendly family recipes.
        </p>
        <div className="hero__actions rise" style={{ '--i': 3 }}>
          <Link className="btn btn--primary btn--nudge" to="/create">
            Get Started <Arrow />
          </Link>
          <Link className="btn btn--ghost" to="/library">
            Explore Recipes
          </Link>
        </div>
      </div>

      <div className="hero__scroll rise" style={{ '--i': 5 }} aria-hidden="true">
        <span>Scroll</span>
        <i />
      </div>
    </section>
  );
}
