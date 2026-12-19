import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Camera,
  Check,
  Loader2,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import Reveal from '../components/ui/Reveal';
import Arrow from '../components/ui/Arrow';

export default function IdentifyIngredientsPage() {
  const navigate = useNavigate();
  const [selectedFile, setSelectedFile] = useState(null);
  const [sourceType, setSourceType] = useState('image');
  const [previewUrl, setPreviewUrl] = useState('');
  const [contextHint, setContextHint] = useState('');

  const [analyzing, setAnalyzing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saveMessage, setSaveMessage] = useState('');
  const [analysis, setAnalysis] = useState(null);
  const [ingredients, setIngredients] = useState([]);

  const [newIngName, setNewIngName] = useState('');
  const [newIngRegional, setNewIngRegional] = useState('');
  const [newIngCategory, setNewIngCategory] = useState('Spice / Pantry');
  const [newIngQty, setNewIngQty] = useState('');
  const [newIngUnit, setNewIngUnit] = useState('');
  const [newIngForm, setNewIngForm] = useState('raw');

  useEffect(() => {
    let active = true;
    const restoreSaved = async () => {
      try {
        const savedId = sessionStorage.getItem('andaaz_active_analysis_id');
        let doc = null;
        if (savedId) {
          try {
            doc = await api.getIngredientAnalysis(savedId);
          } catch {
            doc = null;
          }
        }
        if (!doc) {
          const all = await api.listIngredientAnalyses();
          if (Array.isArray(all) && all.length > 0) {
            doc = all[0];
          }
        }
        if (active && doc) {
          setAnalysis(doc);
          setIngredients(doc.ingredients || []);
          if (doc.preview_url) setPreviewUrl(doc.preview_url);
          sessionStorage.setItem('andaaz_active_analysis_id', doc.analysis_id);
        }
      } catch {
        // ignore if backend unavailable
      }
    };
    restoreSaved();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl && previewUrl.startsWith('blob:')) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const handleFileSelected = (e, mode = 'image') => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedFile(file);
    setSourceType(file.type.startsWith('video/') || mode === 'video' ? 'video' : 'image');
    if (file.type.startsWith('image/')) {
      setPreviewUrl(URL.createObjectURL(file));
    } else {
      setPreviewUrl('');
    }
    setError('');
    setSaveMessage('');
  };

  const runAnalysis = async ({ useSample = false } = {}) => {
    if (!useSample && !selectedFile) {
      setError('Please upload an ingredient photo, capture a snapshot, upload a video, or load the sample tray.');
      return;
    }
    setAnalyzing(true);
    setError('');
    setSaveMessage('');
    try {
      const result = await api.analyzeIngredients({
        file: useSample ? null : selectedFile,
        sourceType: useSample ? 'sample' : sourceType,
        contextHint,
        useSampleImage: useSample,
      });
      setAnalysis(result);
      setIngredients(result.ingredients || []);
      sessionStorage.setItem('andaaz_active_analysis_id', result.analysis_id);
      if (result.preview_url) {
        setPreviewUrl(result.preview_url);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setAnalyzing(false);
    }
  };

  const updateRow = (idx, patch) => {
    setIngredients((prev) => prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const removeRow = (idx) => {
    setIngredients((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleAddManual = () => {
    if (!newIngName.trim()) return;
    const qty = newIngQty.trim();
    const hasQty = Boolean(qty) && !/^needs confirmation$/i.test(qty);
    const item = {
      id: `ing_manual_${Date.now()}`,
      name: newIngName.trim(),
      regional_name: newIngRegional.trim() || null,
      category: newIngCategory.trim() || 'General',
      confidence: 'high',
      confidence_score: null,
      estimated_quantity: hasQty ? qty : 'Needs confirmation',
      unit: newIngUnit.trim() || null,
      quantity_source: hasQty ? 'user_confirmed' : 'needs_confirmation',
      visual_description: 'Manually added by family cook.',
      form: newIngForm,
      needs_confirmation: !hasQty,
      uncertain_label: null,
      confirmed: true,
    };
    setIngredients((prev) => [...prev, item]);
    setNewIngName('');
    setNewIngRegional('');
    setNewIngQty('');
    setNewIngUnit('');
  };

  const persistCurrentList = async () => {
    const cleaned = ingredients.filter((i) => (i.name || '').trim().length > 0);
    if (cleaned.length !== ingredients.length) {
      throw new Error('Ingredient names cannot be empty.');
    }
    const updated = analysis?.analysis_id
      ? await api.confirmIngredients(analysis.analysis_id, { ingredients: cleaned })
      : await api.saveManualIngredients({ ingredients: cleaned });
    setAnalysis(updated);
    setIngredients(updated.ingredients);
    sessionStorage.setItem('andaaz_active_analysis_id', updated.analysis_id);
    sessionStorage.setItem('andaaz_confirmed_ingredients', JSON.stringify(updated.ingredients));
    return updated;
  };

  const handleSaveConfirmed = async () => {
    if (!analysis && ingredients.length === 0) return;
    setSaving(true);
    setError('');
    setSaveMessage('');
    try {
      await persistCurrentList();
      setSaveMessage('Confirmed ingredient list saved! It remains ready even if you navigate away.');
    } catch (err) {
      setError(`Could not save ingredient list: ${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleUseInRecipe = async () => {
    if (ingredients.length === 0) {
      setError('Add or detect at least one ingredient before opening Create Recipe.');
      return;
    }
    setSaving(true);
    setError('');
    setSaveMessage('');
    try {
      const updated = await persistCurrentList();
      navigate('/create', { state: { transferredIngredients: updated.ingredients } });
    } catch (err) {
      setError(`Could not save and transfer ingredients: ${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="section">
      <div className="container" style={{ display: 'grid', gap: '2.5rem' }}>
        <div className="ed-page-header" style={{ marginBottom: 0 }}>
          <Reveal as="p" className="label">Ingredient Recognition</Reveal>
          <Reveal as="h1" className="h2" delay={0.08}>
            Confirm spices, produce, and <em>regional names.</em>
          </Reveal>
          <Reveal as="p" className="lead" delay={0.14}>
            Preview an ingredient photograph or load the sample tray, add or edit English and Punjabi/Hindi
            names manually, mark uncertain amounts for confirmation, and send them into Create Recipe.
          </Reveal>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
            gap: '2rem',
            alignItems: 'start',
          }}
        >
          <div className="ed-panel">
            <h2 className="h3">1. Choose Image or Cooking Clip</h2>

            <div className="ed-field">
              <label htmlFor="img-upload">Ingredient Photo (.jpg, .png, .webp)</label>
              <input
                id="img-upload"
                type="file"
                accept="image/*"
                className="ed-input"
                onChange={(e) => handleFileSelected(e, 'image')}
              />
            </div>

            <div className="ed-field">
              <label htmlFor="cam-capture">Or Capture from Camera</label>
              <input
                id="cam-capture"
                type="file"
                accept="image/*"
                capture="environment"
                className="ed-input"
                onChange={(e) => handleFileSelected(e, 'image')}
              />
            </div>

            <div className="ed-field">
              <label htmlFor="vid-ing-upload">Or Select a Cooking Video</label>
              <input
                id="vid-ing-upload"
                type="file"
                accept="video/mp4,video/quicktime,video/webm"
                className="ed-input"
                onChange={(e) => handleFileSelected(e, 'video')}
              />
            </div>

            <div className="ed-field">
              <label htmlFor="ctx-hint">Dish or Regional Context (Optional)</label>
              <input
                id="ctx-hint"
                className="ed-input"
                value={contextHint}
                onChange={(e) => setContextHint(e.target.value)}
                placeholder="e.g. Winter Gajar Ka Halwa ingredients in Punjabi"
              />
            </div>

            <div className="ed-actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => runAnalysis({ useSample: false })}
                disabled={analyzing}
              >
                {analyzing ? <Loader2 size={15} /> : <Camera size={15} />}
                {analyzing ? 'Identifying…' : 'Identify Ingredients'}
              </button>

              <button
                type="button"
                className="btn btn--outline"
                onClick={() => runAnalysis({ useSample: true })}
                disabled={analyzing}
              >
                <Sparkles size={15} /> Load Sample Tray
              </button>
            </div>
          </div>

          <div className="ed-panel">
            <h2 className="h3">Preview</h2>
            {previewUrl ? (
              <div style={{ borderRadius: '4px', overflow: 'hidden', border: '1px solid rgba(41,39,32,0.12)', background: 'var(--white)' }}>
                <img
                  src={previewUrl}
                  alt="Selected ingredients tray"
                  style={{ width: '100%', maxHeight: '20rem', objectFit: 'contain' }}
                />
              </div>
            ) : (
              <div
                style={{
                  minHeight: '14rem',
                  display: 'grid',
                  placeItems: 'center',
                  textAlign: 'center',
                  padding: '2rem',
                  border: '1.5px dashed rgba(41, 39, 32, 0.28)',
                  borderRadius: '4px',
                  color: 'rgba(41, 39, 32, 0.65)',
                }}
              >
                <p>Select an image above or click “Load Sample Tray” to preview ingredients.</p>
              </div>
            )}

            {analysis && (
              <div className={`ed-notice ${analysis.is_demo ? '' : 'ed-notice--success'}`}>
                <div className="ed-notice__title">
                  {analysis.is_demo ? 'Sample Demonstration Tray' : 'Confirmed Ingredient List'}
                </div>
                <p className="ed-help">
                  {analysis.notes?.[0] || 'Saved for recipe creation.'}
                </p>
              </div>
            )}
          </div>
        </div>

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

        {/* Ingredient Editor & Confirmation List */}
        <div className="ed-panel">
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '1rem' }}>
            <div>
              <h2 className="h3">2. Review & Confirm Ingredients ({ingredients.length})</h2>
              <p className="ed-help">
                Photos never dictate exact gram amounts — leave quantity as “Needs confirmation” or enter your family’s actual amount.
              </p>
            </div>
            <div className="ed-actions">
              <button
                type="button"
                className="btn btn--outline"
                onClick={handleSaveConfirmed}
                disabled={saving}
              >
                <Save size={15} /> {saving ? 'Saving…' : 'Save Confirmed List'}
              </button>
              <button
                type="button"
                className="btn btn--primary"
                onClick={handleUseInRecipe}
                disabled={saving || ingredients.length === 0}
              >
                Use in Create Recipe <Arrow />
              </button>
            </div>
          </div>

          {ingredients.length > 0 && (
            <div style={{ display: 'grid', gap: '1rem' }}>
              {ingredients.map((item, idx) => (
                <div
                  key={item.id || `${item.name}-${idx}`}
                  style={{
                    background: 'var(--white)',
                    border: '1px solid rgba(41, 39, 32, 0.1)',
                    borderRadius: '4px',
                    padding: '1rem 1.15rem',
                    display: 'grid',
                    gap: '0.75rem',
                  }}
                >
                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
                      gap: '0.65rem',
                      alignItems: 'center',
                    }}
                  >
                    <input
                      className="ed-input"
                      aria-label="Ingredient Name"
                      value={item.name || ''}
                      onChange={(e) => updateRow(idx, { name: e.target.value })}
                      placeholder="English name"
                    />
                    <input
                      className="ed-input"
                      aria-label="Regional Name"
                      value={item.regional_name || ''}
                      onChange={(e) => updateRow(idx, { regional_name: e.target.value })}
                      placeholder="Punjabi / Hindi name"
                    />
                    <input
                      className="ed-input"
                      aria-label="Estimated Quantity"
                      value={item.estimated_quantity || ''}
                      onChange={(e) =>
                        updateRow(idx, {
                          estimated_quantity: e.target.value,
                          quantity_source:
                            e.target.value.trim() && !/^needs confirmation$/i.test(e.target.value.trim())
                              ? 'user_confirmed'
                              : 'needs_confirmation',
                          needs_confirmation:
                            !e.target.value.trim() || /^needs confirmation$/i.test(e.target.value.trim()),
                        })
                      }
                      placeholder="Quantity / Needs confirmation"
                    />
                    <input
                      className="ed-input"
                      aria-label="Unit"
                      value={item.unit || ''}
                      onChange={(e) => updateRow(idx, { unit: e.target.value })}
                      placeholder="Unit (optional)"
                    />
                    <select
                      className="ed-select"
                      aria-label="Form"
                      value={item.form || 'uncertain'}
                      onChange={(e) => updateRow(idx, { form: e.target.value })}
                    >
                      <option value="raw">Raw</option>
                      <option value="cooked">Cooked</option>
                      <option value="uncertain">Uncertain</option>
                    </select>
                  </div>

                  <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', fontSize: '0.86rem', color: 'rgba(41,39,32,0.72)' }}>
                    <span>
                      {item.visual_description || item.category}
                      {' · '}
                      Confidence: {item.confidence_score != null ? `${Math.round(item.confidence_score * 100)}%` : 'Not available'}
                    </span>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', color: 'var(--charcoal)', fontWeight: 500 }}>
                        <input
                          type="checkbox"
                          checked={Boolean(item.confirmed)}
                          onChange={(e) => updateRow(idx, { confirmed: e.target.checked })}
                        />
                        <Check size={14} /> Confirmed
                      </label>
                      <button
                        type="button"
                        onClick={() => removeRow(idx)}
                        style={{ color: 'var(--terracotta)', display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}
                      >
                        <Trash2 size={14} /> Remove
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Manual add */}
          <div style={{ paddingTop: '1rem', borderTop: '1px solid rgba(41, 39, 32, 0.1)', display: 'grid', gap: '0.85rem' }}>
            <p className="label" style={{ marginBottom: 0 }}>Add Missing Ingredient</p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.65rem' }}>
              <input
                className="ed-input"
                value={newIngName}
                onChange={(e) => setNewIngName(e.target.value)}
                placeholder="Name (e.g. Cardamom)"
              />
              <input
                className="ed-input"
                value={newIngRegional}
                onChange={(e) => setNewIngRegional(e.target.value)}
                placeholder="Regional (e.g. Elaichi)"
              />
              <input
                className="ed-input"
                value={newIngCategory}
                onChange={(e) => setNewIngCategory(e.target.value)}
                placeholder="Category"
              />
              <input
                className="ed-input"
                value={newIngQty}
                onChange={(e) => setNewIngQty(e.target.value)}
                placeholder="Quantity (optional)"
              />
              <input
                className="ed-input"
                value={newIngUnit}
                onChange={(e) => setNewIngUnit(e.target.value)}
                placeholder="Unit (optional)"
              />
              <select className="ed-select" value={newIngForm} onChange={(e) => setNewIngForm(e.target.value)}>
                <option value="raw">Raw</option>
                <option value="cooked">Cooked</option>
                <option value="uncertain">Uncertain</option>
              </select>
            </div>
            <button type="button" className="btn btn--outline" style={{ justifySelf: 'start' }} onClick={handleAddManual}>
              <Plus size={15} /> Add to List
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
