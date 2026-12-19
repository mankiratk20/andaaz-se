import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import Hero from '../components/Hero';
import Marquee from '../components/Marquee';
import { FeaturedCollectionSection, MyRecipesSection } from '../components/RecipeStories';
import Reveal from '../components/ui/Reveal';
import Arrow from '../components/ui/Arrow';

export function isUserCreatedRecipe(recipe) {
  if (!recipe || recipe.is_demo || recipe.is_featured) return false;
  const name = (recipe.recipe_name || '').trim();
  return !/^(test|smoke)\b/i.test(name);
}

export default function HomePage() {
  const [recipes, setRecipes] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    api
      .listRecipes()
      .then((res) => {
        if (!active) return;
        const list = Array.isArray(res) ? res : res?.recipes || [];
        setRecipes(list.filter(isUserCreatedRecipe));
      })
      .catch(() => {
        if (active) setRecipes([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <>
      {/* 1. Welcome / Introductory Hero */}
      <Hero />
      <Marquee />

      {/* 2. Recipes Worth Remembering — 4 Featured Traditional Recipes */}
      <FeaturedCollectionSection />

      {/* 3. My Recipes — Actual user-created/saved recipes */}
      <MyRecipesSection recipes={recipes} loading={loading} />

      {/* 4. Preserve a Family Recipe — Prominent Create Recipe Call to Action */}
      <section className="section section--forest">
        <div className="container" style={{ display: 'grid', gap: '2rem', justifyItems: 'start' }}>
          <Reveal as="p" className="label">Preserve a Family Recipe</Reveal>
          <Reveal as="h2" className="h2" delay={0.08} style={{ maxWidth: '18ch' }}>
            Keep a dish before it’s only <em>a memory.</em>
          </Reveal>
          <Reveal as="p" className="lead" delay={0.14} style={{ maxWidth: '40rem', color: 'rgba(244, 235, 221, 0.84)' }}>
            Speak steps in Punjabi, Hindi, or English with Wispr Flow, upload a recording or cooking
            video, or confirm kitchen ingredients into a printable family recipe.
          </Reveal>
          <div className="ed-actions">
            <Link className="btn btn--primary" to="/create">
              Create Family Recipe <Arrow />
            </Link>
            <Link className="btn btn--ghost" to="/upload">
              Upload Recording
            </Link>
            <Link className="btn btn--ghost" to="/ingredients">
              Identify Ingredients
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
