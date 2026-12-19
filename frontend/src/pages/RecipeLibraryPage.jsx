import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, Search, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { FEATURED_RECIPES } from '../data/featuredRecipes';
import { resolveRecipeCover } from '../content';
import { downloadRecipeAsPdf } from '../utils/pdfExport';
import { isUserCreatedRecipe } from './HomePage';
import Reveal from '../components/ui/Reveal';
import Arrow from '../components/ui/Arrow';

export default function RecipeLibraryPage() {
  const [recipes, setRecipes] = useState([]);
  const [search, setSearch] = useState('');
  const [cuisine, setCuisine] = useState('all');
  const [category, setCategory] = useState('all');
  const [language, setLanguage] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchRecipes = async (overrides = {}) => {
    setLoading(true);
    setError('');
    try {
      const params = {
        search: overrides.search !== undefined ? overrides.search : search,
        cuisine: overrides.cuisine !== undefined ? overrides.cuisine : cuisine,
        category: overrides.category !== undefined ? overrides.category : category,
        language: overrides.language !== undefined ? overrides.language : language,
      };
      const list = await api.listRecipes(params);
      const raw = Array.isArray(list) ? list : list?.recipes || [];
      setRecipes(raw.filter(isUserCreatedRecipe));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecipes();
  }, [cuisine, category, language]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    fetchRecipes({ search });
  };

  const handleDelete = async (recipeId, name) => {
    if (!window.confirm(`Delete "${name}" from My Recipes?`)) return;
    try {
      await api.deleteRecipe(recipeId);
      setRecipes((prev) => prev.filter((r) => r.recipe_id !== recipeId));
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <>
      <section className="section">
        <div className="container">
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'flex-end',
              gap: '1.5rem',
              marginBottom: '2.5rem',
            }}
          >
            <div className="ed-page-header" style={{ marginBottom: 0 }}>
              <Reveal as="p" className="label">Recipe Collection</Reveal>
              <Reveal as="h1" className="h2" delay={0.08}>
                Recipes Worth <em>Remembering</em> &amp; Your Kitchen Archive.
              </Reveal>
              <Reveal as="p" className="lead" delay={0.14}>
                Explore our built-in featured traditional dishes separately from the recipes created and saved from your kitchen.
              </Reveal>
            </div>

            <Link to="/create" className="btn btn--primary">
              Create Family Recipe <Arrow />
            </Link>
          </div>

          {/* Collection 1: Featured Traditional Recipes */}
          <div style={{ marginBottom: '4rem' }}>
            <div style={{ marginBottom: '1.5rem' }}>
              <p className="label" style={{ marginBottom: '0.5rem' }}>Featured Traditional Recipes · Built-In Collection</p>
              <h2 className="h3">Traditional flavours curated for every home kitchen</h2>
            </div>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
                gap: '1.75rem',
              }}
            >
              {FEATURED_RECIPES.map((dish) => (
                <article
                  key={dish.recipe_id}
                  style={{
                    background: 'var(--white)',
                    border: '1px solid rgba(41, 39, 32, 0.1)',
                    borderRadius: '6px',
                    overflow: 'hidden',
                    display: 'flex',
                    flexDirection: 'column',
                  }}
                >
                  <Link
                    to={`/recipes/featured/${dish.slug}`}
                    style={{ display: 'block', aspectRatio: '4 / 3', overflow: 'hidden', background: 'var(--forest)' }}
                  >
                    <img
                      src={dish.thumbnail_url}
                      alt={dish.recipe_name}
                      style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                    />
                  </Link>

                  <div style={{ padding: '1.35rem', display: 'grid', gap: '0.65rem', flex: 1 }}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', alignItems: 'center' }}>
                      <span className="ed-tag ed-tag--gold">Featured Recipe</span>
                      <span style={{ fontSize: '0.72rem', fontWeight: 600, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'rgba(41, 39, 32, 0.65)' }}>
                        {dish.category}
                      </span>
                    </div>
                    <Link to={`/recipes/featured/${dish.slug}`}>
                      <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '1.5rem', fontWeight: 400, lineHeight: 1.15 }}>
                        {dish.recipe_name}
                      </h3>
                    </Link>
                    <p className="ed-help" style={{ flex: 1 }}>{dish.description}</p>
                    <div className="ed-actions" style={{ justifyContent: 'space-between', paddingTop: '0.65rem', borderTop: '1px solid rgba(41, 39, 32, 0.08)' }}>
                      <Link to={`/recipes/featured/${dish.slug}`} className="btn btn--primary" style={{ padding: '0.62rem 1.15rem' }}>
                        View Recipe <Arrow />
                      </Link>
                      <button
                        type="button"
                        className="btn btn--outline"
                        style={{ padding: '0.58rem 0.85rem' }}
                        onClick={() => downloadRecipeAsPdf(dish)}
                        title="Download PDF"
                        aria-label={`Download ${dish.recipe_name} PDF`}
                      >
                        <Download size={15} />
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>

          {/* Collection 2: My Recipes */}
          <div>
            <div style={{ marginBottom: '1.5rem' }}>
              <p className="label" style={{ marginBottom: '0.5rem' }}>My Recipes · Saved User Recipes</p>
              <h2 className="h3">Recipes created and preserved by you</h2>
            </div>

            <form className="ed-panel" style={{ marginBottom: '2rem' }} onSubmit={handleSearchSubmit}>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
                  gap: '1rem',
                  alignItems: 'end',
                }}
              >
                <div className="ed-field" style={{ marginBottom: 0 }}>
                  <label htmlFor="lib-search">Search dishes or ingredients</label>
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <input
                      id="lib-search"
                      className="ed-input"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Gajar, saag, halwa..."
                    />
                    <button type="submit" className="btn btn--primary" style={{ padding: '0.7rem 1rem' }} aria-label="Search">
                      <Search size={16} />
                    </button>
                  </div>
                </div>

                <div className="ed-field" style={{ marginBottom: 0 }}>
                  <label htmlFor="lib-cuisine">Cuisine</label>
                  <select id="lib-cuisine" className="ed-select" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
                    <option value="all">All Cuisines</option>
                    <option value="Punjabi">Punjabi</option>
                    <option value="North Indian">North Indian</option>
                    <option value="Indian">Indian</option>
                    <option value="Indian Traditional">Indian Traditional</option>
                    <option value="South Indian">South Indian</option>
                  </select>
                </div>

                <div className="ed-field" style={{ marginBottom: 0 }}>
                  <label htmlFor="lib-category">Category</label>
                  <select id="lib-category" className="ed-select" value={category} onChange={(e) => setCategory(e.target.value)}>
                    <option value="all">All Categories</option>
                    <option value="Traditional Family Recipe">Traditional Family Recipe</option>
                    <option value="Traditional Dessert">Traditional Dessert</option>
                    <option value="Main Course">Main Course</option>
                    <option value="Breakfast">Breakfast</option>
                    <option value="Salad">Salad</option>
                    <option value="Snack">Snack</option>
                    <option value="Dessert">Dessert</option>
                    <option value="Home Dish">Home Dish</option>
                  </select>
                </div>

                <div className="ed-field" style={{ marginBottom: 0 }}>
                  <label htmlFor="lib-language">Language</label>
                  <select id="lib-language" className="ed-select" value={language} onChange={(e) => setLanguage(e.target.value)}>
                    <option value="all">All Languages</option>
                    <option value="Punjabi">Punjabi</option>
                    <option value="Hindi">Hindi</option>
                    <option value="English">English</option>
                  </select>
                </div>
              </div>
              {(search || cuisine !== 'all' || category !== 'all' || language !== 'all') && (
                <div style={{ marginTop: '0.75rem', display: 'flex', justifyContent: 'flex-end' }}>
                  <button
                    type="button"
                    className="btn btn--outline"
                    style={{ padding: '0.45rem 0.9rem', fontSize: '0.82rem' }}
                    onClick={() => {
                      setSearch('');
                      setCuisine('all');
                      setCategory('all');
                      setLanguage('all');
                      fetchRecipes({ search: '', cuisine: 'all', category: 'all', language: 'all' });
                    }}
                  >
                    Clear Filters
                  </button>
                </div>
              )}
            </form>

            {error && (
              <div className="ed-notice ed-notice--error" style={{ marginBottom: '2rem' }}>
                {error}
              </div>
            )}

            {loading ? (
              <div className="ed-panel">Loading your saved recipes…</div>
            ) : recipes.length === 0 ? (
              <div className="ed-panel" style={{ textAlign: 'center', padding: '3rem 1.5rem' }}>
                <h3 className="h3">No matching saved recipes</h3>
                <p className="ed-help" style={{ maxWidth: '30rem', margin: '0 auto' }}>
                  Recipes you generate through Create Recipe or Upload Recording will appear here cleanly separated from Featured Recipes.
                </p>
                <div className="ed-actions" style={{ justifyContent: 'center', marginTop: '0.5rem' }}>
                  <Link className="btn btn--primary" to="/create">
                    Create Family Recipe <Arrow />
                  </Link>
                </div>
              </div>
            ) : (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))',
                  gap: '1.75rem',
                }}
              >
                {recipes.map((recipe, index) => (
                  <article
                    key={recipe.recipe_id}
                    style={{
                      background: 'var(--white)',
                      border: '1px solid rgba(41, 39, 32, 0.1)',
                      borderRadius: '6px',
                      overflow: 'hidden',
                      display: 'flex',
                      flexDirection: 'column',
                    }}
                  >
                    <Link
                      to={`/recipes/${recipe.recipe_id}`}
                      style={{ display: 'block', aspectRatio: '4 / 3', overflow: 'hidden', background: 'var(--forest)' }}
                    >
                      <img
                        src={resolveRecipeCover(recipe, index)}
                        alt={recipe.recipe_name}
                        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                      />
                    </Link>

                    <div style={{ padding: '1.35rem', display: 'grid', gap: '0.65rem', flex: 1 }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', alignItems: 'center' }}>
                        <span className="ed-tag ed-tag--forest">My Recipe</span>
                        <span style={{ fontSize: '0.72rem', fontWeight: 600, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'rgba(41, 39, 32, 0.65)' }}>
                          {[recipe.language, recipe.cuisine].filter(Boolean).join(' · ')}
                        </span>
                      </div>
                      <Link to={`/recipes/${recipe.recipe_id}`}>
                        <h3 style={{ fontFamily: 'var(--font-display)', fontSize: '1.5rem', fontWeight: 400, lineHeight: 1.15 }}>
                          {recipe.recipe_name}
                        </h3>
                      </Link>
                      <p className="ed-help" style={{ flex: 1 }}>
                        {recipe.description || `${recipe.ingredients?.length || 0} ingredients · ${recipe.steps?.length || 0} steps`}
                      </p>

                      <div className="ed-actions" style={{ justifyContent: 'space-between', paddingTop: '0.65rem', borderTop: '1px solid rgba(41, 39, 32, 0.08)' }}>
                        <Link to={`/recipes/${recipe.recipe_id}`} className="btn btn--primary" style={{ padding: '0.62rem 1.15rem' }}>
                          View Recipe <Arrow />
                        </Link>

                        <div style={{ display: 'flex', gap: '0.45rem' }}>
                          <button
                            type="button"
                            className="btn btn--outline"
                            style={{ padding: '0.58rem 0.85rem' }}
                            onClick={() => downloadRecipeAsPdf(recipe)}
                            title="Download PDF"
                            aria-label={`Download ${recipe.recipe_name} PDF`}
                          >
                            <Download size={15} />
                          </button>
                          <button
                            type="button"
                            className="btn btn--outline"
                            style={{ padding: '0.58rem 0.85rem', borderColor: 'rgba(182, 92, 54, 0.35)', color: 'var(--terracotta)' }}
                            onClick={() => handleDelete(recipe.recipe_id, recipe.recipe_name)}
                            title="Delete Recipe"
                            aria-label={`Delete ${recipe.recipe_name}`}
                          >
                            <Trash2 size={15} />
                          </button>
                        </div>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>
    </>
  );
}
