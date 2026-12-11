import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import Modal from "./Modal.jsx";

function ModalHarness({ onClose }) {
  const [open, setOpen] = useState(true);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Open
      </button>
      <Modal
        isOpen={open}
        title="Book Tickets"
        onClose={() => {
          setOpen(false);
          onClose();
        }}
      >
        <input aria-label="Ticket quantity" />
        <button type="button">Confirm</button>
      </Modal>
    </div>
  );
}

describe("Modal accessibility (TC-F09)", () => {
  it("traps Tab focus inside the dialog and closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();

    render(<ModalHarness onClose={onClose} />);

    const dialog = screen.getByRole("dialog", { name: /book tickets/i });
    expect(dialog).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: /close dialog/i });
    const input = screen.getByLabelText(/ticket quantity/i);
    const confirmBtn = screen.getByRole("button", { name: /confirm/i });

    closeBtn.focus();
    await user.tab();
    expect(input).toHaveFocus();

    await user.tab();
    expect(confirmBtn).toHaveFocus();

    await user.tab();
    expect(closeBtn).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
