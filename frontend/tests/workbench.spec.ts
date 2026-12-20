import { test, expect } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';

test('workbench loads model controls and produces a thermal field', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Model explorer' })).toBeVisible();
  await page.getByLabel('Example model').selectOption({ label: 'Thermal slab' });
  await page.getByRole('button', { name: 'Generate mesh', exact: true }).click();
  await expect(page.getByTestId('mesh-summary')).toContainText('cells');
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await expect(page.getByTestId('field-range')).not.toHaveText('—');
  await page.getByLabel('View mode').selectOption('mesh');
  await expect(page.getByTestId('mesh-side-left')).toBeVisible();
  await page.getByLabel('View mode').selectOption('contour');
  await page.getByLabel('Probe x (m)').fill('0.5');
  await page.getByLabel('Probe y (m)').fill('0.5');
  await page.getByRole('button', { name: 'Sample field', exact: true }).click();
  await expect(page.getByTestId('probe-value')).toHaveText(/^-?[\d.]/);
  await expect(page.getByTestId('profile-chart')).toBeVisible();
  await mkdir('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/uemw-thermal-desktop.png', fullPage: true });
});

for (const physics of ['electrostatics', 'fluids', 'structural', 'coupled']) {
  test(`${physics} example solves and exposes numerical results`, async ({ page }) => {
    await page.goto('/');
    await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
    const option = await page.getByLabel('Example model').locator(`option[data-physics="${physics}"]`).first().getAttribute('value');
    expect(option).toBeTruthy();
    await page.getByLabel('Example model').selectOption(option!);
    await page.getByRole('button', { name: 'Generate mesh', exact: true }).click();
    await expect(page.getByTestId('mesh-summary')).toContainText('nodes');
    await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
    await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
    await expect(page.getByTestId('field-range')).not.toHaveText('—');
    await expect(page.getByLabel('Result field').locator('option')).not.toHaveCount(0);
    await page.getByLabel('Probe x (m)').fill('0.5');
    await page.getByLabel('Probe y (m)').fill(['structural', 'coupled'].includes(physics) ? '0' : '0.5');
    await page.getByRole('button', { name: 'Sample field', exact: true }).click();
    await expect(page.getByTestId('probe-value')).toHaveText(/^-?[\d.]/);
    if (physics === 'fluids') {
      await page.getByRole('button', { name: 'Vectors & paths' }).click();
      await page.getByLabel('Vector arrows', { exact: true }).check();
      await page.getByLabel('Streamlines', { exact: true }).check();
      await page.getByLabel('Passive tracers', { exact: true }).check();
      await page.getByRole('button', { name: 'Play playback' }).click();
      await page.getByRole('button', { name: 'Pause playback' }).click();
      await page.getByLabel('Time frame', { exact: true }).fill('1');
      const frameTimes = await page.evaluate(() => new Promise<number[]>(resolve => {
        const times: number[] = []; let last = performance.now();
        function tick(now: number) { times.push(now - last); last = now; if (times.length >= 60) resolve(times.slice(1)); else requestAnimationFrame(tick); }
        requestAnimationFrame(tick);
      }));
      const sorted = [...frameTimes].sort((a,b) => a-b);
      await mkdir('artifacts', { recursive: true });
      await writeFile('artifacts/browser-performance.json', JSON.stringify({ scenario: '24×24 cavity; scalar, vectors, RK2 streamlines, passive tracers', samples: frameTimes.length, mean_frame_ms: frameTimes.reduce((a,b)=>a+b,0)/frameTimes.length, p95_frame_ms: sorted[Math.floor(sorted.length*.95)], environment: 'Headless Chromium on this Windows host; observed browser RAF timings, not solver timings' }, null, 2));
      await page.screenshot({ path: 'artifacts/uemw-fluid-desktop.png', fullPage: true });
    }
    if (physics === 'structural') {
      await page.getByLabel('Deformed shape', { exact: true }).check();
      await expect(page.getByText(/visual exaggeration/)).toBeVisible();
    }
    if (['electrostatics', 'coupled'].includes(physics)) {
      await page.getByRole('button', { name: 'Boundary flux', exact: true }).click();
      await expect(page.getByLabel('Boundary diagnostic side')).toHaveValue('left');
      await expect(page.getByTestId('boundary-flux-value')).toContainText(physics === 'electrostatics' ? 'C/m' : 'W/m²');
    }
    await page.getByRole('button', { name: 'Advanced JSON', exact: true }).click();
    await expect(page.getByLabel('Model JSON')).toHaveValue(new RegExp(physics));
    await page.getByRole('button', { name: 'Close JSON editor' }).click();
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export results', exact: true }).click();
    expect((await download).suggestedFilename()).toContain('.npz');
  });
}

test('invalid advanced model is clearly rejected', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
  await page.getByRole('button', { name: 'Advanced JSON', exact: true }).click();
  await page.getByLabel('Model JSON').fill('{broken');
  await page.getByRole('button', { name: 'Apply JSON', exact: true }).click();
  await expect(page.getByRole('alert')).toBeVisible();
});

