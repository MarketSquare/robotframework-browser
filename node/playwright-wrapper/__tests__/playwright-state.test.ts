/// <reference types="jest" />

import { afterEach, beforeEach, describe, expect, it } from '@jest/globals';
import type { Browser } from 'playwright';
import { v4 as uuidv4 } from 'uuid';

jest.mock('../browser_logger', () => ({
    ...jest.requireActual<object>('../browser_logger'),
    logger: { info: jest.fn(), error: jest.fn() },
}));

jest.mock('uuid', () => ({
    v4: jest.fn().mockReturnValue('test-uuid'),
}));

jest.mock('monocart-coverage-reports', () => ({ CoverageReport: jest.fn() }));

import { ContextTracer } from '../context-tracer';
import {
    BrowserState,
    closeAllBrowsers,
    closeBrowser,
    closeBrowserServer,
    closeContext,
    extensionKeywordCall,
    locatorCache,
    newContext,
    newPage,
    PlaywrightState,
    removeFailedPage,
    startTracing,
    stopTracing,
    switchPage,
} from '../playwright-state';
import { RouteRules } from '../route-rules';

function idleTracer(contextId = 'context=1') {
    return new ContextTracer(contextId, {} as any);
}

async function tracerSavingTo(file: string, stop: jest.Mock, contextId = 'context=1') {
    const tracer = new ContextTracer(contextId, { start: jest.fn(), stop } as any);
    await tracer.start({}, file);
    return tracer;
}

function makeBrowserState(id: string): BrowserState {
    const state = new BrowserState({
        browser: null,
        name: 'chromium',
        headless: true,
    });
    state.id = id;
    return state;
}

function makeIndexedPage(id: string) {
    return {
        p: {} as any,
        id,
        timestamp: Date.now() / 1000,
        openedAtMonotonicMs: performance.now(),
        pageErrors: [],
        errorIndex: 0,
        consoleMessages: [],
        consoleIndex: 0,
        activeDownloads: new Map(),
        coverage: undefined,
    } as any;
}

function makeLaunchedBrowserState(id: string, browserClose = jest.fn().mockResolvedValue(undefined)) {
    const state = makeBrowserState(id);
    state.browser = { close: browserClose } as any;
    return state;
}

function makeIndexedContext(id: string, tracer = idleTracer(id), pageStack: any[] = []) {
    return { c: { close: jest.fn().mockResolvedValue(undefined) }, id, tracer, pageStack, options: {} } as any;
}

function attachSingleContext(browserState: BrowserState, pageStack: any[]) {
    const context = makeIndexedContext('context=1', idleTracer(), pageStack);
    browserState.pushContext(context);
    return context;
}

function attachSingleContextWithPage(browserState: BrowserState, pageId = 'page=1') {
    attachSingleContext(browserState, [makeIndexedPage(pageId)]);
}

describe('PlaywrightState', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        locatorCache.clear();
    });

    it('throws from getActiveBrowser when browser stack is empty', () => {
        const state = new PlaywrightState();

        expect(() => state.getActiveBrowser()).toThrow('No Browser is open but needed for this operation.');
    });

    it('switches active browser by id', () => {
        const state = new PlaywrightState();
        const first = makeBrowserState('browser=first');
        const second = makeBrowserState('browser=second');
        state.browserStack.push(first, second);

        const active = state.switchTo('browser=first');

        expect(active.id).toBe('browser=first');
        expect(state.activeBrowser?.id).toBe('browser=first');
    });

    it('throws when switchTo receives unknown browser id', () => {
        const state = new PlaywrightState();
        state.browserStack.push(makeBrowserState('browser=known'));

        expect(() => state.switchTo('browser=missing')).toThrow("No browser for id 'browser=missing'");
    });

    it('returns active context page and id from browser stack', () => {
        const state = new PlaywrightState();
        const browserState = makeBrowserState('browser=with-page');
        attachSingleContextWithPage(browserState, 'page=active');
        state.browserStack.push(browserState);

        expect(state.getActiveContext()).toBeDefined();
        expect(state.getActivePage()).toBeDefined();
        expect(state.getActivePageId()).toBe('page=active');
    });

    it('adds coverage options to the active page', () => {
        const state = new PlaywrightState();
        const browserState = makeBrowserState('browser=coverage');
        attachSingleContextWithPage(browserState, 'page=coverage');
        state.browserStack.push(browserState);

        const coverage = {
            type: 'javascript',
            directory: 'coverage/raw',
            configFile: 'config.json',
            raw: true,
        };

        state.addCoverageOptions(coverage);

        expect(state.getCoverageOptions()).toEqual(coverage);
    });

    it('finds and closes a registered browser server', async () => {
        const state = new PlaywrightState();
        const close = jest.fn().mockResolvedValue(undefined);
        const server = {
            wsEndpoint: jest.fn().mockReturnValue('ws://127.0.0.1:1234/playwright'),
            close,
        } as any;
        state.addBrowserServer(server);

        expect(state.getBrowserServer('ws://127.0.0.1:1234/playwright')).toBe(server);

        await state.closeServer(server);

        expect(close).toHaveBeenCalledTimes(1);
        expect(state.getBrowserServer('ws://127.0.0.1:1234/playwright')).toBeUndefined();
    });

    it('throws when closing an unknown browser server', async () => {
        expect.assertions(1);
        const state = new PlaywrightState();
        const server = {
            wsEndpoint: jest.fn().mockReturnValue('ws://127.0.0.1:4321/playwright'),
            close: jest.fn().mockResolvedValue(undefined),
        } as any;

        await expect(state.closeServer(server)).rejects.toThrow('BrowserServer not found.');
    });
});

describe('locatorCache', () => {
    beforeEach(() => {
        locatorCache.clear();
    });

    it('adds gets deletes and clears locators', () => {
        const locator = { id: 'loc' } as any;

        locatorCache.add('first', locator);
        expect(locatorCache.has('first')).toBe(true);
        expect(locatorCache.get('first')).toBe(locator);

        expect(locatorCache.delete('first')).toBe(true);
        expect(locatorCache.has('first')).toBe(false);

        locatorCache.add('second', locator);
        locatorCache.clear();
        expect(locatorCache.has('second')).toBe(false);
    });
});

