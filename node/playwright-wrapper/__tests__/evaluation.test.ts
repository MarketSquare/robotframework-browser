import { beforeEach, describe, expect, it } from '@jest/globals';

jest.mock('../playwright-invoke', () => ({
    findLocator: jest.fn(),
    exists: jest.requireActual('../playwright-invoke').exists,
}));

jest.mock('../browser_logger', () => ({
    logger: { info: jest.fn(), error: jest.fn(), debug: jest.fn() },
}));

jest.mock('../network', () => ({
    _waitForDownload: jest.fn(),
}));

import { addScriptTag, download, highlightAll, waitForElementState } from '../evaluation';
import { HighlightDisposableCache } from '../highlight-cache';
import { _waitForDownload } from '../network';
import { findLocator } from '../playwright-invoke';

const mockFindLocator = jest.mocked(findLocator);
const mockWaitForDownload = jest.mocked(_waitForDownload);

function makeMockState() {
    return { highlightDisposableCache: new HighlightDisposableCache() } as any;
}

function makeMockStateWithActivePage(page: any) {
    return {
        activeBrowser: { context: { options: { acceptDownloads: true } } },
        getActivePage: () => page,
    } as any;
}

function makeHighlight() {
    return { dispose: jest.fn().mockResolvedValue(undefined) };
}

function makeMockLocator(
    overrides: Partial<{
        count: jest.Mock;
        highlight: jest.Mock;
        evaluateAll: jest.Mock;
        evaluate: jest.Mock;
    }> = {},
) {
    const evaluate = overrides.evaluate ?? jest.fn().mockResolvedValue(undefined);
    return {
        count: jest.fn().mockResolvedValue(3),
        highlight: jest.fn().mockResolvedValue(makeHighlight()),
        evaluateAll: jest.fn().mockResolvedValue(undefined),
        first: () => ({ evaluate }),
        evaluate,
        ...overrides,
    } as any;
}

describe('highlightAll', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    describe('error handling', () => {
        it('returns 0 when locator.count throws', async () => {
            const locator = makeMockLocator({
                count: jest.fn().mockRejectedValue(new Error('Page closed')),
            });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll('#el', 1000, '1px', 'dotted', 'blue', false, makeMockState());

            expect(result).toBe(0);
        });
    });

    describe('ROBOT_FRAMEWORK_BROWSER_NO_SET selector', () => {
        it('disposes all cached highlights and returns 0', async () => {
            const dispose = jest.fn().mockResolvedValue(undefined);
            const state = makeMockState();
            state.highlightDisposableCache.add({ dispose });
            const locator = makeMockLocator({ count: jest.fn().mockResolvedValue(0) });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll(
                'ROBOT_FRAMEWORK_BROWSER_NO_SET',
                0,
                '1px',
                'dotted',
                'blue',
                false,
                state,
            );

            expect(result).toBe(0);
            expect(dispose).toHaveBeenCalledTimes(1);
        });
    });

    describe('border mode (default)', () => {
        it('calls evaluateAll and does not call locator.highlight', async () => {
            const locator = makeMockLocator();
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 1000, '3px', 'dotted', 'blue', false, makeMockState());

            expect(locator.evaluateAll).toHaveBeenCalledTimes(1);
            expect(locator.highlight).not.toHaveBeenCalled();
        });

        it('passes duration, width, style, and color as evaluation options', async () => {
            const locator = makeMockLocator();
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 2000, '5px', 'solid', 'red', false, makeMockState(), 'border');

            expect(locator.evaluateAll).toHaveBeenCalledWith(expect.any(Function), {
                dur: 2000,
                wdt: '5px',
                stl: 'solid',
                clr: 'red',
            });
        });

        it('returns the locator element count', async () => {
            const locator = makeMockLocator({ count: jest.fn().mockResolvedValue(7) });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState());

            expect(result).toBe(7);
        });
    });

    describe('playwright mode', () => {
        it('calls locator.highlight and does not call evaluateAll', async () => {
            const locator = makeMockLocator();
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 0, '3px', 'dotted', 'blue', false, makeMockState(), 'playwright');

            expect(locator.highlight).toHaveBeenCalledTimes(1);
            expect(locator.evaluateAll).not.toHaveBeenCalled();
        });

        it('adds the returned highlight object to the disposable cache', async () => {
            const highlight = makeHighlight();
            const locator = makeMockLocator({ highlight: jest.fn().mockResolvedValue(highlight) });
            mockFindLocator.mockResolvedValue(locator);

            const state = makeMockState();
            await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, state, 'playwright');
            await state.highlightDisposableCache.disposeAll();

            expect(highlight.dispose).toHaveBeenCalledTimes(1);
        });

        it('returns the locator element count', async () => {
            const locator = makeMockLocator({ count: jest.fn().mockResolvedValue(4) });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'playwright');

            expect(result).toBe(4);
        });
        it('waits until the page has painted the highlight', async () => {
            const order: string[] = [];
            const locator = makeMockLocator({
                highlight: jest.fn(async () => {
                    order.push('highlight');
                    return makeHighlight();
                }),
                evaluate: jest.fn(async () => {
                    order.push('painted');
                }),
            });
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'playwright');

            expect(order).toEqual(['highlight', 'painted']);
        });

        it('does not wait for a paint when nothing matched', async () => {
            const locator = makeMockLocator({ count: jest.fn().mockResolvedValue(0) });
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'playwright');

            expect(locator.evaluate).not.toHaveBeenCalled();
        });

        it('still returns when waiting for the paint fails', async () => {
            const locator = makeMockLocator({ evaluate: jest.fn().mockRejectedValue(new Error('detached')) });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'playwright');

            expect(result).toBe(3);
        });

        it('still returns when the page never paints, as with a paused clock', async () => {
            jest.useFakeTimers();
            try {
                const locator = makeMockLocator({ evaluate: jest.fn(() => new Promise(() => {})) });
                mockFindLocator.mockResolvedValue(locator);

                const result = highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'playwright');
                await jest.runAllTimersAsync();

                await expect(result).resolves.toBe(3);
                expect(jest.getTimerCount()).toBe(0);
            } finally {
                jest.useRealTimers();
            }
        });
    });

    describe('both mode', () => {
        it('calls both locator.highlight and evaluateAll', async () => {
            const locator = makeMockLocator();
            mockFindLocator.mockResolvedValue(locator);

            await highlightAll('#el', 0, '3px', 'dotted', 'blue', false, makeMockState(), 'both');

            expect(locator.highlight).toHaveBeenCalledTimes(1);
            expect(locator.evaluateAll).toHaveBeenCalledTimes(1);
        });

        it('returns the locator element count', async () => {
            const locator = makeMockLocator({ count: jest.fn().mockResolvedValue(2) });
            mockFindLocator.mockResolvedValue(locator);

            const result = await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, makeMockState(), 'both');

            expect(result).toBe(2);
        });
    });
});

