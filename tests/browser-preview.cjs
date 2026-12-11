// Run against a prepared preview using an explicitly supplied Playwright install.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8051';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.setDefaultTimeout(10000);
    const failures = [];
    page.on('pageerror', error => failures.push(error.message));
    page.on('response', response => {
      if (response.url().startsWith(base) && response.status() >= 400) failures.push(response.url());
    });
    await page.goto(base + '/documentation/0.1.3/embedded/api/search.html');
    await page.locator('#page-search-input').fill('registerView');
    const result = page.getByRole('link', { name: 'EmbeddedRuntime.registerView(String)'  });
    await result.waitFor();
    await result.click();
    assert.ok(page.url().includes('registerView(java.lang.String)'));
    assert.ok(await page.locator('[id="registerView(java.lang.String)"]').isVisible());
    await page.getByRole('navigation', { name: 'Documentation sections' }).getByRole('link', { name: 'Embedded Java', exact: true }).click();
    assert.ok(page.url().endsWith('/0.1.3/embedded/'));
    await page.goto(base + '/documentation/0.1.4/search/');
    await page.locator('#guide-search').fill('no-such-phrase');
    assert.equal(await page.locator('[data-search]:visible').count(), 0);
    await page.locator('#guide-search').fill('register');
    assert.ok(await page.locator('[data-search]:visible').count() > 0);
    assert.ok((await page.locator('#search-count').innerText()).includes('matching topics'));
    await page.setViewportSize({ width: 390, height: 844 });
    for (const route of ['/documentation/', '/documentation/0.1.4/embedded/getting-started/', '/documentation/0.1.3/embedded/api/io/zooglass/embedded/EmbeddedRuntime.html']) {
      await page.goto(base + route);
      const navigation = page.getByRole('navigation', { name: 'Pages', exact: true });
      assert.equal(await navigation.getByRole('link').count(), 7);
      assert.equal(await navigation.locator('[aria-current="page"]').innerText(), 'Documentation');
      assert.equal(await page.locator('.site-header .brand').evaluate(el => getComputedStyle(el).color), 'rgb(50, 44, 36)');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route + ' overflows');
    }
    await page.goto(base + '/documentation/0.1.4/service/getting-started/');
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(':focus').innerText(), 'Skip to content');
    const noScript = await browser.newContext({ javaScriptEnabled: false });
    const plain = await noScript.newPage();
    await plain.goto(base + '/documentation/0.1.4/service/getting-started/');
    await plain.locator('.version-picker summary').click();
    await plain.getByRole('navigation', { name: 'Documentation versions' }).getByRole('link', { name: '0.1.3', exact: true }).click();
    assert.ok(await plain.getByRole('heading', { name: 'Topic unavailable in this edition' }).isVisible());
    await plain.getByRole('link', { name: 'Browse this edition' }).click();
    assert.ok(plain.url().endsWith('/documentation/0.1.3/'));
    await page.goto(base + '/documentation/0.1.4/embedded/');
    assert.equal(await page.getByRole('heading', { name: 'Embedded Java', exact: true }).count(), 1);
    const toolbarHeight = await page.locator('.doc-toolbar').evaluate(el => el.offsetHeight);
    await page.locator('.version-picker ul').evaluate(list => {
      for (let i = 0; i < 40; i++) list.append(list.lastElementChild.cloneNode(true));
    });
    await page.locator('.version-picker summary').click();
    assert.equal(await page.locator('.doc-toolbar').evaluate(el => el.offsetHeight), toolbarHeight);
    assert.ok(await page.locator('.version-picker nav').evaluate(el => el.clientHeight <= 240 && el.scrollHeight > el.clientHeight));
    await page.goto(base + '/documentation/0.1.3/embedded/api/io/zooglass/embedded/EmbeddedRuntime.html');
    assert.equal(await page.locator('body').evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(246, 242, 234)');
    assert.equal(await page.locator('.top-nav').evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(246, 242, 234)');
    assert.ok(await page.locator('h1').evaluate(el => getComputedStyle(el).fontFamily.includes('Georgia')));
    for (const width of [390, 1000]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(base + '/documentation/0.1.4/embedded/api/io/zooglass/embedded/RuntimeCloseException.html');
      const tools = page.getByRole('button', { name: 'API tools', exact: true });
      await tools.click();
      assert.equal(await tools.getAttribute('aria-expanded'), 'true');
      const bounds = await page.evaluate(() => ({
        main: document.querySelector('main').getBoundingClientRect().top,
        contents: document.querySelector('#navbar-top nav.toc').getBoundingClientRect().bottom,
      }));
      assert.ok(bounds.main >= bounds.contents, `API tools overlap content at ${width}px`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await page.keyboard.press('Escape');
      assert.equal(await tools.getAttribute('aria-expanded'), 'false');
      await page.getByRole('navigation', { name: 'Documentation sections' }).getByRole('link', { name: 'Documentation home' }).click();
      assert.ok(page.url().endsWith('/documentation/'));
    }
    await page.goto(base + '/documentation/0.1.4/embedded/getting-started/');
    assert.ok(!(await page.locator('main').innerText()).includes('still shows the 0.1.0 setup example'));
    await page.goto(base + '/documentation/0.1.3/embedded/getting-started/');
    assert.ok(!(await page.locator('main').innerText()).includes('still shows the 0.1.0 setup example'));
    assert.ok((await page.locator('main').innerText()).includes('<version>0.1.3</version>'));
    await page.goto(base + '/documentation/0.1.4/embedded/configuration/');
    assert.ok(!(await page.locator('main').innerText()).includes('embedded configuration guide is still being completed'));
    await page.locator('.doc-chapters summary').click();
    await page.getByRole('navigation', { name: 'Guide chapters' }).getByRole('link', { name: 'Choose a configuration profile' }).click();
    assert.ok(page.url().endsWith('/embedded/configuration-profiles/'));
    await page.goto(base + '/documentation/0.1.3/embedded/configuration/');
    assert.ok(!(await page.locator('main').innerText()).includes('embedded configuration guide is still being completed'));
    await plain.setViewportSize({ width: 390, height: 844 });
    await plain.goto(base + '/documentation/0.1.4/service/getting-started/');
    assert.equal(await plain.locator('.doc-chapters').getAttribute('open'), null);
    await plain.locator('.doc-chapters summary').click();
    assert.ok(await plain.locator('.doc-chapters ul').evaluate(el => el.clientHeight <= innerHeight * .6 + 1));
    await plain.getByRole('navigation', { name: 'Guide chapters' }).getByRole('link', { name: 'Operate and recover HA' }).click();
    assert.ok(plain.url().endsWith('/service/ha-operations/'));
    assert.ok(await plain.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.goto(base + '/documentation/0.1.4/embedded/controls/');
    await page.getByRole('link', { name: 'source progress reference', exact: true }).click();
    assert.ok(page.url().endsWith('/embedded/source-progress/'));
    await page.goto(base + '/documentation/0.1.4/embedded/api/io/zooglass/embedded/package-summary.html');
    assert.equal(await page.locator('#release-version').innerText(), '0.1.4');
    assert.ok((await page.locator('#release-dependency').innerText()).includes('<version>0.1.4</version>'));
    for (const version of ['0.1.0', '0.1.1', '0.1.2', '0.1.3']) {
      await page.goto(base + `/documentation/${version}/embedded/getting-started/`);
      assert.ok((await page.locator('main').innerText()).includes(`<version>${version}</version>`));
      assert.equal(await page.getByRole('navigation', { name: 'Documentation sections' }).getByRole('link', { name: 'Service', exact: true }).count(), 0);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    }
    await page.goto(base + '/documentation/0.1.2/embedded/api/io/zooglass/embedded/package-summary.html');
    await page.getByRole('link', { name: 'Use the 0.1.2 setup instructions' }).click();
    assert.ok(page.url().endsWith('/0.1.2/embedded/getting-started/'));
    await plain.goto(base + '/documentation/0.1.3/embedded/registration/');
    await plain.locator('.version-picker summary').click();
    await plain.getByRole('navigation', { name: 'Documentation versions' }).getByRole('link', { name: '0.1.2', exact: true }).click();
    assert.ok(await plain.getByRole('heading', { name: 'Topic unavailable in this edition' }).isVisible());
    assert.ok(plain.url().endsWith('/0.1.2/unavailable/embedded/registration/'));
    assert.deepEqual(failures, []);
    console.log('Passed API search/member anchor, guide search, phone width, keyboard and no-JavaScript switching');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