describe('BrowserState', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('copies options from previous context with same browser context object', () => {
        const browser = makeBrowserState('browser=context-options');
        const sharedContextObject = {} as any;
        const first = {
            c: sharedContextObject,
            id: 'context=first',
            tracer: idleTracer(),
            pageStack: [],
            options: { locale: 'fi-FI' },
        } as any;
        const second = {
            c: sharedContextObject,
            id: 'context=second',
            tracer: idleTracer(),
            pageStack: [],
            options: undefined,
        } as any;

        browser.pushContext(first);
        browser.pushContext(second);

        expect(browser.contextStack).toHaveLength(1);
        expect(browser.context?.id).toBe('context=second');
        expect(browser.context?.options).toEqual({ locale: 'fi-FI' });
    });

    it('activates page and brings it to front', async () => {
        const browser = makeBrowserState('browser=activate-page');
        const bringToFront = jest.fn().mockResolvedValue(undefined);
        const page = {
            p: { bringToFront },
            id: 'page=new',
            timestamp: Date.now() / 1000,
            openedAtMonotonicMs: performance.now(),
            pageErrors: [],
            errorIndex: 0,
            consoleMessages: [],
            consoleIndex: 0,
            activeDownloads: new Map(),
            coverage: undefined,
        } as any;
        const context = {
            c: {} as any,
            id: 'context=1',
            tracer: idleTracer(),
            pageStack: [],
            options: {},
        } as any;
        browser.pushContext(context);

        await browser.activatePage(page);

        expect(browser.page?.id).toBe('page=new');
        expect(bringToFront).toHaveBeenCalledTimes(1);
    });

    it('popPage returns the active page from current context', () => {
        const browser = makeBrowserState('browser=pop-page');
        const context = {
            c: {} as any,
            id: 'context=1',
            tracer: idleTracer(),
            pageStack: [makeIndexedPage('page=1'), makeIndexedPage('page=2')],
            options: {},
        } as any;
        browser.pushContext(context);

        const popped = browser.popPage();

        expect(popped?.id).toBe('page=2');
        expect(browser.page?.id).toBe('page=1');
    });

    it('closes traces contexts and browser on close', async () => {
        const tracingStop = jest.fn().mockResolvedValue(undefined);
        const contextClose = jest.fn().mockResolvedValue(undefined);
        const browserClose = jest.fn().mockResolvedValue(undefined);
        const browserMock = {
            close: browserClose,
            contexts: jest.fn().mockReturnValue([]),
        } as unknown as Browser;
        const browser = new BrowserState({
            browser: browserMock,
            name: 'chromium',
            headless: true,
        });
        browser.pushContext({
            c: { close: contextClose } as any,
            id: 'context=1',
            tracer: await tracerSavingTo('/tmp/trace.zip', tracingStop),
            pageStack: [],
            routeRules: new RouteRules(),
            options: {},
        });

        await browser.close();

        expect(tracingStop).toHaveBeenCalledWith({ path: '/tmp/trace.zip' });
        expect(contextClose).toHaveBeenCalledTimes(1);
        expect(browserClose).toHaveBeenCalledTimes(1);
        expect(browser.contextStack).toHaveLength(0);
    });
});

describe('close helpers', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('closeBrowser returns no-browser when stack is empty', async () => {
        const state = new PlaywrightState();

        const response = await closeBrowser(state);

        expect(response.body).toBe('no-browser');
    });

    it('closeBrowser closes the active browser and returns its id', async () => {
        const state = new PlaywrightState();
        const close = jest.fn().mockResolvedValue(undefined);
        state.browserStack.push({ id: 'browser=to-close', contextStack: [], close } as any);

        const response = await closeBrowser(state);

        expect(close).toHaveBeenCalledTimes(1);
        expect(response.body).toBe('browser=to-close');
    });

    it('closeBrowser reports why closing the browser failed', async () => {
        const state = new PlaywrightState();
        const close = jest.fn().mockRejectedValue(new Error('trace not writable'));
        state.browserStack.push({ id: 'browser=1', contextStack: [], close } as any);

        const response = await closeBrowser(state);

        expect(response.log).toBe('Closing browser browser=1 failed: Error: trace not writable');
        expect(state.browserStack).toHaveLength(0);
    });

    it('closeBrowser reports an already closed browser', async () => {
        const state = new PlaywrightState();
        const closed = Object.assign(new Error('Target closed'), { name: 'TargetClosedError' });
        state.browserStack.push({
            id: 'browser=1',
            contextStack: [],
            close: jest.fn().mockRejectedValue(closed),
        } as any);

        const response = await closeBrowser(state);

        expect(response.log).toBe('Browser browser=1 was already closed');
    });

    describe('when a step of closing a browser fails', () => {
        const targetClosed = () => Object.assign(new Error('Target closed'), { name: 'TargetClosedError' });

        async function tracedContext(id: string, stopTrace = jest.fn().mockResolvedValue(undefined)) {
            return makeIndexedContext(id, await tracerSavingTo(`/traces/${id}.zip`, stopTrace, id));
        }

        function openBrowser(browserClose: jest.Mock, ...contexts: Awaited<ReturnType<typeof tracedContext>>[]) {
            const browser = makeLaunchedBrowserState('browser=1', browserClose);
            contexts.forEach((context) => browser.pushContext(context));
            const state = new PlaywrightState();
            state.browserStack.push(browser);
            return state;
        }

        it('still closes every context and the browser', async () => {
            const browserClose = jest.fn().mockResolvedValue(undefined);
            const first = await tracedContext('context=1', jest.fn().mockRejectedValue(new Error('ENOSPC')));
            const second = await tracedContext('context=2');

            const response = await closeBrowser(openBrowser(browserClose, first, second));

            expect(first.c.close).toHaveBeenCalledTimes(1);
            expect(second.c.close).toHaveBeenCalledTimes(1);
            expect(browserClose).toHaveBeenCalledTimes(1);
            expect(response.log).toBe('Closing browser browser=1 failed: Error: ENOSPC');
            expect(response.body).toBe('browser=1');
        });

        it('reports every step that failed', async () => {
            const browserClose = jest.fn().mockRejectedValue(new Error('browser hung'));
            const context = await tracedContext('context=1', jest.fn().mockRejectedValue(new Error('ENOSPC')));

            const response = await closeBrowser(openBrowser(browserClose, context));

            expect(response.log).toBe('Closing browser browser=1 failed: Error: ENOSPC; browser hung');
        });

        it('counts a context that was already closed as closed', async () => {
            const browserClose = jest.fn().mockResolvedValue(undefined);
            const context = await tracedContext('context=1', jest.fn().mockRejectedValue(targetClosed()));

            const response = await closeBrowser(openBrowser(browserClose, context));

            expect(browserClose).toHaveBeenCalledTimes(1);
            expect(response.log).toBe('Closed browser');
        });
    });

    it('closeAllBrowsers closes every browser and reports the failures', async () => {
        const state = new PlaywrightState();
        const close = jest.fn().mockResolvedValue(undefined);
        state.browserStack.push(
            {
                id: 'browser=1',
                contextStack: [],
                close: jest.fn().mockRejectedValue(new Error('onClose failed')),
            } as any,
            { id: 'browser=2', contextStack: [], close } as any,
        );

        const response = await closeAllBrowsers(state);

        expect(close).toHaveBeenCalledTimes(1);
        expect(state.browserStack).toHaveLength(0);
        expect(response.log).toBe('Closed all browsers\nClosing browser browser=1 failed: Error: onClose failed');
    });

    it('closeAllBrowsers delegates to PlaywrightState.closeAll', async () => {
        const state = new PlaywrightState();
        const spy = jest.spyOn(state, 'closeAll').mockResolvedValue([]);

        const response = await closeAllBrowsers(state);

        expect(spy).toHaveBeenCalledTimes(1);
        expect(response.log).toContain('Closed all browsers');
    });

    it('closeBrowserServer closes all servers when endpoint is ALL', async () => {
        const state = new PlaywrightState();
        const spy = jest.spyOn(state, 'closeAllServers').mockResolvedValue(undefined);

        const response = await closeBrowserServer({ url: 'ALL' } as any, state);

        expect(spy).toHaveBeenCalledTimes(1);
        expect(response.log).toContain('Closed all browser servers');
    });

    it('closeBrowserServer throws for unknown endpoint', async () => {
        expect.assertions(1);
        const state = new PlaywrightState();

        await expect(closeBrowserServer({ url: 'ws://missing' } as any, state)).rejects.toThrow(
            'BrowserServer with endpoint ws://missing not found.',
        );
    });
});