describe('highlight isolation between PlaywrightStates', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('does not dispose a highlight belonging to another state', async () => {
        const stateA = makeMockState();
        const stateB = makeMockState();
        const highlightOfA = makeHighlight();
        mockFindLocator.mockResolvedValue(makeMockLocator({ highlight: jest.fn().mockResolvedValue(highlightOfA) }));
        await highlightAll('#el', 0, '1px', 'dotted', 'blue', false, stateA, 'playwright');

        mockFindLocator.mockResolvedValue(makeMockLocator({ count: jest.fn().mockResolvedValue(0) }));
        await highlightAll('ROBOT_FRAMEWORK_BROWSER_NO_SET', 0, '1px', 'dotted', 'blue', false, stateB, 'playwright');

        expect(highlightOfA.dispose).not.toHaveBeenCalled();
    });
});

describe('download', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('fails when the download does not start while the file is still being fetched', async () => {
        expect.assertions(1);
        const fetchStillRunning = new Promise(() => {});
        const page = { url: () => 'http://localhost/', evaluate: jest.fn().mockReturnValue(fetchStillRunning) };
        mockWaitForDownload.mockRejectedValue(new Error('Timeout 1000ms exceeded while waiting for event "download"'));

        await expect(
            download(
                { url: 'http://localhost/file', path: '', downloadTimeout: 0, waitForFinish: true },
                makeMockStateWithActivePage(page),
            ),
        ).rejects.toThrow('Timeout 1000ms exceeded');
    });
});

