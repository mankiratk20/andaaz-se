import { useEffect, useRef, useState } from 'react';
import useReducedMotion from '../../hooks/useReducedMotion';
import './Photo.css';

export default function Photo({ src, alt, tone = 'forest', parallax = 0, className = '' }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const [failed, setFailed] = useState(false);
  const [visible, setVisible] = useState(reduced);
  const [offsetY, setOffsetY] = useState(0);

  useEffect(() => {
    if (reduced) {
      setVisible(true);
      return undefined;
    }
    const el = ref.current;
    if (!el || !('IntersectionObserver' in window)) {
      setVisible(true);
      return undefined;
    }
    const obs = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.05 }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [reduced]);

  useEffect(() => {
    if (!parallax || reduced) return undefined;
    let raf = 0;
    const update = () => {
      raf = 0;
      const el = ref.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const vh = window.innerHeight || 800;
      const progress = Math.max(0, Math.min(1, (vh - rect.top) / (vh + rect.height)));
      setOffsetY((0.5 - progress) * parallax * 1.4);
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
  }, [parallax, reduced]);

  const moving = parallax > 0 && !reduced;

  return (
    <figure
      ref={ref}
      className={`photo photo--${tone} ${reduced ? '' : 'photo--wipe'} ${
        visible ? 'is-visible' : ''
      } ${className}`.trim()}
    >
      {!failed && (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setFailed(true)}
          style={
            moving
              ? { transform: `translateY(${offsetY.toFixed(1)}px) scale(1.16)` }
              : undefined
          }
        />
      )}
    </figure>
  );
}
