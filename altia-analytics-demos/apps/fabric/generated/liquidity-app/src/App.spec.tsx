//-----------------------------------------------------------------------
// <copyright company="Microsoft Corporation">
//        Copyright (c) Microsoft Corporation.  All rights reserved.
//        Licensed under the MIT license. See LICENSE file in the project root for full license information.
// </copyright>
//-----------------------------------------------------------------------

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "@/App";

vi.mock("./hooks/theme.context", () => ({
    useThemeContext: () => ({ isDark: false, toggleTheme: vi.fn() }),
}));
vi.mock("./hooks/auth.context", () => ({
    useAuth: () => ({ session: null }),
}));
vi.mock("./components/liquidity-workbench", () => ({
    LiquidityWorkbench: () => <div>Workbench autenticado</div>,
}));
vi.mock("./lib/rayfin-client", () => ({ getRayfinClient: vi.fn() }));

describe("App", () => {
    it("renders without throwing", () => {
        expect(() => render(<App />)).not.toThrow();
    });

    it("does not mount authenticated data without a session", () => {
        render(<App />);
        expect(screen.getByRole("heading", { name: "Escenarios de liquidez" })).toBeInTheDocument();
        expect(screen.queryByText("Workbench autenticado")).not.toBeInTheDocument();
    });
});