function makePlaywrightPage(goto: jest.Mock) {
    return {
        on: jest.fn(),
        video: jest.fn().mockReturnValue(null),
        goto,
        close: jest.fn().mockResolvedValue(undefined),
        isClosed: jest.fn().mockReturnValue(false),
    };
}

function stateWithOpenPage(openPageId = 'page=open') {
    const state = new PlaywrightState();
    const browser = makeBrowserState('browser=1');
    const openPage = makeIndexedPage(openPageId);
    const context = {
        c: { newPage: jest.fn() },
        id: 'context=1',
        tracer: idleTracer(),
        pageStack: [openPage],
        options: {},
    } as any;
    browser.pushContext(context);
    state.browserStack.push(browser);
    return { state, browser, context, openPage };
}

const navigationTimeout = new Error('page.goto: Timeout 5000ms exceeded');

function newPageThatFailsNavigation(context: any) {
    const failedPage = makePlaywrightPage(jest.fn().mockRejectedValue(navigationTimeout));
    context.c.newPage.mockResolvedValueOnce(failedPage);
    return failedPage;
}

function newPageRequest(failedPageToken = 'token-1') {
    return { url: { url: 'http://slow', defaultTimeout: 5000 }, waitUntil: '', failedPageToken } as any;
}

async function failNewPage(state: PlaywrightState, context: any, failedPageToken = 'token-1') {
    const failedPage = newPageThatFailsNavigation(context);
    await newPage(newPageRequest(failedPageToken), state).catch(() => undefined);
    return failedPage;
}

describe('newPage', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('rethrows the navigation error', async () => {
        expect.assertions(1);
        const { state, browser } = stateWithOpenPage();
        newPageThatFailsNavigation(browser.context);

        await expect(newPage(newPageRequest(), state)).rejects.toBe(navigationTimeout);
    });

    it('keeps the failed page open and active when navigation fails', async () => {
        const { state, browser } = stateWithOpenPage();

        const failedPage = await failNewPage(state, browser.context);

        expect(browser.page?.p).toBe(failedPage);
        expect(failedPage.close).not.toHaveBeenCalled();
    });
});

function stateWithEmptyContext() {
    const browserState = makeBrowserState('browser=1');
    const context = attachSingleContext(browserState, []);
    return { browserState, context };
}

function switchToNewPageRequest(timeout: number) {
    return { id: 'NEW', timeout } as any;
}

describe('switchPage NEW', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    afterEach(() => {
        jest.useRealTimers();
    });

    it('times out on an empty page stack when no page appears', async () => {
        expect.assertions(1);
        const { browserState } = stateWithEmptyContext();

        await expect(switchPage(switchToNewPageRequest(30), browserState)).rejects.toThrow(
            'Tried to activate a new page but no new pages were detected in context.',
        );
    });

    it('activates a page that appears while waiting on an empty page stack', async () => {
        const { browserState, context } = stateWithEmptyContext();
        const popup = makeIndexedPage('page=popup');
        popup.p = { bringToFront: jest.fn() };

        const switching = switchPage(switchToNewPageRequest(1000), browserState);
        context.pageStack.unshift(popup);

        await switching;
        expect(browserState.page).toBe(popup);
        expect(popup.p.bringToFront).toHaveBeenCalled();
    });

    it('activates the page opened later when the wall clock steps back between the pages', async () => {
        jest.useFakeTimers({ advanceTimers: true, doNotFake: ['performance'] });
        const { state, browser, context } = stateWithOpenPage();
        context.c.newPage.mockImplementation(async () => ({
            ...makePlaywrightPage(jest.fn().mockResolvedValue(null)),
            bringToFront: jest.fn(),
        }));
        (uuidv4 as unknown as jest.Mock).mockReturnValueOnce('first').mockReturnValueOnce('second');

        await newPage(newPageRequest(), state);
        jest.setSystemTime(Date.now() - 3_600_000);
        await newPage(newPageRequest(), state);
        await switchPage({ id: 'page=first', timeout: 0 }, browser);

        await switchPage(switchToNewPageRequest(200), browser);

        expect(browser.page?.id).toBe('page=second');
    });
});

