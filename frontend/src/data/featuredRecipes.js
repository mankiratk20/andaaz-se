/**
 * Curated Built-in Traditional Recipes ("Recipes Worth Remembering").
 * Kept strictly in the frontend so they never mix with user-created backend records
 * and are clearly presented as built-in traditional dishes rather than personal grandmother recordings.
 */

export const FEATURED_RECIPES = [
  {
    recipe_id: 'featured-punjabi-chole',
    slug: 'punjabi-chole',
    is_featured: true,
    is_demo: false,
    recipe_name: 'Punjabi Chole',
    language: 'Punjabi',
    cuisine: 'Punjabi',
    category: 'Punjabi Main Course',
    description: 'Slow-cooked chickpeas in a rich, aromatic Punjabi masala.',
    thumbnail_url: '/media/images/recipe-punjabi-chole.jpg',
    tone: 'terracotta',
    ingredients: [
      { id: 'fc-1', name: 'Kabuli Chana (White chickpeas), soaked overnight', estimated_quantity: '1.5', unit: 'cups', needs_confirmation: false },
      { id: 'fc-2', name: 'Black tea bag or roasted amla pieces (for rich dark colour)', estimated_quantity: '1', unit: 'tea bag', needs_confirmation: false },
      { id: 'fc-3', name: 'Onions, finely chopped or grated', estimated_quantity: '2', unit: 'medium', needs_confirmation: false },
      { id: 'fc-4', name: 'Tomatoes, pureed', estimated_quantity: '3', unit: 'medium', needs_confirmation: false },
      { id: 'fc-5', name: 'Ginger and garlic paste (plus ginger juliennes for garnish)', estimated_quantity: '1.5', unit: 'tbsp', needs_confirmation: false },
      { id: 'fc-6', name: 'Oil or ghee', estimated_quantity: '3', unit: 'tbsp', needs_confirmation: false },
      { id: 'fc-7', name: 'Whole spices (bay leaf, black cardamom, cloves, cumin seeds)', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fc-8', name: 'Ground spices (coriander powder, red chilli, turmeric, chole masala, amchur)', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fc-9', name: 'Salt', estimated_quantity: '', unit: '', needs_confirmation: true },
    ],
    steps: [
      {
        step_number: 1,
        cooking_stage: 'Soak & Boil the Chickpeas',
        ingredients_used: ['Kabuli Chana', 'Black tea bag', 'Whole spices', 'Salt'],
        instruction: 'Drain the soaked chickpeas and pressure-cook them with fresh water, a pinch of salt, whole spices, and a tied tea bag until soft enough to mash gently between your fingers.',
        cooking_tip: 'Save the dark chickpea cooking liquid; using it in the gravy gives authentic body and depth.',
      },
      {
        step_number: 2,
        cooking_stage: 'Brown the Onion Masala',
        ingredients_used: ['Oil or ghee', 'Onions', 'Ginger and garlic paste'],
        instruction: 'Heat oil or ghee in a heavy kadai, splutter cumin seeds, and saute onions slowly until golden-brown. Stir in ginger-garlic paste until the raw aroma disappears.',
        cooking_tip: 'Take your time browning the onions evenly—this builds the signature nutty Punjabi base.',
      },
      {
        step_number: 3,
        cooking_stage: 'Cook Tomatoes & Spices',
        ingredients_used: ['Tomatoes', 'Ground spices'],
        instruction: 'Add tomato puree along with coriander powder, turmeric, red chilli, and chole masala. Cook over medium-low heat until the masala thickens and leaves subtle sheen along the pan edges.',
      },
      {
        step_number: 4,
        cooking_stage: 'Simmer & Finish',
        ingredients_used: ['Boiled chickpeas', 'Chickpea stock', 'Amchur', 'Ginger juliennes'],
        instruction: 'Fold in the boiled chickpeas with some of their warm cooking broth, gently mashing a spoonful against the side of the pan. Simmer 12–15 minutes, finish with amchur and fresh ginger strips, and serve hot.',
      },
    ],
  },
  {
    recipe_id: 'featured-sarson-da-saag',
    slug: 'sarson-da-saag',
    is_featured: true,
    is_demo: false,
    recipe_name: 'Sarson Da Saag',
    language: 'Punjabi',
    cuisine: 'Punjabi',
    category: 'Traditional Punjabi',
    description: 'A comforting winter preparation made with mustard greens and other leafy vegetables.',
    thumbnail_url: '/media/images/recipe-sarson-da-saag.jpg',
    tone: 'forest',
    ingredients: [
      { id: 'fs-1', name: 'Mustard greens (Sarson), washed and roughly chopped', estimated_quantity: '500', unit: 'g', needs_confirmation: false },
      { id: 'fs-2', name: 'Spinach (Palak), washed and chopped', estimated_quantity: '250', unit: 'g', needs_confirmation: false },
      { id: 'fs-3', name: 'Bathua leaves (Chenopodium), optional winter green', estimated_quantity: '150', unit: 'g', needs_confirmation: false },
      { id: 'fs-4', name: 'Ginger, garlic, and green chillies', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fs-5', name: 'Maize flour (Makki ka atta)', estimated_quantity: '2.5', unit: 'tbsp', needs_confirmation: false },
      { id: 'fs-6', name: 'Desi ghee and chopped onion for tadka', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fs-7', name: 'Salt', estimated_quantity: '', unit: '', needs_confirmation: true },
    ],
    steps: [
      {
        step_number: 1,
        cooking_stage: 'Clean & Simmer the Greens',
        ingredients_used: ['Mustard greens', 'Spinach', 'Bathua leaves', 'Ginger', 'Garlic', 'Green chillies'],
        instruction: 'Wash all greens thoroughly in two changes of water to remove grit. Simmer slowly with sliced ginger, garlic, green chillies, and salt until the stems turn completely tender.',
        cooking_tip: 'Blending spinach and bathua with mustard greens softens the peppery sharpness of sarson naturally.',
      },
      {
        step_number: 2,
        cooking_stage: 'Mash & Thicken with Maize Flour',
        ingredients_used: ['Cooked greens', 'Maize flour (Makki ka atta)'],
        instruction: 'Mash or coarsely blend the tender greens while warm, keeping a gentle rustic texture rather than a thin puree. Sprinkle in maize flour gradually while stirring over low heat so no lumps form.',
      },
      {
        step_number: 3,
        cooking_stage: 'Slow Cook the Saag',
        ingredients_used: ['Saag base'],
        instruction: 'Simmer the thickened greens gently for 15–20 minutes, stirring periodically from the bottom until the maize flour cooks completely and the greens taste mellow and velvety.',
      },
      {
        step_number: 4,
        cooking_stage: 'Prepare the Ghee Tadka & Serve',
        ingredients_used: ['Desi ghee', 'Chopped onion', 'Ginger', 'Garlic'],
        instruction: 'Warm desi ghee in a small pan, saute finely chopped onion, garlic, and ginger until golden, and fold it over the hot saag. Serve warm with makki di roti and a small pat of white butter.',
      },
    ],
  },
  {
    recipe_id: 'featured-rajma-chawal',
    slug: 'rajma-chawal',
    is_featured: true,
    is_demo: false,
    recipe_name: 'Rajma Chawal',
    language: 'Hindi',
    cuisine: 'North Indian',
    category: 'North Indian Comfort Food',
    description: 'Red kidney beans simmered in a flavourful gravy, traditionally served with rice.',
    thumbnail_url: '/media/images/recipe-rajma-chawal.jpg',
    tone: 'terracotta',
    ingredients: [
      { id: 'fr-1', name: 'Red kidney beans (Rajma), soaked overnight', estimated_quantity: '1', unit: 'cup', needs_confirmation: false },
      { id: 'fr-2', name: 'Basmati rice, rinsed and soaked 20 minutes', estimated_quantity: '1.5', unit: 'cups', needs_confirmation: false },
      { id: 'fr-3', name: 'Onions, finely chopped or pureed', estimated_quantity: '2', unit: 'medium', needs_confirmation: false },
      { id: 'fr-4', name: 'Tomatoes, pureed', estimated_quantity: '3', unit: 'medium', needs_confirmation: false },
      { id: 'fr-5', name: 'Ginger and garlic paste', estimated_quantity: '1', unit: 'tbsp', needs_confirmation: false },
      { id: 'fr-6', name: 'Ghee or oil and cumin seeds', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fr-7', name: 'Spices (turmeric, Kashmiri red chilli, coriander powder, garam masala)', estimated_quantity: '', unit: '', needs_confirmation: true },
      { id: 'fr-8', name: 'Salt and fresh coriander leaves', estimated_quantity: '', unit: '', needs_confirmation: true },
    ],
    steps: [
      {
        step_number: 1,
        cooking_stage: 'Boil the Soaked Rajma',
        ingredients_used: ['Red kidney beans (Rajma)', 'Salt'],
        instruction: 'Drain soaked kidney beans, add fresh water and salt, and pressure-cook until plump and creamy inside while still holding their shape.',
        cooking_tip: 'Do not discard the bean broth; simmering the finished gravy in it blends starch and flavour together.',
      },
      {
        step_number: 2,
        cooking_stage: 'Saute Onion, Ginger & Garlic',
        ingredients_used: ['Ghee or oil', 'Cumin seeds', 'Onions', 'Ginger and garlic paste'],
        instruction: 'Warm ghee or oil, crackle cumin seeds, and cook chopped onions until deeply golden. Add ginger-garlic paste and saute for another minute.',
      },
      {
        step_number: 3,
        cooking_stage: 'Build & Simmer the Gravy',
        ingredients_used: ['Tomatoes', 'Spices', 'Boiled rajma'],
        instruction: 'Cook pureed tomatoes with turmeric, chilli, and coriander powder until rich and thick. Fold in the boiled rajma and broth, gently crushing a few beans, and simmer 15 minutes until glossy.',
      },
      {
        step_number: 4,
        cooking_stage: 'Steam the Rice & Serve Together',
        ingredients_used: ['Basmati rice', 'Garam masala', 'Fresh coriander leaves'],
        instruction: 'Steam the soaked basmati rice until fluffy and separate-grained. Sprinkle garam masala and fresh coriander over the rajma, and serve piping hot alongside the rice.',
      },
    ],
  },
  {
    recipe_id: 'featured-besan-ladoo',
    slug: 'besan-ladoo',
    is_featured: true,
    is_demo: false,
    recipe_name: 'Besan Ladoo',
    language: 'Hindi',
    cuisine: 'North Indian',
    category: 'Traditional Indian Sweet',
    description: 'Golden gram-flour sweets prepared with ghee, sugar and aromatic cardamom.',
    thumbnail_url: '/media/images/recipe-besan-ladoo.jpg',
    tone: 'gold',
    ingredients: [
      { id: 'fb-1', name: 'Coarse or fine gram flour (Besan)', estimated_quantity: '2', unit: 'cups', needs_confirmation: false },
      { id: 'fb-2', name: 'Desi ghee', estimated_quantity: '0.5', unit: 'cup', needs_confirmation: true },
      { id: 'fb-3', name: 'Boora or powdered sugar (adjust to taste)', estimated_quantity: '0.75', unit: 'cup', needs_confirmation: true },
      { id: 'fb-4', name: 'Green cardamom powder (Elaichi)', estimated_quantity: '0.5', unit: 'tsp', needs_confirmation: false },
      { id: 'fb-5', name: 'Chopped almonds, cashews, or pistachios', estimated_quantity: '', unit: '', needs_confirmation: true },
    ],
    steps: [
      {
        step_number: 1,
        cooking_stage: 'Warm Ghee & Start Roasting Besan',
        ingredients_used: ['Desi ghee', 'Gram flour (Besan)'],
        instruction: 'Melt desi ghee in a heavy-bottomed kadai over low flame, add sieved besan, and stir continuously so all lumps dissolve smoothly into the warm fat.',
        cooking_tip: 'Keep the flame strictly low throughout roasting; high heat browns the outside before the raw flavour leaves.',
      },
      {
        step_number: 2,
        cooking_stage: 'Slow Roast Until Nutty & Golden',
        ingredients_used: ['Besan mixture'],
        instruction: 'Continue stirring steadily until the mixture loosens slightly, releases ghee around the edges, turns deep golden, and fills the kitchen with a roasted nutty fragrance.',
      },
      {
        step_number: 3,
        cooking_stage: 'Cool Slightly & Fold in Cardamom & Sugar',
        ingredients_used: ['Roasted besan', 'Green cardamom powder', 'Boora or powdered sugar', 'Nuts'],
        instruction: 'Transfer to a wide bowl and allow it to cool until pleasantly warm (never hot, or sugar will melt into syrup). Mix in cardamom powder, chopped nuts, and powdered sugar until evenly combined.',
      },
      {
        step_number: 4,
        cooking_stage: 'Shape into Ladoos',
        ingredients_used: ['Spiced besan mix'],
        instruction: 'Take small portions into clean palms and roll firmly between your hands into smooth round ladoos. Let them rest until completely firm before storing in an airtight jar.',
      },
    ],
  },
];

export function findFeaturedRecipe(idOrSlug) {
  if (!idOrSlug) return null;
  return (
    FEATURED_RECIPES.find(
      (r) => r.slug === idOrSlug || r.recipe_id === idOrSlug
    ) || null
  );
}
