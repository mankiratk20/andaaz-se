import { Link } from 'react-router-dom';
import { NAV_LINKS } from '../content';
import Arrow from './ui/Arrow';
import './Footer.css';

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer__grid">
        <div className="footer__about">
          <Link to="/" className="footer__brand">
            Andaaz Se
          </Link>
          <p>
            Every recipe has a story. Preserve your family&apos;s spoken cooking wisdom,
            gestures, and heirloom dishes so future generations can cook them by heart.
          </p>
          <Link className="btn btn--primary btn--sm" to="/create">
            Create a Recipe <Arrow />
          </Link>
        </div>

        <nav aria-label="Footer">
          <p className="label">Explore</p>
          <ul>
            {NAV_LINKS.map((link) => (
              <li key={link.to}>
                <Link to={link.to}>{link.label}</Link>
              </li>
            ))}
            <li>
              <Link to="/create">Create Recipe</Link>
            </li>
          </ul>
        </nav>
      </div>

      <div className="container footer__legal">
        <p>© {new Date().getFullYear()} Andaaz Se. Every recipe has a story.</p>
        <p>Preserving what generations have taught us by hand.</p>
      </div>
    </footer>
  );
}
