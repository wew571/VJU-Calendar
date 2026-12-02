import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginScreen from "@/presentation/LoginScreen";

vi.mock("@/components/layout/theme-switcher", () => ({
  ThemeSwitcher: () => null,
}));

describe("LoginScreen", () => {
  it("submits credentials and reports authentication errors", async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn().mockRejectedValue(new Error("Tên đăng nhập hoặc mật khẩu không đúng."));
    render(<LoginScreen onLogin={onLogin} />);

    await user.type(screen.getByLabelText("Tên đăng nhập"), "staff");
    await user.type(screen.getByLabelText("Mật khẩu"), "long-test-password");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(onLogin).toHaveBeenCalledWith({
      username: "staff",
      password: "long-test-password",
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tên đăng nhập hoặc mật khẩu không đúng.",
    );
  });
});
