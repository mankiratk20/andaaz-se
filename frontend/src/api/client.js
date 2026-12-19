const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export function resolveMediaUrl(url) {
  if (!url) return url;
  if (API_BASE && url.startsWith('/api/')) {
    return `${API_BASE}${url}`;
  }
  return url;
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      message = errData.detail || errData.message || message;
    } catch {
      // ignore non-json error
    }
    throw new Error(message);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  getHealth: () => request('/api/health'),
  getSystemStatus: () => request('/api/system/status'),
  getDashboard: () => request('/api/dashboard'),

  uploadMedia: (file, mediaType = 'video') => {
    const form = new FormData();
    form.append('file', file);
    form.append('media_type', mediaType);
    return request('/api/upload', { method: 'POST', body: form });
  },

  uploadRecipeAudio: (file, recipeId = null, description = '') => {
    const form = new FormData();
    form.append('file', file);
    form.append('media_type', 'audio');
    if (recipeId) form.append('recipe_id', recipeId);
    if (description) form.append('description', description);
    return request('/api/upload/recipe-media', { method: 'POST', body: form });
  },

  getWisprStatus: () => request('/api/transcribe/status'),
  transcribeAudioAsset: (assetId, language = 'Punjabi') =>
    request(`/api/transcribe/${encodeURIComponent(assetId)}?language=${encodeURIComponent(language)}`, {
      method: 'POST',
    }),
  getAudioTranscription: (assetId) =>
    request(`/api/transcribe/${encodeURIComponent(assetId)}`),

  analyzeIngredients: ({ file, sourceType = 'image', contextHint = '', useSampleImage = false }) => {
    const form = new FormData();
    if (file) form.append('file', file);
    form.append('source_type', sourceType);
    form.append('context_hint', contextHint);
    form.append('use_sample_image', String(useSampleImage));
    return request('/api/ingredients/analyze', { method: 'POST', body: form });
  },

  listIngredientAnalyses: () => request('/api/ingredients'),
  getIngredientAnalysis: (analysisId) => request(`/api/ingredients/${analysisId}`),
  saveManualIngredients: (payload) =>
    request('/api/ingredients/manual', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  confirmIngredients: (analysisId, payload) =>
    request(`/api/ingredients/${analysisId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  generateRecipe: (payload) =>
    request('/api/recipes/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  generateRecipeFromTranscript: (payload) =>
    request('/api/recipes/from-transcript', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  getProcessingJob: (jobId) => request(`/api/processing/${jobId}`),
  listProcessingJobs: () => request('/api/processing'),

  listRecipes: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v !== 'all') qs.set(k, v);
    });
    const query = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/recipes${query}`);
  },

  getRecipe: (recipeId) => request(`/api/recipes/${recipeId}`),
  updateRecipe: (recipeId, payload) =>
    request(`/api/recipes/${recipeId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteRecipe: (recipeId) =>
    request(`/api/recipes/${recipeId}`, { method: 'DELETE' }),

  updateTranscript: (recipeId, transcript) =>
    request(`/api/transcription/${recipeId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ transcript, recipe_id: recipeId }),
    }),

  loadDemoRecipe: () => request('/api/demo/gajar-halwa', { method: 'POST' }),
};
