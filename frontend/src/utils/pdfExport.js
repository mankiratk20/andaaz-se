import { jsPDF } from 'jspdf';
import {
  formatIngredientDisplay,
  getRecipeIntro,
  getStepIngredients,
  getStepTitle,
  getUsefulTip,
  hasPendingQuantities,
} from './recipeFormat';

export function downloadRecipeAsPdf(recipe) {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 46;
  const maxWidth = pageWidth - margin * 2;
  let y = 52;

  const ensureSpace = (needed = 40) => {
    if (y + needed > pageHeight - 46) {
      doc.addPage();
      y = 50;
    }
  };

  const writeWrapped = (text, fontSize = 10.5, style = 'normal', color = [41, 39, 32]) => {
    doc.setFont('helvetica', style);
    doc.setFontSize(fontSize);
    doc.setTextColor(...color);
    const lines = doc.splitTextToSize(String(text || ''), maxWidth);
    lines.forEach((line) => {
      ensureSpace(fontSize + 6);
      doc.text(line, margin, y);
      y += fontSize + 5;
    });
  };

  const label = recipe.is_featured
    ? 'ANDAAZ SE · FEATURED TRADITIONAL RECIPE'
    : 'ANDAAZ SE · FAMILY RECIPE';

  writeWrapped(label, 8.5, 'bold', [182, 92, 54]);
  y += 4;
  writeWrapped(recipe.recipe_name || 'Traditional Recipe', 20, 'bold', [38, 59, 43]);
  writeWrapped(
    [recipe.cuisine, recipe.category, recipe.language].filter(Boolean).join('  |  '),
    10,
    'normal',
    [108, 98, 86]
  );
  y += 6;
  writeWrapped(getRecipeIntro(recipe), 10.5, 'normal');
  y += 12;

  // Ingredients
  ensureSpace(36);
  writeWrapped('Ingredients', 14, 'bold', [182, 92, 54]);
  y += 3;
  const ingredients = recipe.ingredients || [];
  ingredients.forEach((ing) => {
    const info = formatIngredientDisplay(ing);
    const line = info.quantityText ? `• ${info.label} — ${info.quantityText}` : `• ${info.label}`;
    writeWrapped(line, 10.2);
  });
  if (hasPendingQuantities(ingredients)) {
    y += 2;
    writeWrapped(
      'Note: Where exact quantities are omitted, adjust gently to taste and pan size or confirm with the cook.',
      9.4,
      'italic',
      [108, 98, 86]
    );
  }
  y += 12;

  // Preparation Steps
  ensureSpace(40);
  writeWrapped('Preparation Steps', 14, 'bold', [182, 92, 54]);
  y += 4;
  (recipe.steps || []).forEach((step, idx) => {
    const stepNum = step.step_number || idx + 1;
    const title = getStepTitle(step);
    const ings = getStepIngredients(step);
    const tip = getUsefulTip(step, step.instruction);

    writeWrapped(`Step ${stepNum} – ${title}`, 11.2, 'bold', [38, 59, 43]);
    if (ings.length > 0) {
      writeWrapped(`Ingredients: ${ings.join(', ')}`, 9.5, 'normal', [108, 98, 86]);
    }
    writeWrapped(step.instruction, 10.2, 'normal');
    if (tip) {
      writeWrapped(`Tip: ${tip}`, 9.6, 'normal', [38, 59, 43]);
    }
    y += 6;
  });

  const safeFile = (recipe.recipe_name || 'andaaz-se-recipe')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
  doc.save(`${safeFile}.pdf`);
}