describe('removeFailedPage', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('closes the failed page and reactivates the page below it', async () => {
        const { state, browser } = stateWithOpenPage();
        const failedPage = await failNewPage(state, browser.context);

        await removeFailedPage({ token: 'token-1' }, state);

        expect(failedPage.close).toHaveBeenCalledTimes(1);
        expect(browser.page?.id).toBe('page=open');
        expect(browser.context?.pageStack).toHaveLength(1);
    });

    it('leaves the active page alone when the failed page is not active', async () => {
        const { state, browser, openPage } = stateWithOpenPage();
        const failedPage = await failNewPage(state, browser.context);
        browser.pushPage(openPage);

        await removeFailedPage({ token: 'token-1' }, state);

        expect(failedPage.close).toHaveBeenCalledTimes(1);
        expect(browser.page?.id).toBe('page=open');
        expect(browser.context?.pageStack).toHaveLength(1);
    });

    it('removes only the page recorded under its token', async () => {
        const { state, browser } = stateWithOpenPage();
        const outer = await failNewPage(state, browser.context, 'outer');
        const inner = await failNewPage(state, browser.context, 'inner');

        await removeFailedPage({ token: 'outer' }, state);

        expect(outer.close).toHaveBeenCalledTimes(1);
        expect(inner.close).not.toHaveBeenCalled();
        expect(browser.page?.p).toBe(inner);
    });

    it('does not close a failed page that is already closed', async () => {
        const { state, browser } = stateWithOpenPage();
        const failedPage = await failNewPage(state, browser.context);
        failedPage.isClosed.mockReturnValue(true);

        await removeFailedPage({ token: 'token-1' }, state);

        expect(failedPage.close).not.toHaveBeenCalled();
        expect(browser.page?.id).toBe('page=open');
    });

    it('returns without waiting for the failed page to close', async () => {
        const { state, browser } = stateWithOpenPage();
        const failedPage = await failNewPage(state, browser.context);
        failedPage.close.mockReturnValue(new Promise(() => undefined));

        await removeFailedPage({ token: 'token-1' }, state);

        expect(failedPage.close).toHaveBeenCalledTimes(1);
        expect(browser.page?.id).toBe('page=open');
    });

    it('does not fail when closing the failed page fails, and forgets the page', async () => {
        const { state, browser } = stateWithOpenPage();
        const failedPage = await failNewPage(state, browser.context);
        failedPage.close.mockRejectedValue(new Error('Target closed'));

        await removeFailedPage({ token: 'token-1' }, state);
        await removeFailedPage({ token: 'token-1' }, state);

        expect(failedPage.close).toHaveBeenCalledTimes(1);
        expect(browser.page?.id).toBe('page=open');
    });

    it('does nothing for an unknown token', async () => {
        const { state, browser } = stateWithOpenPage();

        await removeFailedPage({ token: 'unknown' }, state);

        expect(browser.page?.id).toBe('page=open');
    });
});

function makeMockPage() {
    return { on: jest.fn(), video: () => null } as any;
}

function makeMockContext(pages: any[], close = jest.fn().mockResolvedValue(undefined)) {
    const tracing = { start: jest.fn().mockResolvedValue(undefined), stop: jest.fn().mockResolvedValue(undefined) };
    return { pages: () => pages, on: jest.fn(), close, setDefaultTimeout: jest.fn(), tracing } as any;
}

