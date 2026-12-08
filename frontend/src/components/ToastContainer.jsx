import { useOrbit } from '../context/useOrbit'

export default function ToastContainer() {
  const { toasts, dismissToast } = useOrbit()

  if (!toasts.length) return null

  return (
    <div className="toast-container" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast-item ${toast.variant}`}>
          <i
            className={
              toast.variant === 'error'
                ? 'fa-solid fa-circle-exclamation'
                : toast.variant === 'info'
                  ? 'fa-solid fa-circle-info'
                  : 'fa-solid fa-circle-check'
            }
          ></i>
          <span>{toast.message}</span>
          <button
            type="button"
            className="toast-close-btn"
            aria-label="Dismiss notification"
            onClick={() => dismissToast(toast.id)}
          >
            <i className="fa-solid fa-xmark"></i>
          </button>
        </div>
      ))}
    </div>
  )
}
