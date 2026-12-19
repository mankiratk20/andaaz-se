/**
 * Shared formatting helpers for RecipeViewer and PDF export.
 * Displays quantities only when available and avoids repetitive warnings or AI filler.
 */

import { resolveMediaUrl } from '../api/client';

export function formatIngredientDisplay(ing) {
  const name = (ing?.name || '').trim();
  const regional =
    ing?.regional_name && ing.regional_name.trim().toLowerCase() !== name.toLowerCase()
      ? ing.regional_name.trim()
      : '';

  const rawQty = (ing?.estimated_quantity ?? '').toString().trim();
  const unit = (ing?.unit ?? '').toString().trim();
  const hasQty =
    rawQty.length > 0 &&
    !/^(needs confirmation|unknown|none|null|n\/a|unspecified)$/i.test(rawQty);

  const quantityText = hasQty ? (unit ? `${rawQty} ${unit}` : rawQty) : '';
  const needsConfirmation = !hasQty || Boolean(ing?.needs_confirmation);

  return {
    name,
    regional,
    label: regional ? `${name} (${regional})` : name,
    quantityText,
    needsConfirmation,
  };
}

export function hasPendingQuantities(ingredients = []) {
  return ingredients.some((ing) => formatIngredientDisplay(ing).needsConfirmation);
}

export function getStepTitle(step) {
  const stage = (step?.cooking_stage || '').trim();
  const generic = !stage || /^(cooking step|step|preparation step|general|stage unassigned)$/i.test(stage);

  if (!generic) {
    return stage.replace(/\s*\/\s*/g, ' & ');
  }

  const text = (step?.instruction || '').trim().split(/[.!?]/)[0] || '';
  const words = text.split(/\s+/).filter(Boolean).slice(0, 5);
  return words.length > 0 ? words.join(' ') : `Step ${step?.step_number || ''}`.trim();
}

export function getStepIngredients(step) {
  const rawList = Array.isArray(step?.ingredients_used) && step.ingredients_used.length > 0
    ? step.ingredients_used
    : step?.ingredient_used
      ? [step.ingredient_used]
      : [];

  const tokens = rawList
    .flatMap((entry) => String(entry || '').split(','))
    .map((item) => item.trim())
    .filter(Boolean);

  return Array.from(new Set(tokens));
}

export function getUsefulTip(step, instructionText = '') {
  const tip = (step?.cooking_tip || '').trim();
  if (!tip) return '';
  const lower = tip.toLowerCase();
  if (
    lower === (instructionText || '').trim().toLowerCase() ||
    lower.startsWith('visual frame') ||
    lower.startsWith('duration cannot') ||
    lower.startsWith('no video') ||
    lower.includes('sample/demo') ||
    lower.includes('follow the visual texture and aroma cues in the pan')
  ) {
    return '';
  }
  return tip;
}

export function getRealStepImage(step) {
  if (step?.visual_source === 'video_frame' && step?.visual_reference_url) {
    return resolveMediaUrl(step.visual_reference_url);
  }
  return null;
}

export function getRecipeIntro(recipe) {
  const desc = (recipe?.description || '').trim();
  if (desc) {
    const firstSentence = desc.split(/(?<=[.!?])\s+/)[0];
    return firstSentence || desc;
  }
  const bits = [recipe?.language, recipe?.cuisine, recipe?.category].filter(Boolean);
  return bits.length > 0
    ? `A traditional ${bits.join(' · ')} recipe.`
    : 'A traditional dish presented in clear cooking steps.';
}
