import { createContext, useContext, useEffect, useState } from "react";
import { LANGUAGES, TRANSLATIONS } from "../translations/i18n";

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    try {
      const saved = localStorage.getItem("arogya_ui_lang");
      return saved && TRANSLATIONS[saved] ? saved : "en";
    } catch {
      return "en";
    }
  });

  const meta = LANGUAGES.find((l) => l.code === lang) || LANGUAGES[0];

  useEffect(() => {
    document.documentElement.lang = meta.code;
  }, [meta.code]);

  const setLang = (code) => {
    if (!TRANSLATIONS[code]) return;
    setLangState(code);
    try {
      localStorage.setItem("arogya_ui_lang", code);
    } catch {
      /* ignore */
    }
  };

  const t = (key) => TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || key;

  return (
    <LanguageContext.Provider
      value={{
        lang,
        setLang,
        t,
        dir: meta.dir || "ltr",
        speechCode: meta.speech,
        languages: LANGUAGES,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}
