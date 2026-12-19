export const NAV_LINKS = [
  { to: '/', label: 'Home' },
  { to: '/story', label: 'Our Story' },
  { to: '/how-it-works', label: 'How It Works' },
  { to: '/library', label: 'Recipes' },
  { to: '/ingredients', label: 'Ingredients' },
  { to: '/upload', label: 'Upload Recording' },
];

import { resolveMediaUrl } from './api/client';

export const HERO_POSTER = '/media/images/hero-poster.jpg';
export const HERO_CLIPS = [
  '/media/videos/hero-nature.mp4',
  '/media/videos/hero-cooking.mp4',
];

export const MARQUEE_ITEMS = [
  'Remember',
  'Record',
  'Dictate',
  'Upload',
  'Preserve',
  'Pass it down',
  'Every recipe has a story',
];

export const STEPS = [
  {
    icon: 'camera',
    title: 'Record or Dictate',
    text: 'Capture your grandmother cooking, or dictate her spoken steps naturally in Punjabi, Hindi, or English.',
  },
  {
    icon: 'upload',
    title: 'Upload & Review',
    text: 'Upload cooking audio or video securely, or confirm ingredients from a kitchen photo.',
  },
  {
    icon: 'book',
    title: 'Preserve Forever',
    text: 'Turn her lived wisdom into clear, numbered cooking steps your family can cook and keep as a PDF.',
  },
];

export const DISH_IMAGERY = [
  {
    keywords: ['chole', 'chana', 'chickpea'],
    image: '/media/images/recipe-punjabi-chole.jpg',
    tone: 'terracotta',
  },
  {
    keywords: ['saag', 'sarson', 'spinach', 'greens', 'साग'],
    image: '/media/images/recipe-sarson-da-saag.jpg',
    tone: 'forest',
  },
  {
    keywords: ['rajma', 'kidney', 'chawal'],
    image: '/media/images/recipe-rajma-chawal.jpg',
    tone: 'terracotta',
  },
  {
    keywords: ['ladoo', 'laddu', 'besan', 'sweet', 'mithai'],
    image: '/media/images/recipe-besan-ladoo.jpg',
    tone: 'gold',
  },
  {
    keywords: ['gajar', 'halwa', 'carrot'],
    image: '/media/images/recipe-gajar-ka-halwa.jpg',
    tone: 'terracotta',
  },
];

export function resolveRecipeCover(recipe, fallbackIndex = 0) {
  if (recipe?.thumbnail_url) {
    return resolveMediaUrl(recipe.thumbnail_url);
  }
  const haystack = `${recipe?.recipe_name || ''} ${recipe?.category || ''} ${recipe?.cuisine || ''}`.toLowerCase();
  const matched = DISH_IMAGERY.find((entry) =>
    entry.keywords.some((kw) => haystack.includes(kw))
  );
  if (matched) {
    return matched.image;
  }
  if (!recipe?.is_featured) {
    return HERO_POSTER;
  }
  return DISH_IMAGERY[fallbackIndex % DISH_IMAGERY.length].image;
}

export function resolveRecipeTone(recipe, fallbackIndex = 0) {
  if (recipe?.thumbnail_url) {
    return 'terracotta';
  }
  const haystack = `${recipe?.recipe_name || ''} ${recipe?.category || ''} ${recipe?.cuisine || ''}`.toLowerCase();
  const matched = DISH_IMAGERY.find((entry) =>
    entry.keywords.some((kw) => haystack.includes(kw))
  );
  return matched ? matched.tone : DISH_IMAGERY[fallbackIndex % DISH_IMAGERY.length].tone;
}

export const ILLUSTRATIVE_DISHES = [
  {
    name: 'Gajar Ka Halwa',
    region: 'North India · Winter',
    line: 'Slow-cooked carrot, milk, sugar and desi ghee.',
    image: '/media/images/recipe-gajar-ka-halwa.jpg',
    tone: 'terracotta',
  },
  {
    name: 'Sarson Ka Saag',
    region: 'Punjab · Winter',
    line: 'Mustard greens, simmered low and long.',
    image: '/media/images/recipe-sarson-ka-saag.jpg',
    tone: 'forest',
  },
  {
    name: 'Makki Di Roti',
    region: 'Punjab · Winter',
    line: 'Cornmeal flatbread, pressed by hand.',
    image: '/media/images/recipe-makki-di-roti.jpg',
    tone: 'gold',
  },
  {
    name: 'Kheer',
    region: 'Across India',
    line: 'Rice, milk and cardamom, patiently reduced.',
    image: '/media/images/recipe-kheer.jpg',
    tone: 'charcoal',
  },
];
