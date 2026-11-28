//-----------------------------------------------------------------------
// <copyright company="Microsoft Corporation">
//        Copyright (c) Microsoft Corporation.  All rights reserved.
//        Licensed under the MIT license. See LICENSE file in the project root for full license information.
// </copyright>
//-----------------------------------------------------------------------

import { useThemeContext } from "./hooks/theme.context";
import { useAuth } from "./hooks/auth.context";
import { LiquidityWorkbench } from "./components/liquidity-workbench";
import { getRayfinClient } from "./lib/rayfin-client";

// Replace the starter content early with a simple app shell.
// Mount validated visuals in batches as they become ready.
// Then remove this import, EmptyStatePreview.tsx, and empty-state-preview-world-map.png.
function App() {
    const { toggleTheme, isDark } = useThemeContext();
    const {session}=useAuth();
    return <main className="min-h-screen bg-background text-foreground p-6">
        <div className="max-w-7xl mx-auto space-y-6">
            <header className="flex flex-wrap justify-between gap-4 border-b border-border pb-6">
                <div><p className="text-brand-foreground font-semibold">ALTIA · Analítica corporativa</p>
                    <h1 className="font-page-title text-page-title text-emphasis-foreground">Escenarios de liquidez</h1>
                    <p className="font-page-subtitle text-page-subtitle text-muted-foreground">Sensibilidades sobre la ejecución verificada de Snowflake</p></div>
                <div className="flex gap-3 items-center"><button type="button" className="border border-border rounded-lg px-4 py-2" onClick={toggleTheme}>{isDark ? 'Tema claro' : 'Tema oscuro'}</button><button className="border border-border rounded-lg px-4 py-2" onClick={()=>void getRayfinClient().auth.signOut()}>Cerrar sesión</button></div>
            </header>
            {session?.user?.id&&<LiquidityWorkbench key={session.user.id} subject={session.user.id}/>}
            <p className="text-300 text-muted-foreground">Datos sintéticos. Sensibilidad aritmética; no cálculo regulatorio.</p>
        </div>
    </main>;
}

export default App;
