import { useEffect } from 'react';
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom';
import Layout from './components/Layout';
import HomePage from './pages/HomePage';
import OurStoryPage from './pages/OurStoryPage';
import HowItWorksPage from './pages/HowItWorksPage';
import RecipeLibraryPage from './pages/RecipeLibraryPage';
import RecipeDetailPage from './pages/RecipeDetailPage';
import CreateRecipePage from './pages/CreateRecipePage';
import UploadRecordingPage from './pages/UploadRecordingPage';
import IdentifyIngredientsPage from './pages/IdentifyIngredientsPage';

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/story" element={<OurStoryPage />} />
          <Route path="/about" element={<OurStoryPage />} />
          <Route path="/how-it-works" element={<HowItWorksPage />} />
          <Route path="/library" element={<RecipeLibraryPage />} />
          <Route path="/recipes/featured/:slug" element={<RecipeDetailPage />} />
          <Route path="/featured/:slug" element={<RecipeDetailPage />} />
          <Route path="/recipes/:recipeId" element={<RecipeDetailPage />} />
          <Route path="/create" element={<CreateRecipePage />} />
          <Route path="/upload" element={<UploadRecordingPage />} />
          <Route path="/ingredients" element={<IdentifyIngredientsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
