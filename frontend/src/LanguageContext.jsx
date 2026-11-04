import { createContext, useContext, useEffect, useState } from "react";
import { translate, LOCALE, SPEECH_LANG, placeName } from "./i18n";

const LanguageContext = createContext(null);

function initial() {
  try { return localStorage.getItem("cc_lang") || "en"; } catch { return "en"; }
}

export const LanguageProvider = ({ children }) => {
  const [language, setLang] = useState(initial);
  useEffect(() => { document.documentElement.lang = language; }, [language]); // fonts and screen readers follow it
  const setLanguage = (l) => {
    setLang(l);
    document.documentElement.lang = l;
    try { localStorage.setItem("cc_lang", l); } catch { /* storage unavailable; keep for this session */ }
  };
  const t = (key, vars) => translate(language, key, vars);
  const place = (name) => placeName(name, language);
  return (
    <LanguageContext.Provider value={{ language, setLanguage, t, place, locale: LOCALE[language], speechLang: SPEECH_LANG[language] }}>
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = () => {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used within a LanguageProvider");
  return context;
};