describe('adoptContext', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('adds the context as a new active browser without a browser object', async () => {
        const state = new PlaywrightState();
        state.browserStack.push(makeBrowserState('browser=existing'));

        const { adopted } = await state.adoptContext(makeMockContext([makeMockPage()]));

        expect(state.browserStack).toHaveLength(2);
        expect(state.activeBrowser?.id).toBe(adopted.browserId);
        expect(state.activeBrowser?.browser).toBeNull();
        expect(state.activeBrowser?.context?.id).toBe(adopted.contextId);
        expect(state.activeBrowser?.name).toBe('adopted');
        expect(state.activeBrowser?.headless).toBe(false);
    });

    it('takes the name and headless that the creator passes', async () => {
        const state = new PlaywrightState();

        await state.adoptContext(makeMockContext([makeMockPage()]), { name: 'electron', headless: true });

        expect(state.activeBrowser?.name).toBe('electron');
        expect(state.activeBrowser?.headless).toBe(true);
    });

    it('traces the context and saves the trace before closing it', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        await state.adoptContext(context, { tracing: '/traces/app.zip' });

        await state.getActiveBrowser().close();

        expect(context.tracing.start).toHaveBeenCalledWith({ screenshots: true, snapshots: true });
        expect(context.tracing.stop).toHaveBeenCalledWith({ path: '/traces/app.zip' });
        expect(context.tracing.stop.mock.invocationCallOrder[0]).toBeLessThan(
            context.close.mock.invocationCallOrder[0],
        );
    });

    it('does not trace the context without the tracing option', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        await state.adoptContext(context);

        await state.getActiveBrowser().close();

        expect(context.tracing.start).not.toHaveBeenCalled();
        expect(context.tracing.stop).not.toHaveBeenCalled();
    });

    it('keeps the options the context was created with', async () => {
        const state = new PlaywrightState();

        await state.adoptContext(makeMockContext([makeMockPage()]), { contextOptions: { acceptDownloads: true } });

        expect(state.activeBrowser?.context?.options).toEqual({ acceptDownloads: true });
    });

    it('leaves the default timeout of the context alone', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);

        await state.adoptContext(context);

        expect(context.setDefaultTimeout).not.toHaveBeenCalled();
    });

    it('registers every existing page and makes the first one active', async () => {
        const state = new PlaywrightState();
        const first = makeMockPage();
        const second = makeMockPage();

        const { adopted } = await state.adoptContext(makeMockContext([first, second]));

        expect(state.activeBrowser?.context?.pageStack.map((page) => page.p)).toEqual([second, first]);
        expect(state.activeBrowser?.page?.p).toBe(first);
        expect(adopted.pageId).toBe(state.activeBrowser?.page?.id);
    });

    it('returns the video path of the active page', async () => {
        const state = new PlaywrightState();
        const first = { on: jest.fn(), video: () => ({ path: async () => '/videos/first.webm' }) } as any;
        const second = { on: jest.fn(), video: () => ({ path: async () => '/videos/second.webm' }) } as any;

        const { adopted } = await state.adoptContext(makeMockContext([first, second]));

        expect(adopted.videoPath).toBe('/videos/first.webm');
    });

    it('returns no video path when the context records no video', async () => {
        const state = new PlaywrightState();
        const page = { on: jest.fn(), video: () => null } as any;

        const { adopted } = await state.adoptContext(makeMockContext([page]));

        expect(adopted.videoPath).toBeNull();
    });

    it('returns no video path when the context has no pages', async () => {
        const state = new PlaywrightState();

        const { adopted } = await state.adoptContext(makeMockContext([]));

        expect(adopted.videoPath).toBeNull();
    });

    it('makes the page that the creator names the active page and reports its video', async () => {
        const state = new PlaywrightState();
        const view = { on: jest.fn(), video: () => ({ path: async () => '/videos/view.webm' }) } as any;
        const window = { on: jest.fn(), video: () => ({ path: async () => '/videos/window.webm' }) } as any;

        const { adopted } = await state.adoptContext(makeMockContext([view, window]), { activePage: window });

        expect(state.activeBrowser?.page?.p).toBe(window);
        expect(adopted.pageId).toBe(state.activeBrowser?.page?.id);
        expect(adopted.videoPath).toBe('/videos/window.webm');
    });

    it('adopts nothing when the active page belongs to another context', async () => {
        expect.assertions(2);
        const state = new PlaywrightState();

        await expect(
            state.adoptContext(makeMockContext([makeMockPage()]), { activePage: makeMockPage() }),
        ).rejects.toThrow('The active page of adoptContext must be a page of the adopted context.');
        expect(state.browserStack).toHaveLength(0);
    });

    it('keeps an existing browser state with a null browser separate', async () => {
        const state = new PlaywrightState();

        const { adopted: one } = await state.adoptContext(makeMockContext([makeMockPage()]));
        const { adopted: two } = await state.adoptContext(makeMockContext([makeMockPage()]));

        expect(state.browserStack).toHaveLength(2);
        expect(state.browserStack.map((browser) => browser.id)).toEqual([one.browserId, two.browserId]);
    });

    it('runs onClose once after the adopted context is closed', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(context, { onClose });
        const adopted = state.getActiveBrowser();

        await closeBrowser(state);
        await adopted.close();

        expect(context.close).toHaveBeenCalled();
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('runs onClose even if closing the context fails', async () => {
        expect.assertions(2);
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()], jest.fn().mockRejectedValue(new Error('gone')));
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(context, { onClose });

        await expect(state.getActiveBrowser().close()).rejects.toThrow('gone');
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('closes the browser and waits for onClose when its context is closed', async () => {
        const state = new PlaywrightState();
        let released = false;
        await state.adoptContext(makeMockContext([makeMockPage()]), {
            onClose: async () => {
                await new Promise((resolve) => setTimeout(resolve, 0));
                released = true;
            },
        });

        await closeContext({ value: false }, state);

        expect(released).toBe(true);
        expect(state.browserStack).toHaveLength(0);
    });

    it('closes the browser and runs onClose even if closing its context fails', async () => {
        expect.assertions(3);
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()], jest.fn().mockRejectedValue(new Error('gone')));
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(context, { onClose });

        await expect(closeContext({ value: false }, state)).rejects.toThrow('gone');
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(state.browserStack).toHaveLength(0);
    });

    it('closes the context and the browser and runs onClose even if stopping the trace fails', async () => {
        expect.assertions(4);
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        context.tracing.stop.mockRejectedValue(new Error('trace failed'));
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(context, { onClose });
        await state.getActiveBrowser().context!.tracer.start({}, 'trace.zip');

        await expect(closeContext({ value: true }, state)).rejects.toThrow('trace failed');
        expect(context.close).toHaveBeenCalled();
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(state.browserStack).toHaveLength(0);
    });

    it('closes the context and the browser and runs onClose even if saving coverage fails', async () => {
        expect.assertions(4);
        const state = new PlaywrightState();
        const page = makeMockPage();
        page.coverage = { stopJSCoverage: jest.fn().mockRejectedValue(new Error('coverage failed')) };
        const context = makeMockContext([page]);
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(context, { onClose });
        state.getActiveBrowser().page!.coverage = { type: 'js' } as any;

        await expect(closeContext({ value: false }, state)).rejects.toThrow('coverage failed');
        expect(context.close).toHaveBeenCalled();
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(state.browserStack).toHaveLength(0);
    });
});

