/**
 * Toasts live outside every dialog and side panel. A modal Radix dialog turns off pointer events
 * on the rest of the page, so the toaster opts back in (see components/ui/sonner.tsx), and this
 * guard stops a click on a toast from counting as "clicked outside" and closing the dialog.
 */
type OutsideEvent = { target: EventTarget | null; preventDefault: () => void };

export function keepOpenForToasts<E extends OutsideEvent>(handler?: (e: E) => void) {
  return (e: E) => {
    if (e.target instanceof Element && e.target.closest("[data-sonner-toaster]")) {
      e.preventDefault();
      return;
    }
    handler?.(e);
  };
}
