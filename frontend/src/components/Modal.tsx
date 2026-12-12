import { useEffect, useId, useRef, type ReactNode } from "react";
import fr from "../i18n/fr.json";

type Props = { title: string; onClose: () => void; children: ReactNode };

export function Modal({ title, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const element = dialog.current;
    if (!element || element.open) return;
    element.showModal();
    element.querySelector("input")?.focus();
  }, []);

  // Closing through the element lets the browser give the focus back.
  return (
    <dialog
      ref={dialog}
      className="modal"
      aria-labelledby={titleId}
      onClose={onClose}
    >
      <div className="modal-head">
        <h2 id={titleId}>{title}</h2>
        <button
          type="button"
          className="sm"
          onClick={() => dialog.current?.close()}
        >
          {fr.modal.close}
        </button>
      </div>
      {children}
    </dialog>
  );
}