describe('closeContext', () => {
    function pushMockContext(browserState: BrowserState, id: string, tracer = idleTracer(id)) {
        const context = makeIndexedContext(id, tracer);
        browserState.pushContext(context);
        return context;
    }

    function pendingTraceStop() {
        let finish!: (outcome: 'saved' | 'failed') => void;
        let markStarted!: () => void;
        const started = new Promise<void>((resolve) => (markStarted = resolve));
        const stop = jest.fn(() => {
            markStarted();
            return new Promise<void>((resolve, reject) => {
                finish = (outcome) => (outcome === 'saved' ? resolve() : reject(new Error('trace failed')));
            });
        });
        return { stop, started, finish: (outcome: 'saved' | 'failed') => finish(outcome) };
    }

    function contextIds(browserState: BrowserState) {
        return browserState.contextStack.map((context) => context.id);
    }

    function browserIds(state: PlaywrightState) {
        return state.browserStack.map((browser) => browser.id);
    }

    it.each(['saved', 'failed'] as const)(
        'closes only its own context when another browser becomes active while the trace is %s',
        async (outcome) => {
            const state = new PlaywrightState();
            const first = makeLaunchedBrowserState('browser=1');
            const second = makeLaunchedBrowserState('browser=2');
            const trace = pendingTraceStop();
            const a = pushMockContext(first, 'context=A', await tracerSavingTo('a.zip', trace.stop, 'context=A'));
            const b = pushMockContext(second, 'context=B');
            state.browserStack.push(second, first);

            const closing = closeContext({ value: true }, state).then(
                () => 'saved',
                () => 'failed',
            );
            await trace.started;
            state.switchTo('browser=2');
            trace.finish(outcome);

            expect(await closing).toBe(outcome);
            expect(a.c.close).toHaveBeenCalledTimes(1);
            expect(b.c.close).not.toHaveBeenCalled();
            expect(contextIds(first)).toEqual([]);
            expect(contextIds(second)).toEqual(['context=B']);
        },
    );

    it('removes only its own context when a newer context of the same browser becomes active', async () => {
        const state = new PlaywrightState();
        const browserState = makeLaunchedBrowserState('browser=1');
        const trace = pendingTraceStop();
        const a = pushMockContext(browserState, 'context=A', await tracerSavingTo('a.zip', trace.stop, 'context=A'));
        state.browserStack.push(browserState);

        const closing = closeContext({ value: true }, state);
        await trace.started;
        const newer = pushMockContext(browserState, 'context=newer');
        trace.finish('saved');
        await closing;

        expect(a.c.close).toHaveBeenCalledTimes(1);
        expect(newer.c.close).not.toHaveBeenCalled();
        expect(contextIds(browserState)).toEqual(['context=newer']);
    });

    it('removes its context even if closing the context fails', async () => {
        const state = new PlaywrightState();
        const browserState = makeLaunchedBrowserState('browser=1');
        pushMockContext(browserState, 'context=older');
        const a = pushMockContext(browserState, 'context=A');
        a.c.close.mockRejectedValue(new Error('browser crashed'));
        state.browserStack.push(browserState);

        await expect(closeContext({ value: false }, state)).rejects.toThrow('browser crashed');
        expect(contextIds(browserState)).toEqual(['context=older']);
    });

    it('saves coverage of its own pages when a newer context of the same browser becomes active', async () => {
        function pageWithCoverage(id: string) {
            const page = makeIndexedPage(id);
            page.p = { coverage: { stopJSCoverage: jest.fn().mockRejectedValue(new Error('no report')) } };
            page.coverage = { type: 'js' };
            return page;
        }
        const state = new PlaywrightState();
        const browserState = makeLaunchedBrowserState('browser=1');
        const trace = pendingTraceStop();
        const a = pushMockContext(browserState, 'context=A', await tracerSavingTo('a.zip', trace.stop, 'context=A'));
        const aPage = pageWithCoverage('page=A');
        a.pageStack.push(aPage);
        state.browserStack.push(browserState);

        const closing = closeContext({ value: true }, state).catch(() => undefined);
        await trace.started;
        const newerPage = pageWithCoverage('page=newer');
        pushMockContext(browserState, 'context=newer').pageStack.push(newerPage);
        trace.finish('saved');
        await closing;

        expect(aPage.p.coverage.stopJSCoverage).toHaveBeenCalled();
        expect(newerPage.p.coverage.stopJSCoverage).not.toHaveBeenCalled();
    });

    it('closes the browser of its adopted context when another browser becomes active', async () => {
        const state = new PlaywrightState();
        const otherBrowserClose = jest.fn().mockResolvedValue(undefined);
        const other = makeLaunchedBrowserState('browser=other', otherBrowserClose);
        const b = pushMockContext(other, 'context=B');
        state.browserStack.push(other);
        const trace = pendingTraceStop();
        const adoptedContext = makeMockContext([makeMockPage()]);
        adoptedContext.tracing.stop = trace.stop;
        const onClose = jest.fn().mockResolvedValue(undefined);
        await state.adoptContext(adoptedContext, { onClose });
        await state.getActiveBrowser().context!.tracer.start({}, 'trace.zip');

        const closing = closeContext({ value: true }, state);
        await trace.started;
        state.switchTo('browser=other');
        trace.finish('saved');
        await closing;

        expect(adoptedContext.close).toHaveBeenCalledTimes(1);
        expect(onClose).toHaveBeenCalledTimes(1);
        expect(b.c.close).not.toHaveBeenCalled();
        expect(otherBrowserClose).not.toHaveBeenCalled();
        expect(browserIds(state)).toEqual(['browser=other']);
    });

    it('leaves the next browser open when all browsers were closed while the trace was saved', async () => {
        const state = new PlaywrightState();
        const first = makeLaunchedBrowserState('browser=1');
        const trace = pendingTraceStop();
        pushMockContext(first, 'context=A', await tracerSavingTo('a.zip', trace.stop, 'context=A'));
        state.browserStack.push(first);

        const closing = closeContext({ value: true }, state);
        await trace.started;
        await closeAllBrowsers(state);
        const next = makeLaunchedBrowserState('browser=next');
        const b = pushMockContext(next, 'context=B');
        state.browserStack.push(next);
        trace.finish('failed');

        await expect(closing).rejects.toThrow('trace failed');
        expect(b.c.close).not.toHaveBeenCalled();
        expect(browserIds(state)).toEqual(['browser=next']);
        expect(contextIds(next)).toEqual(['context=B']);
    });
});

describe('newContext', () => {
    it('explains that an adopted context cannot get a sibling context', async () => {
        const state = new PlaywrightState();
        await state.adoptContext(makeMockContext([makeMockPage()]), { name: 'electron' });

        await expect(newContext({ rawOptions: '{}', defaultTimeout: 0, traceFile: '' }, state)).rejects.toThrow(
            'Cannot create a new context in electron, because its context is persistent or adopted. ' +
                'Open a new browser first.',
        );
    });

    async function recordHarSentToPlaywright(recordHar: Record<string, unknown>) {
        const browser = { version: () => '1', contexts: () => [], newContext: jest.fn() } as any;
        browser.newContext.mockResolvedValue(makeMockContext([]));
        const state = new PlaywrightState();
        await state.addBrowser({ browser, browserType: 'chromium', headless: true });

        const rawOptions = JSON.stringify({ recordHar });
        const response = await newContext({ rawOptions, defaultTimeout: 0, traceFile: '' }, state);

        return { sent: browser.newContext.mock.calls[0][0].recordHar, response };
    }

    it('records a HAR only of the requests that match a urlFilter regex', async () => {
        const { sent } = await recordHarSentToPlaywright({ path: 'a.har', urlFilter: '/api/i' });

        expect(sent).toEqual({ path: 'a.har', urlFilter: /api/i });
    });

    it('reports the urlFilter regex in the context options as it was given', async () => {
        const { response } = await recordHarSentToPlaywright({ path: 'a.har', urlFilter: '/api/i' });

        expect(JSON.parse(response.contextOptions).recordHar).toEqual({ path: 'a.har', urlFilter: '/api/i' });
    });

    it('fails on a urlFilter regex that is not valid instead of recording it as a glob', async () => {
        expect.assertions(2);
        const browser = { version: () => '1', contexts: () => [], newContext: jest.fn() } as any;
        const state = new PlaywrightState();
        await state.addBrowser({ browser, browserType: 'chromium', headless: true });

        const rawOptions = JSON.stringify({ recordHar: { path: 'a.har', urlFilter: '/[/i' } });

        await expect(newContext({ rawOptions, defaultTimeout: 0, traceFile: '' }, state)).rejects.toThrow(
            'recordHar urlFilter /[/i is not a valid RegExp: Invalid regular expression: /[/i: Unterminated character class',
        );
        expect(browser.newContext).not.toHaveBeenCalled();
    });
});

