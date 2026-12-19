import { Link } from 'react-router-dom';
import { FEATURED_RECIPES } from '../data/featuredRecipes';
import { resolveRecipeCover, resolveRecipeTone } from '../content';
import Reveal from './ui/Reveal';
import Photo from './ui/Photo';
import Arrow from './ui/Arrow';
import './RecipeStories.css';

export function FeaturedCollectionSection() {
  return (
    <section id="recipes" className="recipes section">
      <div className="container">
        <header className="recipes__header">
          <div>
            <Reveal as="p" className="label">Featured Traditional Recipes · Built-In Collection</Reveal>
            <Reveal as="h2" className="h2 recipes__title" delay={0.08}>
              Recipes Worth <em>Remembering</em>
            </Reveal>
          </div>
          <Reveal as="p" className="recipes__note" delay={0.14}>
            Traditional flavours, timeless recipes, and stories passed down through generations.
          </Reveal>
        </header>

        <ul className="recipes__grid">
          {FEATURED_RECIPES.map((dish, index) => (
            <Reveal as="li" className="recipe" key={dish.recipe_id} delay={index * 0.08} y={40}>
              <article className="recipe__card">
                <Link className="recipe__card-link" to={`/recipes/featured/${dish.slug}`}>
                  <Photo
                    src={dish.thumbnail_url}
                    alt={`${dish.recipe_name} — ${dish.category}`}
                    tone={dish.tone}
                  />
                  <div className="recipe__meta-row">
                    <span className="recipe__badge">Featured Recipe</span>
                    <span className="recipe__region">{dish.category}</span>
                  </div>
                  <h3 className="recipe__name">{dish.recipe_name}</h3>
                  <p className="recipe__line">{dish.description}</p>
                </Link>
                <Link className="recipe__view-link" to={`/recipes/featured/${dish.slug}`}>
                  View Recipe <Arrow />
                </Link>
              </article>
            </Reveal>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function MyRecipesSection({ recipes = [], loading = false }) {
  const recent = recipes.slice(0, 4);

  return (
    <section id="my-recipes" className="recipes recipes--cream section">
      <div className="container">
        <header className="recipes__header">
          <div>
            <Reveal as="p" className="label">My Recipes · Saved From Your Kitchen</Reveal>
            <Reveal as="h2" className="h2 recipes__title" delay={0.08}>
              Your family <em>keepsakes.</em>
            </Reveal>
          </div>
          <Reveal as="div" className="recipes__note" delay={0.14}>
            <p>
              Recipes genuinely generated or saved by you through voice dictation, recordings, or kitchen notes.
            </p>
            <Link className="btn btn--outline" to="/library" style={{ justifySelf: 'start' }}>
              Open Full Library <Arrow />
            </Link>
          </Reveal>
        </header>

        {loading ? (
          <div className="ed-panel">Loading your saved recipes…</div>
        ) : recent.length === 0 ? (
          <div className="ed-panel" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '1.5rem' }}>
            <div>
              <h3 className="h3" style={{ marginBottom: '0.35rem' }}>No saved user recipes yet</h3>
              <p className="ed-help">
                Create or upload your first family recipe to see it preserved here separately from our featured collection.
              </p>
            </div>
            <Link className="btn btn--primary" to="/create">
              Create Your First Recipe <Arrow />
            </Link>
          </div>
        ) : (
          <ul className="recipes__grid recipes__grid--my">
            {recent.map((recipe, index) => (
              <Reveal as="li" className="recipe" key={recipe.recipe_id} delay={index * 0.08} y={36}>
                <article className="recipe__card">
                  <Link className="recipe__card-link" to={`/recipes/${recipe.recipe_id}`}>
                    <Photo
                      src={resolveRecipeCover(recipe, index)}
                      alt={recipe.recipe_name}
                      tone={resolveRecipeTone(recipe, index)}
                    />
                    <div className="recipe__meta-row">
                      <span className="recipe__badge recipe__badge--user">My Recipe</span>
                      <span className="recipe__region">
                        {[recipe.language, recipe.cuisine].filter(Boolean).join(' · ')}
                      </span>
                    </div>
                    <h3 className="recipe__name">{recipe.recipe_name}</h3>
                    <p className="recipe__line">
                      {recipe.description || `${recipe.steps?.length || 0} preparation steps`}
                    </p>
                  </Link>
                  <Link className="recipe__view-link" to={`/recipes/${recipe.recipe_id}`}>
                    View Recipe <Arrow />
                  </Link>
                </article>
              </Reveal>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
