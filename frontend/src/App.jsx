import { useState, useEffect } from "react";
import Dashboard from "./pages/Dashboard";
import LandingPage from "./pages/LandingPage";
import SplashScreenAgriFlyer from "./components/SplashScreenAgriFlyer";
import Auth from "./components/Auth";

function App() {
  // splash once per browser session, not on every reload
  const [showSplash, setShowSplash] = useState(() => { try { return !sessionStorage.getItem("cc_splash"); } catch { return true; } });
  const [showLanding, setShowLanding] = useState(true);
  const [showAuth, setShowAuth] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  // farmers can use the forecast without an account; the profile lives on the device either way
  const [guest, setGuest] = useState(() => { try { return localStorage.getItem("cc_guest") === "1"; } catch { return false; } });
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  // Check for existing authentication on mount
  useEffect(() => {
    const token = localStorage.getItem("palakkad_token");
    const savedUser = localStorage.getItem("palakkad_user");
    
    if (token && savedUser) {
      try {
        setUser(JSON.parse(savedUser));
        setIsAuthenticated(true);
        setShowLanding(false); // Skip landing if already authenticated
      } catch (e) {
        // Invalid stored data, clear it
        localStorage.removeItem("palakkad_token");
        localStorage.removeItem("palakkad_user");
      }
    }
    if (guest) setShowLanding(false);
    setIsLoading(false);
  }, [guest]);

  const handleOpen = () => {
    try { localStorage.setItem("cc_guest", "1"); } catch { /* storage blocked; guest for this session */ }
    setGuest(true);
    setShowLanding(false);
  };

  const handleGetStarted = () => {
    setShowLanding(false);
    setShowAuth(true);
  };

  const handleLogin = (userData, token) => {
    localStorage.setItem("palakkad_token", token);
    localStorage.setItem("palakkad_user", JSON.stringify(userData));
    setUser(userData);
    setIsAuthenticated(true);
    setShowAuth(false);
  };

  const handleLogout = () => {
    localStorage.removeItem("palakkad_token");
    localStorage.removeItem("palakkad_user");
    localStorage.removeItem("cc_guest");
    // a shared phone: the next person must not see this farmer's chats, profile (name, phone) or field
    ["cc_chat", "cc_profile", "cc_field", "cc_last_forecast", "cc_page", "cc_diary"].forEach((k) => localStorage.removeItem(k));
    setUser(null);
    setIsAuthenticated(false);
    setGuest(false);
    setShowLanding(true); // Show landing page again after logout
    setShowAuth(false);
  };

  // Show nothing while checking auth
  if (isLoading) {
    return null;
  }

  return (
    <>
      {/* Splash Screen - shown first */}
      {showSplash && <SplashScreenAgriFlyer onComplete={() => { try { sessionStorage.setItem("cc_splash", "1"); } catch { /* ignore */ } setShowSplash(false); }} />}
      
      {/* Landing Page - shown after splash for non-authenticated users */}
      {!showSplash && !isAuthenticated && !guest && showLanding && (
        <LandingPage onGetStarted={handleGetStarted} onOpen={handleOpen} />
      )}
      
      {/* Auth - shown when user clicks Get Started */}
      {!showSplash && !isAuthenticated && !guest && showAuth && (
        <Auth onLogin={handleLogin} onBack={() => { setShowAuth(false); setShowLanding(true); }} />
      )}
      
      {/* Dashboard - shown after successful login */}
      {!showSplash && (isAuthenticated || guest) && (
        <Dashboard user={user} onLogout={handleLogout} />
      )}
    </>
  );
}

export default App;
