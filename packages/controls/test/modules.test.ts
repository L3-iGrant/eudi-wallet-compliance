import { describe, it, expect } from 'vitest';
import { loadModules } from '../src/index';

describe('module metadata', () => {
  it('loads 8 modules from the bundled data/modules.yaml', async () => {
    const modules = await loadModules();
    expect(modules).toHaveLength(8);
  });

  it('ships the eaa-conformance and cb-ades modules', async () => {
    const modules = await loadModules();
    const shipped = modules.filter((m) => m.status === 'shipped');
    expect(shipped.map((m) => m.id)).toEqual(['eaa-conformance', 'cb-ades']);
  });

  it('every module has at least one spec_source', async () => {
    const modules = await loadModules();
    for (const m of modules) {
      expect(m.spec_sources.length, `module ${m.id} has no spec_sources`).toBeGreaterThan(0);
    }
  });
});