describe('addScriptTag', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    function makeFrame() {
        return { addScriptTag: jest.fn().mockResolvedValue(undefined), url: () => 'http://frame/' };
    }

    function makeElement(ownerFrame: any) {
        return { ownerFrame: jest.fn().mockResolvedValue(ownerFrame), dispose: jest.fn().mockResolvedValue(undefined) };
    }

    it('adds the tag to the main frame without a frame selector', async () => {
        const mainFrame = makeFrame();
        const page = { mainFrame: () => mainFrame };
        await addScriptTag({ content: 'window.a = 1;', strict: true }, makeMockStateWithActivePage(page));
        expect(mainFrame.addScriptTag).toHaveBeenCalledWith({
            content: 'window.a = 1;',
            url: undefined,
            type: undefined,
        });
        expect(mockFindLocator).not.toHaveBeenCalled();
    });

    it('adds the tag to the frame that owns the frame selector element and disposes the element', async () => {
        const frame = makeFrame();
        const element = makeElement(frame);
        mockFindLocator.mockResolvedValue({ elementHandle: jest.fn().mockResolvedValue(element) } as any);
        const page = { mainFrame: () => makeFrame() };
        const state = makeMockStateWithActivePage(page);
        await addScriptTag(
            { url: 'http://x/a.js', type: 'module', frameSelector: 'id=f >>> body', strict: true },
            state,
        );
        expect(mockFindLocator).toHaveBeenCalledWith(state, 'id=f >>> body', true, true);
        expect(frame.addScriptTag).toHaveBeenCalledWith({ content: undefined, url: 'http://x/a.js', type: 'module' });
        expect(element.dispose).toHaveBeenCalled();
    });

    it('fails and disposes the element when the element has no frame', async () => {
        const element = makeElement(null);
        mockFindLocator.mockResolvedValue({ elementHandle: jest.fn().mockResolvedValue(element) } as any);
        const page = { mainFrame: () => makeFrame() };
        await expect(
            addScriptTag({ content: 'x', frameSelector: 'id=f', strict: false }, makeMockStateWithActivePage(page)),
        ).rejects.toThrow('No frame found for frame_selector id=f.');
        expect(element.dispose).toHaveBeenCalled();
    });

    it('fails without an active page', async () => {
        await expect(addScriptTag({ content: 'x' } as any, makeMockStateWithActivePage(undefined))).rejects.toThrow(
            'no page was open',
        );
    });
});

describe('waitForElementState', () => {
    beforeEach(() => {
        jest.clearAllMocks();
        jest.restoreAllMocks();
    });

    function makeStableLocator(order: string[] = [], visibleAfterStable = true) {
        const element = {
            waitForElementState: jest.fn().mockImplementation(async (state: string) => {
                order.push(state);
            }),
            isVisible: jest.fn().mockImplementation(async () => {
                order.push('isVisible');
                return visibleAfterStable;
            }),
            dispose: jest.fn().mockResolvedValue(undefined),
        };
        const locator = {
            waitFor: jest.fn().mockImplementation(async () => {
                order.push('visible');
            }),
            elementHandle: jest.fn().mockImplementation(async () => {
                order.push('handle');
                return element;
            }),
        };
        mockFindLocator.mockResolvedValue(locator as any);
        return { locator, element };
    }

    function waitForStable(options: object) {
        return waitForElementState(
            { selector: '#victim', options: JSON.stringify({ state: 'stable', ...options }), strict: true },
            makeMockState(),
        );
    }

    it('waits for visible then stable under one timeout budget and checks visibility again', async () => {
        const order: string[] = [];
        const { locator, element } = makeStableLocator(order);

        await waitForStable({ timeout: 1000 });

        expect(order).toEqual(['visible', 'handle', 'stable', 'isVisible']);
        expect(locator.waitFor).toHaveBeenCalledWith({ state: 'visible', timeout: 1000 });
        expect(element.waitForElementState).toHaveBeenCalledWith('stable', { timeout: expect.any(Number) });
        expect(element.dispose).toHaveBeenCalledTimes(1);
    });

    it.each([{}, { timeout: 0 }])('leaves the timeout to Playwright for options %j', async (options) => {
        const { locator, element } = makeStableLocator();

        await waitForStable(options);

        expect(locator.waitFor).toHaveBeenCalledWith({ state: 'visible', timeout: undefined });
        expect(locator.elementHandle).toHaveBeenCalledWith({ timeout: undefined });
        expect(element.waitForElementState).toHaveBeenCalledWith('stable', { timeout: undefined });
    });

    it('rounds the remaining budget up to whole milliseconds', async () => {
        jest.spyOn(performance, 'now')
            .mockReturnValueOnce(1000)
            .mockReturnValueOnce(1000.4)
            .mockReturnValueOnce(1999.6);
        const { locator, element } = makeStableLocator();

        await waitForStable({ timeout: 1000 });

        expect(locator.elementHandle).toHaveBeenCalledWith({ timeout: 1000 });
        expect(element.waitForElementState).toHaveBeenCalledWith('stable', { timeout: 1 });
    });

    it('fails with a timeout when the budget runs out before the stable wait', async () => {
        expect.assertions(2);
        jest.spyOn(performance, 'now').mockReturnValueOnce(1000).mockReturnValueOnce(1500);
        const { locator } = makeStableLocator();

        await expect(waitForStable({ timeout: 500 })).rejects.toThrow('Timeout 500ms exceeded');
        expect(locator.elementHandle).not.toHaveBeenCalled();
    });

    it('fails and disposes the handle when the element is hidden after it became stable', async () => {
        expect.assertions(2);
        const { element } = makeStableLocator([], false);

        await expect(waitForStable({ timeout: 500 })).rejects.toThrow(
            'Element #victim became hidden while waiting for it to be stable.',
        );
        expect(element.dispose).toHaveBeenCalledTimes(1);
    });
});
