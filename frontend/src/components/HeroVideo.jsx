import { useCallback, useEffect, useRef, useState } from 'react';
import { HERO_CLIPS } from '../content';
import useReducedMotion from '../hooks/useReducedMotion';

const FADE_MS = 1200;

function connectionAllowsVideo() {
  const connection = navigator.connection;
  if (connection?.saveData) return false;
  return !['slow-2g', '2g'].includes(connection?.effectiveType);
}

export default function HeroVideo({ containerRef }) {
  const reduced = useReducedMotion();
  const [allowed] = useState(connectionAllowsVideo);

  const elements = useRef([null, null]);
  const activeRef = useRef(0);
  const switching = useRef(false);
  const failedRef = useRef([false, false]);

  const [view, setView] = useState({ active: 0, previous: null });
  const [started, setStarted] = useState([false, false]);
  const [failed, setFailed] = useState([false, false]);

  const switchTo = useCallback((next) => {
    const nextEl = elements.current[next];
    if (switching.current || !nextEl || failedRef.current[next]) return;
    switching.current = true;

    const previous = activeRef.current;
    activeRef.current = next;
    nextEl.currentTime = 0;
    nextEl.play().catch(() => {});
    setView({ active: next, previous });

    setTimeout(() => {
      setView((current) => ({ ...current, previous: null }));
      const previousEl = elements.current[previous];
      if (previousEl) {
        previousEl.pause();
        previousEl.currentTime = 0;
      }
      switching.current = false;
    }, FADE_MS + 150);
  }, []);

  const markStarted = (index) =>
    setStarted((current) => current.map((value, i) => (i === index ? true : value)));

  const markFailed = (index) => {
    failedRef.current[index] = true;
    setFailed((current) => current.map((value, i) => (i === index ? true : value)));
    if (activeRef.current === index) switchTo(1 - index);
  };

  const onTimeUpdate = (index) => (event) => {
    if (index !== activeRef.current) return;
    const { duration, currentTime } = event.currentTarget;
    if (duration && duration - currentTime <= FADE_MS / 1000) switchTo(1 - index);
  };

  const onEnded = (index) => () => {
    if (index === activeRef.current) switchTo(1 - index);
  };

  useEffect(() => {
    if (!allowed || reduced) return undefined;
    const [first] = elements.current;
    elements.current.forEach((el) => el && (el.muted = true));
    first?.play().catch(() => {});

    const container = containerRef.current;
    if (!container || !('IntersectionObserver' in window)) return undefined;
    const observer = new IntersectionObserver(([entry]) => {
      const current = elements.current[activeRef.current];
      if (!current) return;
      if (entry.isIntersecting) current.play().catch(() => {});
      else current.pause();
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, [allowed, reduced, containerRef]);

  if (!allowed || reduced) return null;

  const classFor = (index) =>
    [
      'hero-video',
      view.active === index && started[index] ? 'is-visible' : '',
      view.previous === index ? 'is-previous' : '',
    ]
      .filter(Boolean)
      .join(' ');

  return HERO_CLIPS.map((src, index) => (
    <video
      key={src}
      ref={(el) => (elements.current[index] = el)}
      className={classFor(index)}
      src={src}
      muted
      playsInline
      preload="auto"
      autoPlay={index === 0}
      loop={failed[1 - index]}
      disablePictureInPicture
      disableRemotePlayback
      tabIndex={-1}
      aria-hidden="true"
      onPlaying={() => markStarted(index)}
      onTimeUpdate={onTimeUpdate(index)}
      onEnded={onEnded(index)}
      onError={() => markFailed(index)}
    />
  ));
}
