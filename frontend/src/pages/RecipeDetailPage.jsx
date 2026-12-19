import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Edit3, Film, Plus, Save, Trash2, Unlink, X } from 'lucide-react';
import { api } from '../api/client';
import { findFeaturedRecipe } from '../data/featuredRecipes';
import RecipeViewer from '../components/RecipeViewer';

export default function RecipeDetailPage() {
  const { recipeId, slug } = useParams();
  const navigate = useNavigate();
  const featured = findFeaturedRecipe(slug || recipeId);

  const [recipe, setRecipe] = useState(featured);
  const [loading, setLoading] = useState(!featured);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saveMessage, setSaveMessage] = useState('');
  const [editingMeta, setEditingMeta] = useState(false);
  const [metaForm, setMetaForm] = useState({
    recipe_name: '',
    cuisine: '',
    category: '',
    description: '',
    story_note: '',
    thumbnail_url: '',
    ingredients: [],
    steps: [],
  });

  const populateForm = (doc) => {
    setMetaForm({
      recipe_name: doc.recipe_name || '',
      cuisine: doc.cuisine || '',
      category: doc.category || '',
      description: doc.description || '',
      story_note: doc.story_note || '',
      thumbnail_url: doc.thumbnail_url || '',
      ingredients: (doc.ingredients || []).map((ing) => ({ ...ing })),
      steps: (doc.steps || []).map((st) => ({ ...st })),
    });
  };

  useEffect(() => {
    if (featured) {
      setRecipe(featured);
      setLoading(false);
      setError('');
      setSaveMessage('');
      setEditingMeta(false);
      return undefined;
    }

    let active = true;
    setLoading(true);
    setError('');
    setSaveMessage('');
    api
      .getRecipe(recipeId)
      .then((doc) => {
        if (!active) return;
        setRecipe(doc);
        populateForm(doc);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [recipeId, slug, featured]);

  const handleIngredientChange = (idx, patch) => {
    setMetaForm((prev) => ({
      ...prev,
      ingredients: prev.ingredients.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    }));
  };

  const handleAddIngredient = () => {
    setMetaForm((prev) => ({
      ...prev,
      ingredients: [
        ...prev.ingredients,
        {
          id: `ing_edit_${Date.now()}`,
          name: '',
          regional_name: '',
          category: 'General',
          confidence: 'high',
          confidence_score: null,
          estimated_quantity: 'Needs confirmation',
          unit: null,
          quantity_source: 'needs_confirmation',
          visual_description: 'Added by family cook.',
          form: 'uncertain',
          needs_confirmation: true,
          confirmed: true,
        },
      ],
    }));
  };

  const handleRemoveIngredient = (idx) => {
    setMetaForm((prev) => ({
      ...prev,
      ingredients: prev.ingredients.filter((_, i) => i !== idx),
    }));
  };

  const handleStepChange = (idx, patch) => {
    setMetaForm((prev) => ({
      ...prev,
      steps: prev.steps.map((st, i) => (i === idx ? { ...st, ...patch } : st)),
    }));
  };

  const handleLinkFrameToStep = (stepIdx, frame) => {
    handleStepChange(stepIdx, {
      visual_source: 'video_frame',
      visual_reference_url: frame.image_url,
      visual_cue: `User-linked video frame (${frame.timestamp || `Frame ${(frame.frame_index ?? 0) + 1}`})`,
    });
  };

  const handleUnlinkFrameFromStep = (stepIdx) => {
    handleStepChange(stepIdx, {
      visual_source: 'none',
      visual_reference_url: null,
      visual_cue: '',
    });
  };

  const handleSaveMeta = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSaveMessage('');
    try {
      const cleanedIngredients = metaForm.ingredients
        .filter((item) => (item.name || '').trim().length > 0)
        .map((item) => {
          const qty = (item.estimated_quantity ?? '').toString().trim();
          const hasQty = qty.length > 0 && !/^needs confirmation$/i.test(qty);
          return {
            ...item,
            name: item.name.trim(),
            regional_name: item.regional_name?.trim() || null,
            estimated_quantity: hasQty ? qty : 'Needs confirmation',
            unit: item.unit?.trim() || null,
            quantity_source: hasQty ? 'user_confirmed' : 'needs_confirmation',
            needs_confirmation: !hasQty,
            confirmed: Boolean(hasQty || item.confirmed),
          };
        });

      const cleanedSteps = metaForm.steps.map((st, idx) => ({
        ...st,
        step_number: idx + 1,
        cooking_stage: (st.cooking_stage || '').trim() || `Step ${idx + 1}`,
        instruction: (st.instruction || '').trim(),
      }));

      const updated = await api.updateRecipe(recipeId, {
        recipe_name: metaForm.recipe_name.trim(),
        cuisine: metaForm.cuisine.trim(),
        category: metaForm.category.trim(),
        description: metaForm.description.trim(),
        story_note: metaForm.story_note.trim(),
        thumbnail_url: metaForm.thumbnail_url || null,
        ingredients: cleanedIngredients,
        steps: cleanedSteps,
      });
      setRecipe(updated);
      populateForm(updated);
      setEditingMeta(false);
      setSaveMessage('Recipe changes and linked video frames saved.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!recipe || recipe.is_featured) return;
    if (!window.confirm(`Delete "${recipe.recipe_name}" permanently?`)) return;
    try {
      await api.deleteRecipe(recipe.recipe_id);
      navigate('/library');
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <section className="section">
        <div className="container">
          <div className="ed-panel">Opening recipe…</div>
        </div>
      </section>
    );
  }

  if (error && !recipe) {
    return (
      <section className="section">
        <div className="container">
          <div className="ed-notice ed-notice--error">
            <p>{error}</p>
            <Link to="/library" className="btn btn--outline" style={{ justifySelf: 'start' }}>
              <ArrowLeft size={15} /> Back to Recipes
            </Link>
          </div>
        </div>
      </section>
    );
  }

  const timelineFrames = (recipe?.cooking_timeline || []).filter((f) => Boolean(f.image_url));

  return (
    <section className="section">
      <div className="container" style={{ display: 'grid', gap: '1.75rem' }}>
        {!recipe?.is_featured && (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
            <div>
              {timelineFrames.length > 0 && !editingMeta && (
                <span className="ed-tag ed-tag--forest">
                  <Film size={13} /> {timelineFrames.length} extracted video frames available to link
                </span>
              )}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
              <button
                type="button"
                className="btn btn--outline"
                onClick={() => {
                  if (!editingMeta && recipe) populateForm(recipe);
                  setEditingMeta((v) => !v);
                  setSaveMessage('');
                }}
              >
                {editingMeta ? <X size={15} /> : <Edit3 size={15} />}
                {editingMeta
                  ? 'Close Recipe Editor'
                  : timelineFrames.length > 0
                    ? 'Edit Recipe & Link Frames'
                    : 'Edit Recipe'}
              </button>
              <button
                type="button"
                className="btn btn--outline"
                style={{ borderColor: 'rgba(182, 92, 54, 0.45)', color: 'var(--terracotta)' }}
                onClick={handleDelete}
              >
                <Trash2 size={15} /> Delete Recipe
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="ed-notice ed-notice--error" role="alert">
            {error}
          </div>
        )}
        {saveMessage && (
          <div className="ed-notice ed-notice--success" role="status">
            {saveMessage}
          </div>
        )}

        {editingMeta && !recipe?.is_featured && (
          <form className="ed-panel" onSubmit={handleSaveMeta}>
            <h2 className="h3">Edit Recipe Details, Steps &amp; Video Frames</h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1rem' }}>
              <div className="ed-field">
                <label htmlFor="edit-name">Recipe Name</label>
                <input
                  id="edit-name"
                  className="ed-input"
                  value={metaForm.recipe_name}
                  onChange={(e) => setMetaForm({ ...metaForm, recipe_name: e.target.value })}
                  required
                />
              </div>
              <div className="ed-field">
                <label htmlFor="edit-cuisine">Cuisine</label>
                <input
                  id="edit-cuisine"
                  className="ed-input"
                  value={metaForm.cuisine}
                  onChange={(e) => setMetaForm({ ...metaForm, cuisine: e.target.value })}
                />
              </div>
              <div className="ed-field">
                <label htmlFor="edit-cat">Category</label>
                <input
                  id="edit-cat"
                  className="ed-input"
                  value={metaForm.category}
                  onChange={(e) => setMetaForm({ ...metaForm, category: e.target.value })}
                />
              </div>
            </div>

            <div className="ed-field">
              <label htmlFor="edit-desc">Short Introduction</label>
              <textarea
                id="edit-desc"
                className="ed-textarea"
                rows={2}
                value={metaForm.description}
                onChange={(e) => setMetaForm({ ...metaForm, description: e.target.value })}
              />
            </div>

            <div className="ed-field">
              <label htmlFor="edit-story">Family Note / Tip</label>
              <textarea
                id="edit-story"
                className="ed-textarea"
                rows={2}
                value={metaForm.story_note}
                onChange={(e) => setMetaForm({ ...metaForm, story_note: e.target.value })}
              />
            </div>

            {/* Editable Ingredients */}
            <div style={{ display: 'grid', gap: '0.65rem', paddingTop: '0.5rem', borderTop: '1px solid rgba(41,39,32,0.1)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                <h3 className="h3" style={{ fontSize: '1.15rem' }}>Ingredients</h3>
                <button type="button" className="btn btn--outline" style={{ padding: '0.45rem 0.9rem' }} onClick={handleAddIngredient}>
                  <Plus size={14} /> Add Ingredient
                </button>
              </div>
              {metaForm.ingredients.map((ing, idx) => (
                <div
                  key={ing.id || idx}
                  style={{ display: 'grid', gridTemplateColumns: '2fr 1.5fr 1fr 1fr auto', gap: '0.5rem', alignItems: 'center' }}
                >
                  <input
                    className="ed-input"
                    value={ing.name || ''}
                    onChange={(e) => handleIngredientChange(idx, { name: e.target.value })}
                    placeholder="Ingredient name"
                    required
                  />
                  <input
                    className="ed-input"
                    value={ing.regional_name || ''}
                    onChange={(e) => handleIngredientChange(idx, { regional_name: e.target.value })}
                    placeholder="Regional name"
                  />
                  <input
                    className="ed-input"
                    value={ing.estimated_quantity === 'Needs confirmation' ? '' : ing.estimated_quantity || ''}
                    onChange={(e) => handleIngredientChange(idx, { estimated_quantity: e.target.value })}
                    placeholder="Amount"
                  />
                  <input
                    className="ed-input"
                    value={ing.unit || ''}
                    onChange={(e) => handleIngredientChange(idx, { unit: e.target.value })}
                    placeholder="Unit"
                  />
                  <button
                    type="button"
                    onClick={() => handleRemoveIngredient(idx)}
                    style={{ color: 'var(--terracotta)', padding: '0.35rem' }}
                    aria-label="Remove ingredient"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              ))}
            </div>

            {/* Editable Steps + Manual Frame Association */}
            <div style={{ display: 'grid', gap: '0.9rem', paddingTop: '0.75rem', borderTop: '1px solid rgba(41,39,32,0.1)' }}>
              <div>
                <h3 className="h3" style={{ fontSize: '1.15rem' }}>Preparation Steps</h3>
                {timelineFrames.length > 0 && (
                  <p className="ed-help">
                    Click any extracted video frame below a step to attach it as supporting step media.
                  </p>
                )}
              </div>

              {metaForm.steps.map((st, idx) => (
                <div
                  key={`${st.step_number || idx}-${idx}`}
                  style={{
                    padding: '0.9rem',
                    borderRadius: '4px',
                    background: 'var(--white)',
                    border: '1px solid rgba(41, 39, 32, 0.12)',
                    display: 'grid',
                    gap: '0.6rem',
                  }}
                >
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: '0.6rem' }}>
                    <input
                      className="ed-input"
                      value={st.cooking_stage || ''}
                      onChange={(e) => handleStepChange(idx, { cooking_stage: e.target.value })}
                      placeholder={`Step ${idx + 1} title`}
                    />
                    <input
                      className="ed-input"
                      value={st.instruction || ''}
                      onChange={(e) => handleStepChange(idx, { instruction: e.target.value })}
                      placeholder="Cooking instruction"
                      required
                    />
                  </div>

                  {timelineFrames.length > 0 && (
                    <div style={{ display: 'grid', gap: '0.45rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                        <span className="ed-help" style={{ margin: 0 }}>
                          {st.visual_source === 'video_frame' && st.visual_reference_url
                            ? 'Linked frame attached to this step'
                            : 'No frame attached to this step'}
                        </span>
                        {st.visual_source === 'video_frame' && st.visual_reference_url && (
                          <button
                            type="button"
                            className="btn btn--outline"
                            style={{ padding: '0.3rem 0.65rem', fontSize: '0.78rem' }}
                            onClick={() => handleUnlinkFrameFromStep(idx)}
                          >
                            <Unlink size={12} /> Unlink Frame
                          </button>
                        )}
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                        {timelineFrames.map((frame, fIdx) => {
                          const isSelected = st.visual_reference_url === frame.image_url;
                          return (
                            <button
                              key={`${frame.frame_index ?? fIdx}-${frame.timestamp}`}
                              type="button"
                              onClick={() => handleLinkFrameToStep(idx, frame)}
                              style={{
                                border: isSelected ? '2px solid var(--terracotta)' : '1px solid rgba(41,39,32,0.18)',
                                borderRadius: '4px',
                                padding: '0.2rem',
                                background: isSelected ? 'rgba(182, 92, 54, 0.08)' : 'var(--cream)',
                                display: 'grid',
                                gap: '0.2rem',
                                cursor: 'pointer',
                              }}
                              title={`Link frame at ${frame.timestamp} to Step ${idx + 1}`}
                            >
                              <img
                                src={frame.image_url}
                                alt={`Video frame ${frame.timestamp}`}
                                style={{ width: '76px', height: '52px', objectFit: 'cover', borderRadius: '2px' }}
                              />
                              <span style={{ fontSize: '0.7rem', color: 'var(--ink)' }}>{frame.timestamp}</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="ed-actions">
              <button type="submit" className="btn btn--primary" disabled={saving}>
                <Save size={15} /> {saving ? 'Saving…' : 'Save Changes'}
              </button>
            </div>
          </form>
        )}

        <RecipeViewer recipe={recipe} backTo="/library" backLabel="Back to Recipes" />
      </div>
    </section>
  );
}