test('mobile workbench remains usable without horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
  await expect(page.getByRole('button', { name: 'Run simulation', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await mkdir('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/uemw-mobile.png', fullPage: true });
});

test('transient playback never mixes earlier temperatures and final fluxes', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
  await page.getByRole('button', { name: 'Advanced JSON', exact: true }).click();
  const model = JSON.parse(await page.getByLabel('Model JSON').inputValue());
  model.mesh = { nx: 12, ny: 12 };
  model.material = { conductivity: 1, density: 1, specific_heat: 1 };
  Object.assign(model.solver, { method: 'implicit', dt: .01, final_time: .04, output_interval: 1 });
  await page.getByLabel('Model JSON').fill(JSON.stringify(model));
  await page.getByRole('button', { name: 'Apply JSON', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await page.getByLabel('Result field').selectOption('heat_flux_x');
  await page.getByLabel('Time frame', { exact: true }).fill('0');
  await expect(page.getByLabel('Result field')).toHaveValue('temperature');
  await page.getByRole('button', { name: 'Vectors & paths' }).click();
  await expect(page.getByLabel('Vector arrows', { exact: true })).toBeDisabled();
  await page.getByLabel('Result field').selectOption('heat_flux_x');
  const lastFrame = await page.getByLabel('Time frame', { exact: true }).getAttribute('max');
  await expect(page.getByLabel('Time frame', { exact: true })).toHaveValue(lastFrame!);
  await expect(page.getByLabel('Vector arrows', { exact: true })).toBeEnabled();
  await page.getByLabel('Result field').selectOption('temperature');
  await page.getByRole('button', { name: 'Play playback' }).click();
  await page.getByRole('button', { name: 'Pause playback' }).click();
  await page.getByLabel('Time frame', { exact: true }).fill('0');
  await page.getByLabel('Left analysis plot').selectOption('time');
  const storedFrameCount=Number(await page.getByLabel('Time frame', { exact: true }).getAttribute('max'))+1;
  await expect(page.getByTestId('left-analysis-samples')).toHaveText(`${storedFrameCount} stored frames`);
  await expect(page.getByTestId('time-history-chart')).toHaveAttribute('aria-label', /Mean Temperature.*Stored frame time/);
  await mkdir('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/uemw-thermal-transient.png', fullPage: true });
});

test('mesh refinement compares actual scalar means and separates changed materials', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
  await page.getByLabel('Elements x', { exact: true }).fill('8');
  await page.getByLabel('Elements y', { exact: true }).fill('8');
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await page.getByLabel('Right analysis plot').selectOption('mesh');
  await expect(page.getByTestId('right-analysis-samples')).toHaveText('1 meshes');
  await page.getByLabel('Elements x', { exact: true }).fill('16');
  await page.getByLabel('Elements y', { exact: true }).fill('16');
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await expect(page.getByTestId('right-analysis-samples')).toHaveText('2 meshes');
  await expect(page.getByTestId('mesh-refinement-chart')).toHaveAttribute('aria-label', /Mean Temperature.*Cell \/ element count/);
  await page.getByRole('button', { name: 'Boundary flux', exact: true }).click();
  await page.getByLabel('Boundary diagnostic side').selectOption('right');
  await expect(page.getByTestId('boundary-flux-value')).toHaveText('1000W/m');
  await mkdir('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/uemw-mesh-refinement.png', fullPage: true });
  await page.getByLabel('Conductivity', { exact: true }).fill('20');
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await expect(page.getByTestId('right-analysis-samples')).toHaveText('1 meshes');
  await expect(page.getByTestId('boundary-flux-value')).toHaveText('2000W/m');
});

test('one-row rectangle retains physical height and physical probe coordinates', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByLabel('Example model').locator('option')).not.toHaveCount(1);
  await page.getByRole('button', { name: 'Advanced JSON', exact: true }).click();
  const model = JSON.parse(await page.getByLabel('Model JSON').inputValue());
  Object.assign(model.geometry, { kind: 'rectangle', length: 1, height: 7 });
  model.mesh = { nx: 12, ny: 1 };
  await page.getByLabel('Model JSON').fill(JSON.stringify(model));
  await page.getByRole('button', { name: 'Apply JSON', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByTestId('field-viewport')).toHaveAttribute('data-display-height', '7');
  await expect(page.getByTestId('field-viewport')).toHaveAttribute('data-ribbon', 'false');
  await page.getByRole('button', { name: 'Run simulation', exact: true }).click();
  await expect(page.getByTestId('run-status')).toHaveText('Completed', { timeout: 90000 });
  await expect(page.getByTestId('field-viewport')).toHaveAttribute('data-display-height', '7');
  await page.getByLabel('Probe x (m)').fill('0.5');
  await page.getByLabel('Probe y (m)').fill('3.5');
  await page.getByRole('button', { name: 'Sample field', exact: true }).click();
  await expect(page.getByTestId('probe-value')).toHaveText('350K');
  await page.getByRole('button', { name: 'Vectors & paths' }).click();
  await page.getByLabel('Vector arrows', { exact: true }).check();
  await mkdir('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/uemw-single-row-rectangle.png', fullPage: true });
  await page.getByLabel('Probe y (m)').fill('0');
  await page.getByRole('button', { name: 'Sample field', exact: true }).click();
  await expect(page.getByTestId('probe-value')).toHaveText(/^—/);
});
