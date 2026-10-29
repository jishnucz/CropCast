/** Toast notifications: useToast().success / error / warning / info(message). */
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from "lucide-react";

const ToastContext = createContext(null);
const ICON = { success: CheckCircle2, error: AlertCircle, warning: AlertTriangle, info: Info };

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const remove = useCallback((id) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const add = useCallback((type, message, { duration = 5000 } = {}) => {
    const id = Math.random().toString(36).slice(2);
    setItems((xs) => [...xs.slice(-3), { id, type, message }]);
    if (duration) setTimeout(() => remove(id), duration);
    return id;
  }, [remove]);
  const api = useMemo(() => ({
    success: (m, o) => add("success", m, o), error: (m, o) => add("error", m, o),
    warning: (m, o) => add("warning", m, o), info: (m, o) => add("info", m, o), dismiss: remove,
  }), [add, remove]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map(({ id, type, message }) => {
          const Icon = ICON[type] || Info;
          return (
            <div key={id} className={`toast toast-${type}`}>
              <Icon size={16} aria-hidden="true" />
              <span>{message}</span>
              <button onClick={() => remove(id)} aria-label="Dismiss"><X size={14} /></button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}

export default ToastProvider;
