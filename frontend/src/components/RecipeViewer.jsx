import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Download } from 'lucide-react';
import { resolveRecipeCover } from '../content';
import { downloadRecipeAsPdf } from '../utils/pdfExport';
import {
  formatIngredientDisplay,
  getRealStepImage,
  getRecipeIntro,
  getStepIngredients,
  getStepTitle,
  getUsefulTip,
  hasPendingQuantities,
} from '../utils/recipeFormat';
import './RecipeViewer.css';

export default function RecipeViewer({ recipe, backTo = '/library', backLabel = 'Back to Recipes' }) {
  const [beginnerMode, setBeginnerMode] = useState(true);
  const [checkedIds, setCheckedIds] = useState({});

  if (!recipe) return null;

  const coverImage = resolveRecipeCover(recipe);
  const intro = getRecipeIntro(recipe);
  const ingredients = recipe.ingredients || [];
  const steps = recipe.steps || [];
  const showQtyNotice = hasPendingQuantities(ingredients);

  const toggleIngredient = (key) => {
    setCheckedIds((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <article className="rv-article">
      <header className="rv-hero">
        <div className="rv-hero__media">
          <img src={coverImage} alt={recipe.recipe_name} />
        </div>

        <div className="rv-hero__body">
          <div>
            <div className="rv-hero__meta">
              <span className={`rv-hero__badge${recipe.is_featured ? ' rv-hero__badge--curated' : ''}`}>
                {recipe.is_featured ? 'Featured Traditional Recipe' : 'My Saved Recipe'}
              </span>
              <span className="rv-hero__eyebrow">
                {[recipe.cuisine, recipe.category].filter(Boolean).join(' · ')}
              </span>
            </div>

            <h1 className="rv-hero__title">{recipe.recipe_name}</h1>
            <p className="rv-hero__intro">{intro}</p>
          </div>

          <div className="rv-controls">
            <button
              type="button"
              className={`rv-toggle${beginnerMode ? ' is-on' : ''}`}
              onClick={() => setBeginnerMode((v) => !v)}
              aria-pressed={beginnerMode}
            >
              {beginnerMode ? 'Cooking Tips: Shown' : 'Cooking Tips: Hidden'}
            </button>

            <button
              type="button"
              className="btn btn--primary"
              onClick={() => downloadRecipeAsPdf(recipe)}
            >
              <Download size={16} /> Download PDF
            </button>

            {backTo && (
              <Link to={backTo} className="btn btn--outline">
                <ArrowLeft size={16} /> {backLabel}
              </Link>
            )}
          </div>
        </div>
      </header>

      <div className="rv-body">
        <aside className="rv-ingredients" aria-label="Ingredients checklist">
          <div>
            <h2 className="rv-section-title">Ingredients</h2>
            <p className="rv-section-sub" style={{ marginBottom: 0 }}>
              Check off each ingredient as you gather it.
            </p>
          </div>

          {ingredients.length === 0 ? (
            <p className="ed-help">No ingredients listed yet.</p>
          ) : (
            <ul className="rv-ing-list">
              {ingredients.map((ing, idx) => {
                const key = ing.id || `${ing.name}-${idx}`;
                const info = formatIngredientDisplay(ing);
                const checked = Boolean(checkedIds[key]);
                return (
                  <li key={key}>
                    <label className={`rv-ing-item${checked ? ' is-checked' : ''}`}>
                      <input
                        type="checkbox"
                        className="rv-ing-check"
                        checked={checked}
                        onChange={() => toggleIngredient(key)}
                      />
                      <span>
                        <span className="rv-ing-name">{info.label}</span>
                        {info.quantityText && (
                          <span className="rv-ing-qty">{info.quantityText}</span>
                        )}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          )}

          {showQtyNotice && (
            <p className="rv-qty-note">
              Note: Where exact quantities are omitted, adjust gently to taste and pan size—or confirm preferred measurements with the cook.
            </p>
          )}
        </aside>

        <section aria-label="Preparation steps">
          <h2 className="rv-section-title">Preparation Steps</h2>
          <p className="rv-section-sub">
            Follow each numbered stage in order.
          </p>

          {steps.length === 0 ? (
            <p className="ed-help">No preparation steps are listed for this recipe yet.</p>
          ) : (
            <ol className="rv-steps-list">
              {steps.map((step, index) => {
                const stepNum = step.step_number || index + 1;
                const title = getStepTitle(step);
                const stepIngs = getStepIngredients(step);
                const tip = beginnerMode ? getUsefulTip(step, step.instruction) : '';
                const stepImg = getRealStepImage(step);

                return (
                  <li className="rv-step" key={`${stepNum}-${index}`}>
                    <div className="rv-step__head">
                      <span className="rv-step__num">Step {stepNum}</span>
                      <h3 className="rv-step__title">— {title}</h3>
                    </div>

                    {stepIngs.length > 0 && (
                      <div className="rv-step__ings" aria-label="Step ingredients">
                        {stepIngs.map((item) => (
                          <span className="rv-step__ing-pill" key={item}>
                            {item}
                          </span>
                        )).reduce((acc, el, i) => (i === 0 ? [el] : [...acc, ' ', el]), [])}
                      </div>
                    )}

                    <p className="rv-step__instruction">{step.instruction}</p>

                    {tip && (
                      <p className="rv-step__tip">
                        <strong>Tip:</strong> {tip}
                      </p>
                    )}

                    {stepImg && (
                      <figure className="rv-step__photo">
                        <img src={stepImg} alt={`Step ${stepNum}: ${title}`} />
                      </figure>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </section>
      </div>
    </article>
  );
}
