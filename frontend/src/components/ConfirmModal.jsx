import Button from "./Button.jsx";
import Modal from "./Modal.jsx";

export default function ConfirmModal({
  isOpen,
  title,
  children,
  error = null,
  cancelLabel = "Cancel",
  confirmLabel = "Confirm",
  pendingLabel = "Working...",
  confirmVariant = "danger",
  isPending = false,
  onConfirm,
  onClose,
}) {
  return (
    <Modal isOpen={isOpen} title={title} onClose={onClose}>
      <div className="space-y-4">
        <div className="text-sm text-slate-600 dark:text-slate-300">{children}</div>
        {error ? (
          <p
            role="alert"
            className="text-sm font-medium text-rose-600 dark:text-rose-400"
          >
            {error}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose} disabled={isPending}>
            {cancelLabel}
          </Button>
          <Button variant={confirmVariant} onClick={onConfirm} disabled={isPending}>
            {isPending ? pendingLabel : confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