describe('addBrowser', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('removes a page that existed when the browser was connected once it closes', async () => {
        const listeners: Record<string, () => void> = {};
        const page = { on: (event: string, listener: () => void) => (listeners[event] = listener), video: () => null };
        const context = makeMockContext([page]);
        const browser = { version: () => '1', contexts: () => [context] } as any;
        const state = new PlaywrightState();

        await state.addBrowser({ browser, browserType: 'chromium', headless: true });
        listeners['close']?.();

        expect(state.activeBrowser?.context?.pageStack).toEqual([]);
    });

    it('indexes a page once when the context reports it while the browser is being added', async () => {
        const page = makeMockPage();
        const context = makeMockContext([page]);
        context.on = (event: string, listener: (page: unknown) => void) => event === 'page' && listener(page);
        const browser = { version: () => '1', contexts: () => [context] } as any;
        const state = new PlaywrightState();

        await state.addBrowser({ browser, browserType: 'chromium', headless: true });
        await new Promise((resolve) => setTimeout(resolve, 0));

        expect(state.activeBrowser?.context?.pageStack.map((indexed) => indexed.p)).toEqual([page]);
    });
});

function reportsWrittenTo(call: { write: jest.Mock }): { id: string }[] {
    return call.write.mock.calls
        .map(([response]) => (response as { adoptedContext: string }).adoptedContext)
        .filter(Boolean)
        .map((report) => JSON.parse(report));
}

describe('extensionKeywordCall', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('lets an extension function adopt a context it created', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        async function openOwnContext(adoptContext: (c: unknown, options?: unknown) => Promise<unknown>) {
            return adoptContext(context, { name: 'own' });
        }
        state.extensions.push({ openOwnContext } as any);
        const call = { write: jest.fn() } as any;

        const responses = await extensionKeywordCall(
            {
                name: 'openOwnContext',
                arguments: JSON.stringify({
                    arguments: [['adoptContext', 'RESERVED']],
                }),
            },
            call,
            state,
        );

        const adopted = JSON.parse(responses.map((response) => response.bodyPart).join(''));
        expect(adopted.browserId).toBe(state.activeBrowser?.id);
        expect(state.activeBrowser?.context?.c).toBe(context);
        expect(state.activeBrowser?.name).toBe('own');
    });

    it('hands a recordHar urlFilter regex to an extension function as a RegExp', async () => {
        const state = new PlaywrightState();
        let received: unknown;
        async function launchApp(recordHar: unknown) {
            received = recordHar;
        }
        state.extensions.push({ launchApp });

        await extensionKeywordCall(
            {
                name: 'launchApp',
                arguments: JSON.stringify({ arguments: [['recordHar', { path: 'a.har', urlFilter: '/api/i' }]] }),
            },
            { write: jest.fn() } as any,
            state,
        );

        expect(received).toEqual({ path: 'a.har', urlFilter: /api/i });
    });

    it('fails on a recordHar urlFilter regex that is not valid before the extension function runs', async () => {
        expect.assertions(2);
        const state = new PlaywrightState();
        const launchApp = jest.fn();
        state.extensions.push({ launchApp });

        const call = extensionKeywordCall(
            {
                name: 'launchApp',
                arguments: JSON.stringify({ arguments: [['recordHar', { path: 'a.har', urlFilter: '/[/i' }]] }),
            },
            { write: jest.fn() } as any,
            state,
        );

        await expect(call).rejects.toThrow('recordHar urlFilter /[/i is not a valid RegExp');
        expect(launchApp).not.toHaveBeenCalled();
    });

    it('gives an adopted context the default timeout of the call', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        async function openOwnContext(adoptContext: (c: unknown) => Promise<unknown>) {
            return adoptContext(context);
        }
        state.extensions.push({ openOwnContext } as any);

        await extensionKeywordCall(
            {
                name: 'openOwnContext',
                arguments: JSON.stringify({
                    arguments: [
                        ['adoptContext', 'RESERVED'],
                        ['defaultTimeout', 5000],
                    ],
                }),
            },
            { write: jest.fn() } as any,
            state,
        );

        expect(context.setDefaultTimeout).toHaveBeenCalledWith(5000);
    });

    it('reports an adopted context on the stream with what Browser needs to register it', async () => {
        const state = new PlaywrightState();
        const page = { on: jest.fn(), video: () => ({ path: async () => '/videos/app.webm' }) } as any;
        const context = makeMockContext([page]);
        const contextOptions = { recordVideo: { dir: '/videos' }, viewport: { width: 800, height: 600 } };
        async function openOwnContext(adoptContext: (c: unknown, options?: unknown) => Promise<unknown>) {
            return adoptContext(context, { tracing: '/traces/app.zip', contextOptions });
        }
        state.extensions.push({ openOwnContext } as any);
        const call = { write: jest.fn() } as any;

        await extensionKeywordCall(
            { name: 'openOwnContext', arguments: JSON.stringify({ arguments: [['adoptContext', 'RESERVED']] }) },
            call,
            state,
        );

        expect(reportsWrittenTo(call)).toEqual([
            {
                id: state.activeBrowser?.context?.id,
                traceFile: '/traces/app.zip',
                contextOptions,
                video: { video_path: '/videos/app.webm', contextUuid: state.activeBrowser?.context?.id },
            },
        ]);
    });

    it('reports an adopted context even if the extension function fails after adopting it', async () => {
        expect.assertions(2);
        const state = new PlaywrightState();
        async function openOwnContext(adoptContext: (c: unknown) => Promise<unknown>) {
            await adoptContext(makeMockContext([makeMockPage()]));
            throw new Error('window did not open');
        }
        state.extensions.push({ openOwnContext } as any);
        const call = { write: jest.fn() } as any;

        await expect(
            extensionKeywordCall(
                { name: 'openOwnContext', arguments: JSON.stringify({ arguments: [['adoptContext', 'RESERVED']] }) },
                call,
                state,
            ),
        ).rejects.toThrow('window did not open');
        expect(reportsWrittenTo(call).map((report) => report.id)).toEqual([state.activeBrowser?.context?.id]);
    });

    it('passes null as the browser of an adopted context', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makeMockPage()]);
        let received: unknown = 'not called';
        async function openOwnContext(adoptContext: (c: unknown) => Promise<unknown>) {
            return adoptContext(context);
        }
        async function useBrowser(browser: unknown) {
            received = browser;
        }
        state.extensions.push({ openOwnContext, useBrowser } as any);
        const call = { write: jest.fn() } as any;

        await extensionKeywordCall(
            { name: 'openOwnContext', arguments: JSON.stringify({ arguments: [['adoptContext', 'RESERVED']] }) },
            call,
            state,
        );
        await extensionKeywordCall(
            { name: 'useBrowser', arguments: JSON.stringify({ arguments: [['browser', 'RESERVED']] }) },
            call,
            state,
        );

        expect(received).toBeNull();
    });
});

