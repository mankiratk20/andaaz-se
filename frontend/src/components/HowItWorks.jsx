import { STEPS } from '../content';
import Reveal from './ui/Reveal';
import { Book, Camera, UploadIcon } from './ui/Icons';
import './HowItWorks.css';

const ICONS = { camera: Camera, upload: UploadIcon, book: Book };

export default function HowItWorks() {
  return (
    <section id="how-it-works" className="how section">
      <div className="container">
        <Reveal as="p" className="label">How It Works</Reveal>
        <Reveal as="h2" className="h2 how__title" delay={0.1}>
          From her kitchen to your family’s <em>keeping.</em>
        </Reveal>

        <ol className="how__steps">
          {STEPS.map((step, index) => {
            const Icon = ICONS[step.icon];
            return (
              <Reveal as="li" className="how__step" key={step.title} delay={index * 0.15}>
                <span className="how__number" aria-hidden="true">
                  0{index + 1}
                </span>
                <Icon className="how__icon" />
                <h3 className="how__step-title">{step.title}</h3>
                <p>{step.text}</p>
              </Reveal>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
