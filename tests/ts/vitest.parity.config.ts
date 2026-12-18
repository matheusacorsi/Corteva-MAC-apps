import { defineConfig } from 'vitest/config';

// Gera as fixtures de paridade TS → Python: npx vitest run --config streamlit_app/tests/ts/vitest.parity.config.ts
export default defineConfig({ test: { environment: 'node', include: ['streamlit_app/tests/ts/*.test.ts'], root: '.' } });