describe('ad-hoc tracing', () => {
    const startRequest = {
        screenshots: true,
        snapshots: false,
        sources: true,
        title: 'Login',
        traceFile: '/out/traces',
    };

    beforeEach(() => {
        jest.clearAllMocks();
    });

    async function stateWithContext() {
        const state = new PlaywrightState();
        const context = makeMockContext([makePlaywrightPage(jest.fn())]);
        await state.adoptContext(context);
        return { state, context };
    }

    it('starts tracing the active context with the given options', async () => {
        const { state, context } = await stateWithContext();

        const response = await startTracing(startRequest, state);

        expect(context.tracing.start).toHaveBeenCalledWith({
            screenshots: true,
            snapshots: false,
            sources: true,
            title: 'Login',
        });
        expect(response.body).toBe('context=test-uuid');
    });

    it('fails to start while a context trace is running', async () => {
        const state = new PlaywrightState();
        const context = makeMockContext([makePlaywrightPage(jest.fn())]);
        await state.adoptContext(context, { tracing: '/traces/app.zip' });
        context.tracing.start.mockClear();

        await expect(startTracing(startRequest, state)).rejects.toThrow('Tracing is already running');
        expect(context.tracing.start).not.toHaveBeenCalled();
    });

    it('fails to start while an ad-hoc trace is running', async () => {
        const { state, context } = await stateWithContext();
        await startTracing(startRequest, state);

        await expect(startTracing(startRequest, state)).rejects.toThrow('Tracing is already running');
        expect(context.tracing.start).toHaveBeenCalledTimes(1);
    });

    it('saves the trace to the given zip and does not stop it again when the context closes', async () => {
        const { state, context } = await stateWithContext();
        await startTracing(startRequest, state);

        const response = await stopTracing({ traceFile: '/out/login.zip', save: true, contextId: '' }, state);
        await state.getActiveBrowser().close();

        expect(response.traceFile).toBe('/out/login.zip');
        expect(response.contextId).toBe('context=test-uuid');
        expect(context.tracing.stop).toHaveBeenCalledTimes(1);
        expect(context.tracing.stop).toHaveBeenCalledWith({ path: '/out/login.zip' });
    });

    it('fails to stop when no trace is running', async () => {
        const { state, context } = await stateWithContext();

        await expect(stopTracing({ traceFile: '/out/x.zip', save: true, contextId: '' }, state)).rejects.toThrow(
            'No trace is running',
        );
        expect(context.tracing.stop).not.toHaveBeenCalled();
    });

    it('saves to a file of its own in the traces directory when no path is given', async () => {
        const { state, context } = await stateWithContext();
        await startTracing(startRequest, state);

        const response = await stopTracing({ traceFile: '', save: true, contextId: '' }, state);

        expect(response.traceFile).toBe('/out/traces/trace_context=test-uuid-test-uuid.zip');
        expect(context.tracing.stop).toHaveBeenCalledWith({ path: response.traceFile });
    });

    it('saves to a file of its own in the given directory', async () => {
        const { state, context } = await stateWithContext();
        await startTracing(startRequest, state);

        const response = await stopTracing({ traceFile: '/out/traces/login', save: true, contextId: '' }, state);

        expect(response.traceFile).toBe('/out/traces/login/trace_context=test-uuid-test-uuid.zip');
        expect(context.tracing.stop).toHaveBeenCalledWith({ path: response.traceFile });
    });

    it('discards the trace when it is not saved', async () => {
        const { state, context } = await stateWithContext();
        await startTracing(startRequest, state);

        const response = await stopTracing({ traceFile: '', save: false, contextId: '' }, state);

        expect(response.traceFile).toBe('');
        expect(context.tracing.stop).toHaveBeenCalledWith();
        await expect(startTracing(startRequest, state)).resolves.toBeDefined();
    });

    it('stops the trace of the context with the given id, even when it is not active', async () => {
        const { state, context } = await stateWithContext();
        state.getActiveBrowser().context!.id = 'context=traced';
        await startTracing(startRequest, state);
        const other = makeMockContext([makePlaywrightPage(jest.fn())]);
        await state.adoptContext(other);

        await stopTracing({ traceFile: '/out/a.zip', save: true, contextId: 'context=traced' }, state);

        expect(context.tracing.stop).toHaveBeenCalledWith({ path: '/out/a.zip' });
        expect(other.tracing.stop).not.toHaveBeenCalled();
    });

    it('puts the context id into a path that asks for it', async () => {
        const { state } = await stateWithContext();
        await startTracing(startRequest, state);

        const response = await stopTracing(
            { traceFile: '/out/trace_{contextid}.zip', save: true, contextId: '' },
            state,
        );

        expect(response.traceFile).toBe('/out/trace_context=test-uuid.zip');
    });
});
