import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App.jsx";

describe("App shell", () => {
  it("shows the application heading", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { name: /event ticket booking/i }),
    ).toBeInTheDocument();
  });
});
