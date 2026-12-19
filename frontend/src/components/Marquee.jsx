import { MARQUEE_ITEMS } from '../content';
import './Marquee.css';

const GROUPS = 4;

export default function Marquee() {
  return (
    <div className="marquee" aria-hidden="true">
      <div className="marquee__track">
        {Array.from({ length: GROUPS }, (_, group) => (
          <ul className="marquee__group" key={group}>
            {MARQUEE_ITEMS.map((item) => (
              <li className="marquee__item" key={item}>
                {item}
              </li>
            ))}
          </ul>
        ))}
      </div>
    </div>
  );
}
