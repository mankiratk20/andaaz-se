import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Check,
  FileAudio,
  Film,
  Loader2,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import Reveal from '../components/ui/Reveal';
import RecipeViewer from '../components/RecipeViewer';

export default function CreateRecipePage() {
  const location = useLocation();
  const [videoFile, setVideoFile] = useState(null);
  const [videoPreviewUrl, setVideoPreviewUrl] = useState('');
  const [uploadedVideoMeta, setUploadedVideoMeta] = useState(null);

  const [recipeName, setRecipeName] = useState('');
  const [language, setLanguage] = useState('Punjabi');
  const [cuisine, setCuisine] = useState('Punjabi');
  const [category, setCategory] = useState('Traditional Family Recipe');
  const [description, setDescription] = useState('');
  const [familyTips, setFamilyTips] = useState('');
  const [dictatedInstructions, setDictatedInstructions] = useState('');

  // Transferred or manually added ingredients
  const [importedIngredients, setImportedIngredients] = useState([]);
  const [hasTransferredList, setHasTransferredList] = useState(false);
  const [quickIngName, setQuickIngName] = useState('');
  const [quickIngRegional, setQuickIngRegional] = useState('');
  const [quickIngQty, setQuickIngQty] = useState('');
  const [quickIngUnit, setQuickIngUnit] = useState('');

  // Uploaded audio recording + Wispr Flow SDK transcription state
  const [audioFile, setAudioFile] = useState(null);
  const [uploadingAudio, setUploadingAudio] = useState(false);
  const [uploadedAudioAsset, setUploadedAudioAsset] = useState(null);
  const [transcribingAudio, setTranscribingAudio] = useState(false);
  const [audioError, setAudioError] = useState('');
  const [transcriptSource, setTranscriptSource] = useState('live_dictation');

  const [submitting, setSubmitting] = useState(false);
  const [uploadNotice, setUploadNotice] = useState('');
  const [error, setError] = useState('');
  const [job, setJob] = useState(null);
  const [generatedRecipe, setGeneratedRecipe] = useState(null);

  useEffect(() => {
    const stateList = location.state?.transferredIngredients;
    if (Array.isArray(stateList) && stateList.length > 0) {
      setImportedIngredients(stateList);
      setHasTransferredList(true);
    } else {
      try {
        const saved = sessionStorage.getItem('andaaz_confirmed_ingredients');
        if (saved) {
          const parsed = JSON.parse(saved);
          if (Array.isArray(parsed) && parsed.length > 0) {
            setImportedIngredients(parsed);
            setHasTransferredList(true);
          }
        }
      } catch {
        // ignore storage errors
      }
    }

    const rec = location.state?.uploadedRecording;
    if (rec?.uploadedAsset) {
      if (rec.language) setLanguage(rec.language);
      if (!recipeName && rec.originalName) {
        setRecipeName(rec.originalName.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '));
      }
      if (rec.mediaKind === 'audio') {
        setUploadedAudioAsset(rec.uploadedAsset);
        if (rec.transcriptText) {
          setDictatedInstructions(rec.transcriptText);
          setTranscriptSource('wispr_sdk_audio');
        }
      } else if (rec.mediaKind === 'video') {
        setUploadedVideoMeta(rec.uploadedAsset);
        if (rec.uploadedAsset.media_url) {
          setVideoPreviewUrl(rec.uploadedAsset.media_url);
        }
      }
    }
  }, [location.state]);

  useEffect(() => {
    return () => {
      if (videoPreviewUrl && videoPreviewUrl.startsWith('blob:')) {
        URL.revokeObjectURL(videoPreviewUrl);
      }
    };
  }, [videoPreviewUrl]);

  // Poll real backend processing status whenever video job is running
  useEffect(() => {
    if (!job?.job_id || job.status === 'completed' || job.status === 'failed') return undefined;

    let cancelled = false;
    let consecutiveFailures = 0;
    const jobId = job.job_id;

    const timer = setInterval(async () => {
      try {
        const latest = await api.getProcessingJob(jobId);
        if (cancelled) return;
        consecutiveFailures = 0;
        setJob(latest);
        if (latest.status === 'completed' && latest.recipe_id) {
          clearInterval(timer);
          const doc = await api.getRecipe(latest.recipe_id);
          if (!cancelled) {
            setGeneratedRecipe(doc);
            setSubmitting(false);
          }
        } else if (latest.status === 'failed') {
          clearInterval(timer);
          setError(latest.error || 'Recipe generation failed.');
          setSubmitting(false);
        }
      } catch (err) {
        consecutiveFailures += 1;
        if (consecutiveFailures >= 4) {
          clearInterval(timer);
          setError(err.message);
          setSubmitting(false);
        }
      }
    }, 1500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [job?.job_id, job?.status]);

  const handleVideoFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setVideoFile(file);
    setUploadedVideoMeta(null);
    setVideoPreviewUrl(URL.createObjectURL(file));
    if (!recipeName) {
      setRecipeName(file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '));
    }
  };

  const handleAddQuickIngredient = () => {
    if (!quickIngName.trim()) return;
    const qty = quickIngQty.trim();
    const hasQty = Boolean(qty) && !/^needs confirmation$/i.test(qty);
    const item = {
      id: `ing_dict_${Date.now()}`,
      name: quickIngName.trim(),
      regional_name: quickIngRegional.trim() || null,
      category: 'General',
      confidence: 'high',
      confidence_score: null,
      estimated_quantity: hasQty ? qty : 'Needs confirmation',
      unit: quickIngUnit.trim() || null,
      quantity_source: hasQty ? 'user_confirmed' : 'needs_confirmation',
      visual_description: 'Entered or dictated directly by cook.',
      form: 'uncertain',
      needs_confirmation: !hasQty,
      uncertain_label: null,
      confirmed: true,
    };
    const next = [...importedIngredients, item];
    setImportedIngredients(next);
    setHasTransferredList(true);
    try {
      sessionStorage.setItem('andaaz_confirmed_ingredients', JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
    setQuickIngName('');
    setQuickIngRegional('');
    setQuickIngQty('');
    setQuickIngUnit('');
  };

  const handleRemoveIngredient = (id) => {
    const next = importedIngredients.filter((item) => item.id !== id);
    setImportedIngredients(next);
    setHasTransferredList(next.length > 0);
    try {
      sessionStorage.setItem('andaaz_confirmed_ingredients', JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
  };

  const handleAudioUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAudioFile(file);
    setAudioError('');
    setUploadingAudio(true);
    try {
      const asset = await api.uploadRecipeAudio(
        file,
        null,
        `Uploaded cooking voice recording (${language})`
      );
      setUploadedAudioAsset(asset);
    } catch (err) {
      setAudioError(err.message);
    } finally {
      setUploadingAudio(false);
    }
  };

  const handleTranscribeUploadedAudio = async () => {
    if (!uploadedAudioAsset?.asset_id) return;
    setTranscribingAudio(true);
    setAudioError('');
    try {
      const result = await api.transcribeAudioAsset(uploadedAudioAsset.asset_id, language);
      if (result.transcript_text) {
        setDictatedInstructions(result.transcript_text);
        setTranscriptSource('wispr_sdk_audio');
      }
    } catch (err) {
      setAudioError(err.message);
    } finally {
      setTranscribingAudio(false);
    }
  };

  const handleGenerateFromDictation = async () => {
    setError('');
    setGeneratedRecipe(null);
    setJob(null);

    if (!recipeName.trim()) {
      setError('Please enter a recipe name before generating.');
      return;
    }
    if (!dictatedInstructions.trim()) {
      setError('Please enter or dictate the cooking instructions first.');
      return;
    }

    setSubmitting(true);
    try {
      const doc = await api.generateRecipeFromTranscript({
        recipe_name: recipeName.trim(),
        language,
        cuisine,
        category,
        description: description.trim(),
        family_tips: familyTips.trim(),
        transcript_text: dictatedInstructions.trim(),
        source_type: transcriptSource,
        asset_id: uploadedAudioAsset?.asset_id || null,
        confirmed_ingredients: importedIngredients,
        confirmed_ingredients_provided: hasTransferredList,
      });
      setGeneratedRecipe(doc);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const startVideoProcessing = async ({ demoMode = false } = {}) => {
    setError('');
    setGeneratedRecipe(null);
    setJob(null);

    const finalName = recipeName.trim() || (demoMode ? "Dadi's Traditional Punjabi Gajar Ka Halwa" : '');
    if (!finalName) {
      setError('Please enter a recipe name before generating.');
      return;
    }

    if (!demoMode && !videoFile && !uploadedVideoMeta) {
      setError('Please enter cooking instructions above, select a video file, or try the sample dish.');
      return;
    }

    setSubmitting(true);
    try {
      let uploadResult = uploadedVideoMeta;
      if (videoFile && !uploadResult) {
        setUploadNotice('Uploading cooking video to private storage...');
        uploadResult = await api.uploadMedia(videoFile, 'video');
        setUploadedVideoMeta(uploadResult);
      }

      setUploadNotice('Starting recipe pipeline...');
      const startedJob = await api.generateRecipe({
        recipe_name: finalName,
        language,
        cuisine,
        category,
        description:
          description.trim() ||
          (demoMode
            ? 'Traditional winter Punjabi Gajar Ka Halwa prepared slowly in a kadai.'
            : ''),
        video_id: uploadResult?.media_id || null,
        video_filename: uploadResult?.filename || null,
        video_url: uploadResult?.media_url || null,
        s3_key: uploadResult?.s3_key || null,
        confirmed_ingredients: importedIngredients,
        confirmed_ingredients_provided: hasTransferredList,
        dictated_instructions: dictatedInstructions.trim() || null,
        family_tips: familyTips.trim() || null,
        use_demo_scenario: demoMode,
      });
      setUploadNotice('');
      setJob(startedJob);
    } catch (err) {
      setUploadNotice('');
      setError(err.message);
      setSubmitting(false);
    }
  };

  const handleLoadSample = () => {
    setRecipeName("Dadi's Traditional Punjabi Gajar Ka Halwa");
    setLanguage('Punjabi');
    setCuisine('Punjabi');
    setCategory('Traditional Dessert');
    setDescription('Winter carrot halwa simmered gently in milk and roasted in desi ghee.');
    startVideoProcessing({ demoMode: true });
  };

  return (
    <section className="section">
      <div className="container" style={{ display: 'grid', gap: '2.5rem' }}>
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            gap: '1.5rem',
          }}
        >
          <div className="ed-page-header" style={{ marginBottom: 0 }}>
            <Reveal as="p" className="label">Create Family Recipe</Reveal>
            <Reveal as="h1" className="h2" delay={0.08}>
              Write down a dish in <em>her own voice.</em>
            </Reveal>
            <Reveal as="p" className="lead" delay={0.14}>
              Type or dictate with Wispr Flow in Punjabi, Hindi, or English, upload an audio note or
              cooking video, and turn family intuition into numbered cooking steps.
            </Reveal>
          </div>

          <button type="button" className="btn btn--outline" onClick={handleLoadSample} disabled={submitting}>
            <Sparkles size={15} /> Try Sample: Dadi’s Gajar Ka Halwa
          </button>
        </div>

        <div className="ed-notice">
          <div className="ed-notice__title">Live Dictation with Wispr Flow on Windows</div>
          <p className="ed-help">
            Click directly into any field below (Recipe Name, Ingredients, Cooking Instructions, or Family
            Cooking Tips) and trigger Wispr Flow to dictate naturally in Punjabi, Hindi, or English.
          </p>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))',
            gap: '2rem',
            alignItems: 'start',
          }}
        >
          {/* Left column: Recipe Story & Dictation */}
          <div className="ed-panel">
            <h2 className="h3">1. Dish Details & Instructions</h2>

            <div className="ed-field">
              <label htmlFor="recipe-name">Recipe Name</label>
              <input
                id="recipe-name"
                className="ed-input"
                value={recipeName}
                onChange={(e) => setRecipeName(e.target.value)}
                placeholder="e.g. Dadi's Gajar Ka Halwa"
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '0.9rem' }}>
              <div className="ed-field">
                <label htmlFor="recipe-lang">Spoken Language</label>
                <select id="recipe-lang" className="ed-select" value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="Punjabi">Punjabi</option>
                  <option value="Hindi">Hindi</option>
                  <option value="English">English</option>
                </select>
              </div>
              <div className="ed-field">
                <label htmlFor="recipe-cuisine">Cuisine</label>
                <input
                  id="recipe-cuisine"
                  className="ed-input"
                  value={cuisine}
                  onChange={(e) => setCuisine(e.target.value)}
                  placeholder="Punjabi"
                />
              </div>
            </div>

            <div className="ed-field">
              <label htmlFor="recipe-desc">Short One-Line Introduction</label>
              <input
                id="recipe-desc"
                className="ed-input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="e.g. Slow-simmered winter carrot pudding finished with desi ghee and almonds."
              />
            </div>

            <div className="ed-field">
              <label htmlFor="dictated-instructions">Cooking Instructions (Dictate or Type)</label>
              <textarea
                id="dictated-instructions"
                className="ed-textarea"
                rows={6}
                value={dictatedInstructions}
                onChange={(e) => {
                  setDictatedInstructions(e.target.value);
                  setTranscriptSource('live_dictation');
                }}
                placeholder="Example: Gajar nu chhil ke kaddukas kar lo. Kadhai vich thoda jeha desi ghee garam karo te gajar pa ke dudh naal changi tarah paka lo..."
              />
            </div>

            <div className="ed-field">
              <label htmlFor="family-tips">Family Cooking Tips (Optional)</label>
              <textarea
                id="family-tips"
                className="ed-textarea"
                rows={3}
                value={familyTips}
                onChange={(e) => setFamilyTips(e.target.value)}
                placeholder="e.g. Keep the flame low while reducing the milk so the bottom does not catch."
              />
            </div>

            <div className="ed-actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={handleGenerateFromDictation}
                disabled={submitting}
              >
                {submitting ? <Loader2 size={16} /> : <Sparkles size={16} />}
                {submitting ? 'Preparing Recipe…' : 'Generate Recipe'}
              </button>
            </div>
          </div>

          {/* Right column: Ingredients + Media Uploads */}
          <div style={{ display: 'grid', gap: '1.75rem' }}>
            <div className="ed-panel">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                <h2 className="h3">2. Ingredients</h2>
                <Link to="/ingredients" className="ed-tag">
                  Open Photo Recognition
                </Link>
              </div>
              <p className="ed-help">
                Add key ingredients here or bring them over from Identify Ingredients. Leave quantity blank if adjusted by intuition.
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
                <input
                  className="ed-input"
                  value={quickIngName}
                  onChange={(e) => setQuickIngName(e.target.value)}
                  placeholder="Ingredient (e.g. Carrots)"
                />
                <input
                  className="ed-input"
                  value={quickIngRegional}
                  onChange={(e) => setQuickIngRegional(e.target.value)}
                  placeholder="Regional name (e.g. Gajar)"
                />
                <input
                  className="ed-input"
                  value={quickIngQty}
                  onChange={(e) => setQuickIngQty(e.target.value)}
                  placeholder="Amount (optional)"
                />
                <input
                  className="ed-input"
                  value={quickIngUnit}
                  onChange={(e) => setQuickIngUnit(e.target.value)}
                  placeholder="Unit (optional)"
                />
              </div>

              <button type="button" className="btn btn--outline" style={{ justifySelf: 'start' }} onClick={handleAddQuickIngredient}>
                <Plus size={15} /> Add Ingredient
              </button>

              {importedIngredients.length > 0 && (
                <ul style={{ display: 'grid', gap: '0.5rem', marginTop: '0.25rem' }}>
                  {importedIngredients.map((item) => (
                    <li
                      key={item.id || item.name}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '0.55rem 0.75rem',
                        borderRadius: '4px',
                        background: 'var(--white)',
                        border: '1px solid rgba(41, 39, 32, 0.1)',
                        fontSize: '0.92rem',
                      }}
                    >
                      <span>
                        <strong>{item.name}</strong>
                        {item.regional_name ? ` (${item.regional_name})` : ''}
                        {' — '}
                        <span style={{ color: 'rgba(41, 39, 32, 0.7)' }}>
                          {item.estimated_quantity && item.estimated_quantity !== 'Needs confirmation'
                            ? `${item.estimated_quantity}${item.unit ? ` ${item.unit}` : ''}`
                            : 'Quantity needs confirmation'}
                        </span>
                      </span>
                      <button
                        type="button"
                        onClick={() => handleRemoveIngredient(item.id)}
                        style={{ color: 'var(--terracotta)', padding: '0.2rem' }}
                        aria-label={`Remove ${item.name}`}
                      >
                        <Trash2 size={14} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="ed-panel">
              <h2 className="h3">3. Optional Audio or Video Recording</h2>

              <div className="ed-field">
                <label htmlFor="audio-upload">
                  <FileAudio size={14} style={{ display: 'inline', verticalAlign: '-2px', marginRight: '0.35rem' }} />
                  Upload Voice Recording (stored privately in S3 when configured)
                </label>
                <input
                  id="audio-upload"
                  type="file"
                  accept=".mp3,.wav,.m4a,.aac,.ogg,.flac,audio/*"
                  className="ed-input"
                  onChange={handleAudioUpload}
                />
                {uploadingAudio && <p className="ed-help">Uploading voice note…</p>}
                {uploadedAudioAsset && (
                  <div className="ed-notice ed-notice--success" style={{ marginTop: '0.35rem' }}>
                    <div className="ed-notice__title">
                      <Check size={15} style={{ display: 'inline', marginRight: '0.35rem' }} />
                      Saved: {uploadedAudioAsset.original_filename || audioFile?.name}
                    </div>
                    <div className="ed-actions">
                      <button
                        type="button"
                        className="btn btn--primary"
                        style={{ padding: '0.6rem 1.1rem' }}
                        onClick={handleTranscribeUploadedAudio}
                        disabled={transcribingAudio}
                      >
                        {transcribingAudio ? <Loader2 size={14} /> : <RefreshCw size={14} />}
                        {transcribingAudio ? 'Transcribing…' : 'Transcribe into Instructions'}
                      </button>
                    </div>
                  </div>
                )}
                {audioError && <p className="field-error">{audioError}</p>}
              </div>

              <div className="ed-field" style={{ paddingTop: '0.75rem', borderTop: '1px solid rgba(41, 39, 32, 0.1)' }}>
                <label htmlFor="video-upload">
                  <Film size={14} style={{ display: 'inline', verticalAlign: '-2px', marginRight: '0.35rem' }} />
                  Or Upload a Cooking Video
                </label>
                <input
                  id="video-upload"
                  type="file"
                  accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm"
                  className="ed-input"
                  onChange={handleVideoFileChange}
                />
                {videoPreviewUrl && (
                  <video
                    src={videoPreviewUrl}
                    controls
                    style={{ width: '100%', maxHeight: '14rem', borderRadius: '4px', marginTop: '0.5rem', background: '#000' }}
                  />
                )}
                {(videoFile || uploadedVideoMeta) && (
                  <div style={{ display: 'grid', gap: '0.5rem', marginTop: '0.6rem' }}>
                    <div className="ed-actions">
                      <button
                        type="button"
                        className="btn btn--primary"
                        onClick={() => startVideoProcessing({ demoMode: false })}
                        disabled={submitting}
                      >
                        <Upload size={15} />
                        {submitting ? 'Processing Video…' : 'Generate Recipe from Video'}
                      </button>
                    </div>
                    {(uploadNotice || (job && job.status !== 'completed' && job.status !== 'failed')) && (
                      <div className="ed-notice" style={{ marginTop: '0.25rem' }}>
                        <div className="ed-notice__title">
                          {uploadNotice ||
                            ((job?.stages || []).find((s) => s.status === 'in_progress')?.detail ||
                              `Processing (${job?.progress_pct ?? 0}%)…`)}
                        </div>
                        {job && (
                          <p className="ed-help" style={{ margin: 0 }}>
                            Progress: {job.progress_pct ?? 0}% — longer videos (5–7 min) can take ~1–2 minutes to transcribe.
                          </p>
                        )}
                      </div>
                    )}
                    <p className="ed-help" style={{ margin: 0 }}>
                      Your video and FFmpeg frames are saved privately (in S3 when configured). Spoken
                      audio in the video is transcribed automatically to generate steps; you can also add
                      or refine instructions on the left and link frames on the recipe page.
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {error && (
          <div className="ed-notice ed-notice--error" role="alert">
            {error}
          </div>
        )}

        {job && job.status !== 'completed' && job.status !== 'failed' && (
          <div className="ed-panel">
            <h2 className="h3">Preserving Your Family Recipe…</h2>
            <p className="ed-help">
              {(() => {
                const activeStage = (job.stages || []).find((s) => s.status === 'in_progress');
                return activeStage?.detail || `Status: ${job.status} (${job.progress_pct ?? 0}%)`;
              })()}
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.75rem' }}>
              {(job.stages || []).map((st) => (
                <div
                  key={st.key || st.label}
                  style={{
                    padding: '0.75rem 0.9rem',
                    borderRadius: '4px',
                    background: 'var(--white)',
                    borderLeft: `3px solid ${st.status === 'completed' ? 'var(--forest)' : st.status === 'in_progress' ? 'var(--terracotta)' : st.status === 'failed' ? '#a63e3e' : 'rgba(41,39,32,0.18)'}`,
                    fontSize: '0.9rem',
                  }}
                >
                  <strong>{st.label}</strong>
                </div>
              ))}
            </div>
          </div>
        )}

        {generatedRecipe && (
          <div style={{ display: 'grid', gap: '1.25rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
              <div>
                <h2 className="h2">Your Recipe Is Ready</h2>
                {(generatedRecipe.cooking_timeline || []).some((f) => Boolean(f.image_url)) && (
                  <p className="ed-help" style={{ margin: '0.25rem 0 0' }}>
                    {generatedRecipe.cooking_timeline.filter((f) => Boolean(f.image_url)).length} video frames extracted — open Standalone Recipe Page and click “Edit Recipe &amp; Link Frames” to attach frames to steps.
                  </p>
                )}
              </div>
              <Link to={`/recipes/${generatedRecipe.recipe_id}`} className="btn btn--outline">
                {((generatedRecipe.cooking_timeline || []).some((f) => Boolean(f.image_url)))
                  ? 'Open & Link Video Frames'
                  : 'Open Standalone Recipe Page'}
              </Link>
            </div>
            <RecipeViewer recipe={generatedRecipe} backTo="/library" backLabel="Back to Recipes" />
          </div>
        )}
      </div>
    </section>
  );
}
